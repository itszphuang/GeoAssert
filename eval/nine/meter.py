"""Cumulative, native-currency accounting. No reset on a date boundary.

The budget uses peak, uncached input (or the higher applicable write tariff).
The usage estimate additionally applies measured hits and the published time band.
Each unknown exchange blocks its entire reservation until externally reconciled.
"""

from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
from hashlib import sha256
import json
import sqlite3
import time

from .plan import (
    BATCH,
    HERE,
    MAX_INPUT,
    MAX_OUTPUT,
    MODELS,
    digest,
    ensure,
    historical,
    read,
    wire,
)

SCALE = 10**9
LIMIT = {"USD": 100 * SCALE, "CNY": 180 * SCALE}
CN = timezone(timedelta(hours=8))
RATES = read(HERE / "rates.json")["models"]
ensure(set(RATES) == set(MODELS), "unexpected tariff list")


class Halt(RuntimeError):
    """An operational barrier. Do not turn this into a completed observation."""


def currency(model):
    return RATES[model]["currency"]


def idle(ts):
    t = datetime.fromtimestamp(ts, CN)
    return (
        t.weekday() >= 5
        or t.date().isoformat() in ("2027-01-01", "2027-01-02", "2027-01-03")
        or not (9 <= t.hour < 12 or 14 <= t.hour < 18)
    )


def bound(model):
    r = RATES[model]
    # Even all-input writes at the higher tariff cannot exceed this envelope.
    # Chat implicit caching has no write charge. No explicit cache controls.
    return MAX_INPUT * max(r["input"], r["max_write"]) + MAX_OUTPUT * r["output"]


def price(model, usage, started, ended):
    r = RATES[model]
    i, o, c, w, thinking = (
        usage[k] for k in ("input", "output", "cached", "cache_write", "reasoning")
    )
    ensure(
        all(type(x) is int and x >= 0 for x in (i, o, c, w, thinking))
        and 0 < i <= MAX_INPUT
        and thinking <= o <= MAX_OUTPUT
        and c + w <= i,
        "usage outside envelope",
    )
    ensure(not w or currency(model) == "USD", "unexpected explicit write")
    ensure(ended >= started, "clock reversal")
    budget = (i - w) * r["input"] + w * r["write"] + o * r["output"]
    cost = budget - c * (r["input"] - r["hit"])
    if r["peak"] and idle(started) and idle(ended) and ended - started < 3600:
        cost //= 2
    ensure(0 <= cost <= budget <= bound(model), "tariff exceeds envelope")
    return budget, cost


