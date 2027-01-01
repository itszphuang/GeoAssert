"""Fail-closed, multi-process campaign ledger. Costs use integer nanocurrency."""

from __future__ import annotations

from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import time

SOL = "gpt-6.2-sol"
ASTRA = "gpt-6.3-astra"
FLASH = "deepseek-v4.1-flash-1214"
# Currency, normal input, output, cached input, 30 minute cache write (per token).
RATES = {
    SOL: ("USD", 2000, 10000, 100, 2500),
    ASTRA: ("USD", 8000, 40000, 400, 10000),
    FLASH: ("CNY", 2000, 8000, 2000, 2000),
}
TOTAL = {"USD": 70, "CNY": 100}
STAGES = {
    ("USD", 1): 5,
    ("USD", 2): 40,
    ("USD", 4): 20,
    ("USD", 5): 5,
    ("CNY", 1): 10,
    ("CNY", 3): 60,
    ("CNY", 5): 30,
}
SCALE = 10**9
MAX_IN = 16384


class GateError(RuntimeError):
    pass


class BudgetError(GateError):
    pass


def canonical(obj):
    return json.dumps(
        obj, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode()


def authorization(model, phase, body):
    cur, base, rate, _, write = RATES[model]
    if (
        (cur, phase) not in STAGES
        or phase == 2
        and model != SOL
        or phase == 4
        and model != ASTRA
    ):
        raise GateError("phase/model not approved")
    cap = body.get("max_output_tokens", body.get("max_tokens"))
    if not isinstance(cap, int) or not 0 < cap <= (16384 if phase == 4 else 8192):
        raise GateError("generation limit")
    if body.get("model") != model:
        raise GateError("model mismatch")
    if model == FLASH:
        if body.get("enable_thinking") is not False or "max_tokens" not in body:
            raise GateError("invalid thinking mode")
    elif body.get("service_tier") != "default" or "max_output_tokens" not in body:
        raise GateError("Standard only")
    # Charge the whole input ceiling, including all instructions, format schemas,
    # and framing. UTF-8 byte length is an intentionally loose content bound.
    wire = canonical(body)
    if len(wire) + 2048 > MAX_IN:
        raise GateError("input guard")
    return cur, MAX_IN * max(base, write) + cap * rate, len(wire), cap


def charges(model, usage, off_peak=False):
    cur, base, out, hit, write = RATES[model]
    i, o, c, w, r = (
        usage[k] for k in ("input", "output", "cached", "cache_write", "reasoning")
    )
    if (
        any(type(n) != int or n < 0 for n in (i, o, c, w, r))
        or c + w > i
        or r > o
        or i == 0
    ):
        raise ValueError("invalid usage")
    # Reported output already includes reasoning.
    cost = (i - c - w) * base + o * out + c * hit + w * write
    return cost // 2 if cur == "CNY" and off_peak else cost


class Meter:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(exist_ok=True, parents=True)
        with self.locked() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS calls(
                id TEXT PRIMARY KEY,phase INTEGER,model TEXT,currency TEXT,request_hash TEXT,
                wire_bytes INTEGER,max_tokens INTEGER,reserve INTEGER,started REAL,state TEXT,
                charged INTEGER,usage TEXT,elapsed_ms INTEGER,ended REAL,receipt TEXT,reason TEXT,
                response_id TEXT,actual_model TEXT)""")
            db.execute(
                "CREATE TABLE IF NOT EXISTS stops(currency TEXT,phase INTEGER,reason TEXT,PRIMARY KEY(currency,phase))"
            )

    @contextmanager
    def locked(self):
        db = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def reserve(self, uid, phase, body):
        model = body["model"]
        cur, amount, size, cap = authorization(model, phase, body)
        key = sha256(canonical(body)).hexdigest()
        stop = None
        with self.locked() as db:
            prior = db.execute("SELECT * FROM calls WHERE id=?", (uid,)).fetchone()
            if prior:
                if prior["request_hash"] != key or prior["phase"] != phase:
                    raise GateError("resume mismatch")
                return dict(prior)
            if db.execute(
                "SELECT 1 FROM stops WHERE currency=? AND phase IN (0,?)", (cur, phase)
            ).fetchone():
                raise BudgetError("channel paused")
            if (
                phase in {2, 3}
                and db.execute(
                    "SELECT count(*) FROM calls WHERE phase=?", (phase,)
                ).fetchone()[0]
                >= 288
            ):
                stop = phase
            for group, cap_money in [(phase, STAGES[cur, phase]), (0, TOTAL[cur])]:
                spent = db.execute(
                    "SELECT coalesce(sum(coalesce(charged,reserve)),0) FROM calls WHERE currency=? AND (?=0 OR phase=?)",
                    (cur, group, group),
                ).fetchone()[0]
                if spent + amount > cap_money * SCALE:
                    stop = group
            if stop is not None:
                db.execute("INSERT INTO stops VALUES(?,?,?)", (cur, stop, "budget"))
            else:
                db.execute(
                    """INSERT INTO calls(id,phase,model,currency,request_hash,wire_bytes,max_tokens,reserve,started,state)
                           VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    (
                        uid,
                        phase,
                        model,
                        cur,
                        key,
                        size,
                        cap,
                        amount,
                        time.time(),
                        "pending",
                    ),
                )
        if stop is not None:
            raise BudgetError("campaign or phase ceiling")
        return None

    def finish(
        self,
        uid,
        elapsed,
        *,
        reason,
        usage=None,
        receipt=None,
        off_peak=False,
        response_id=None,
        actual_model=None,
        unsent=False,
    ):
        with self.locked() as db:
            row = db.execute("SELECT * FROM calls WHERE id=?", (uid,)).fetchone()
            if not row or row["state"] != "pending":
                raise GateError("cannot settle twice")
            state, cost = ("unsent", 0) if unsent else ("unknown", None)
            if usage is not None:
                cost = charges(row["model"], usage, off_peak)
                if (
                    cost > row["reserve"]
                    or usage["input"] > MAX_IN
                    or usage["output"] > row["max_tokens"]
                ):
                    db.execute(
                        "INSERT OR IGNORE INTO stops VALUES(?,0,'unexpected metering')",
                        (row["currency"],),
                    )
                    reason = "meter_limit"
                state = "settled"
            db.execute(
                """UPDATE calls SET state=?,charged=?,usage=?,elapsed_ms=?,ended=?,receipt=?,reason=?,response_id=?,actual_model=?
                       WHERE id=?""",
                (
                    state,
                    cost,
                    json.dumps(usage),
                    elapsed,
                    time.time(),
                    json.dumps(receipt),
                    reason,
                    response_id,
                    actual_model,
                    uid,
                ),
            )

    def rows(self):
        with self.locked() as db:
            return [dict(r) for r in db.execute("SELECT * FROM calls ORDER BY started")]

    def report(self):
        rows = self.rows()
        output = {}
        for currency, total in TOTAL.items():
            for phase in [0, *[n for (c, n) in STAGES if c == currency]]:
                subset = [
                    r
                    for r in rows
                    if r["currency"] == currency and (not phase or r["phase"] == phase)
                ]
                uses = [
                    json.loads(r["usage"]) for r in subset if r["state"] == "settled"
                ]
                cost = sum(r["charged"] or 0 for r in subset)
                unknown = sum(r["reserve"] for r in subset if r["state"] == "unknown")
                pending = sum(r["reserve"] for r in subset if r["state"] == "pending")
                cap = STAGES.get((currency, phase), total)
                output[f"{currency}/{phase or 'total'}"] = dict(
                    count=len(subset),
                    settled=len(uses),
                    input=sum(u["input"] for u in uses),
                    output=sum(u["output"] for u in uses),
                    reasoning=sum(u["reasoning"] for u in uses),
                    confirmed_estimate=cost / SCALE,
                    unknown=unknown / SCALE,
                    inflight=pending / SCALE,
                    remaining=(cap * SCALE - cost - unknown - pending) / SCALE,
                )
        return output