class Ledger:
    def __init__(self, path):
        self.path = path
        path.parent.mkdir(exist_ok=True, parents=True)
        self.history = historical()
        with self.transaction() as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS calls (
                uid TEXT PRIMARY KEY, phase TEXT NOT NULL, model TEXT NOT NULL,
                task TEXT NOT NULL, arm TEXT NOT NULL, rep INTEGER NOT NULL,
                round INTEGER NOT NULL, currency TEXT NOT NULL, request_hash TEXT NOT NULL,
                size INTEGER, hold INTEGER NOT NULL, started REAL NOT NULL, status TEXT NOT NULL,
                ended REAL, latency INTEGER, outcome TEXT, actual TEXT, usage TEXT, reply TEXT,
                charge INTEGER, estimate INTEGER, response_hash TEXT,
                UNIQUE(model,task,arm,rep,round))""")
            conn.execute(
                "CREATE TABLE IF NOT EXISTS guard (name TEXT PRIMARY KEY, value TEXT)"
            )
            for name, value in [
                ("batch", BATCH),
                ("history", digest(self.history)),
                ("tariffs", digest(RATES)),
                ("limits", digest(LIMIT)),
            ]:
                conn.execute("INSERT OR IGNORE INTO guard VALUES (?,?)", (name, value))
                ensure(
                    conn.execute(
                        "SELECT value FROM guard WHERE name=?", (name,)
                    ).fetchone()[0]
                    == value,
                    "ledger identity mismatch",
                )

    @contextmanager
    def transaction(self):
        conn = sqlite3.connect(self.path, isolation_level=None, timeout=60)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA synchronous=FULL")
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    def balance(self, conn, cur):
        prior = self.history[cur]["budget_charge_nano"]
        tally = conn.execute(
            """SELECT count(*), coalesce(sum(charge),0),
                 coalesce(sum(estimate),0),
                 coalesce(sum(CASE WHEN status='pending' THEN hold ELSE 0 END),0),
                 coalesce(sum(CASE WHEN status='unknown' THEN hold ELSE 0 END),0)
                 FROM calls WHERE currency=?""",
            (cur,),
        ).fetchone()
        n, paid, estimate, pending, unknown = tally
        return dict(
            requests=n,
            historical=prior,
            charge=paid,
            estimate=estimate,
            pending=pending,
            unknown=unknown,
            cap=LIMIT[cur],
            available=LIMIT[cur] - prior - paid - pending - unknown,
        )

    def balances(self):
        with self.transaction() as conn:
            return {c: self.balance(conn, c) for c in LIMIT}

    def rows(self):
        with self.transaction() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM calls ORDER BY uid")]

    def pause(self, cur, reason):
        with self.transaction() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO guard VALUES (?,?)", ("stop:" + cur, reason)
            )

    def reserve(self, slot, step, body):
        uid = slot.uid(step)
        model = slot.model
        from .providers import payload

        ensure(body["model"] == model, "identity mismatch")
        messages = body.get("input", body.get("messages"))
        ensure(
            body == payload(slot, json.loads(messages[1]["content"])),
            "body configuration drift",
        )
        cur = currency(model)
        size = len(wire(body))
        key = digest(body)
        stop = None
        with self.transaction() as conn:
            row = conn.execute("SELECT * FROM calls WHERE uid=?", (uid,)).fetchone()
            if row:
                if row["request_hash"] != key:
                    stop = "changed request digest"
                elif row["status"] == "pending":
                    raise Halt("unconfirmed dispatch")
                else:
                    return dict(row)
            elif conn.execute(
                "SELECT 1 FROM guard WHERE name=?", ("stop:" + cur,)
            ).fetchone():
                raise Halt("channel paused")
            elif size + 2048 > MAX_INPUT:
                raise ValueError("input limit")
            else:
                worst = bound(model)
                if self.balance(conn, cur)["available"] < worst:
                    stop = "budget envelope"
                else:
                    conn.execute(
                        """INSERT INTO calls
                      (uid,phase,model,task,arm,rep,round,currency,request_hash,size,hold,started,status)
                      VALUES (?,?,?,?,?,?,?,?,?,?,?,?,'pending')""",
                        (
                            uid,
                            slot.phase,
                            model,
                            slot.task,
                            slot.arm,
                            slot.repeat,
                            step,
                            cur,
                            key,
                            size,
                            worst,
                            time.time(),
                        ),
                    )
            if stop:
                conn.execute(
                    "INSERT OR IGNORE INTO guard VALUES (?,?)", ("stop:" + cur, stop)
                )
        if stop:
            raise Halt(stop)
        return None

    def finish(
        self,
        uid,
        *,
        latency,
        outcome,
        actual=None,
        usage=None,
        reply=None,
        response_id=None,
    ):
        ended = time.time()
        with self.transaction() as conn:
            item = conn.execute("SELECT * FROM calls WHERE uid=?", (uid,)).fetchone()
            ensure(item and item["status"] == "pending", "already closed")
            status, charge, estimate = "unknown", None, None
            if usage is not None:
                try:
                    charge, estimate = price(
                        item["model"], usage, item["started"], ended
                    )
                    status = "settled"
                except (KeyError, TypeError, ValueError):
                    usage, reply, outcome = None, None, "invalid_usage"
            rid = sha256(response_id.encode()).hexdigest() if response_id else None
            conn.execute(
                """UPDATE calls SET status=?, ended=?, latency=?, outcome=?, actual=?,
                usage=?, reply=?, charge=?, estimate=?, response_hash=? WHERE uid=?""",
                (
                    status,
                    ended,
                    latency,
                    outcome,
                    actual,
                    wire(usage).decode() if usage else None,
                    wire(reply).decode() if reply else None,
                    charge,
                    estimate,
                    rid,
                    uid,
                ),
            )
            return dict(
                conn.execute("SELECT * FROM calls WHERE uid=?", (uid,)).fetchone()
            )
