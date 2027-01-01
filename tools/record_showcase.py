"""Separate, opt-in v2.1 recording campaign. Preflight never opens a connection.

This CLI is intentionally outside the installed service. No campaign has
authority merely because a preflight plan exists. The execution command requires
separate approval of that exact plan and a dedicated process-scoped credential.
It has no publication or automatic export operation.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from decimal import Decimal
from pathlib import Path

from geoassert.agent import run
from geoassert.contracts import require, validate
from geoassert.exporter import write_json
from geoassert.isolated import DockerRunner
from geoassert.presentation import read, sha
from geoassert.repair import contract_record, digest, freeze

ROOT = Path(__file__).resolve().parents[1]
CAMPAIGNS = ROOT / "results/recordings-v21"
sys.path[:0] = [str(ROOT / "eval"), str(ROOT / "examples/showcase_specs")]
from meter import (
    ASTRA,
    MAX_IN,
    RATES,
    SCALE,
    BudgetError,
    GateError,
    Meter,
    authorization,
)
from parts_v21 import cases
from providers import DSL, SCHEMA, SYSTEM, CampaignProvider, canonical

HOST = "https://api.openai.com/v1"
PHASE = (
    4  # Existing transport's Responses wire format only. Never its spending authority.
)
ALLOWED_FIELDS = [
    "requirements",
    "code",
    "contract",
    "error",
    "discrepancies",
    "instruction",
]


def inputs():
    result = []
    for case in cases():
        args = case.kwargs()
        checks = contract_record(freeze(case.code, args["checks"]))
        result.append(
            {
                "id": case.id,
                "prompt": digest(case.prompt),
                "initial": digest(case.code),
                "contract": digest(checks),
            }
        )
    return result


def plan(campaign, model, endpoint, image, repairs, cap):
    require(
        bool(re.fullmatch(r"[a-z][a-z0-9_-]{3,40}", campaign)),
        "new campaign ID required",
    )
    require(model == ASTRA and endpoint == HOST, "unsupported transport")
    require(
        bool(re.fullmatch("sha256:[0-9a-f]{64}", image)), "local runner digest required"
    )
    require(type(repairs) is int and 1 <= repairs <= 3, "repair policy out of range")
    require(
        bool(re.fullmatch(r"\d{1,9}(?:\.\d{1,9})?", str(cap))), "invalid USD ceiling"
    )
    amount = int(Decimal(cap) * SCALE)
    require(amount > 0, "positive ceiling required")
    cur, base, out, hit, write = RATES[model]
    require(cur == "USD", "unsupported currency")
    return {
        "campaign": campaign,
        "request_namespace": "v21/" + campaign,
        "model": model,
        "endpoint": endpoint,
        "path": "/responses",
        "service_tier": "default",
        "effort": "low",
        "max_output_tokens": 16384,
        "max_input_tokens": MAX_IN,
        "store": False,
        "max_repairs": repairs,
        "resampling": False,
        "transport_retries": 0,
        "policy": "C",
        "currency": cur,
        "cap_nano": amount,
        "cost_basis": "Operator must approve these per-token assumptions before execution",
        "rates_nano": {
            "input": base,
            "output": out,
            "cached": hit,
            "cache_write": write,
        },
        "reservation_nano": MAX_IN * max(base, write) + 16384 * out,
        "outgoing": ALLOWED_FIELDS,
        "system_hash": digest(SYSTEM + "\n" + DSL),
        "schema_hash": digest(SCHEMA),
        "image": image,
        "cases": inputs(),
        "implementation": {
            name: sha(ROOT / name)
            for name in (
                "eval/providers.py",
                "eval/meter.py",
                "src/geoassert/agent.py",
                "src/geoassert/repair.py",
                "src/geoassert/isolated.py",
                "tools/record_showcase.py",
            )
        },
    }


def directory(campaign):
    require(bool(re.fullmatch(r"[a-z][a-z0-9_-]{3,40}", campaign)), "invalid campaign")
    folder = CAMPAIGNS / campaign
    require(folder.resolve() == folder.absolute(), "campaign path redirection")
    return folder


def preflight(config=None):
    if config is None:
        return {
            "cases": inputs(),
            "status": "no dispatch",
            "provider_requests": 0,
            "required_approval": [
                "campaign",
                "model",
                "endpoint",
                "outgoing",
                "repairs",
                "image",
                "cap_usd",
                "rates_nano",
            ],
        }
    folder = directory(config["campaign"])
    folder.mkdir(parents=True, exist_ok=False)
    with (folder / "plan.json").open("xb") as f:
        f.write(canonical(config))
        f.flush()
        os.fsync(f.fileno())
    ledger = RecordingLedger(folder, config, create=True)
    return {
        "status": "awaiting separate authorization",
        "plan": config,
        "approval_digest": digest(config),
        "provider_requests": 0,
        "ledger": ledger.totals(),
    }


class RecordingLedger(Meter):
    """Single in-flight request, durable hard cap and exact settled replay only."""

    def __init__(self, folder, config, create=False):
        path = folder / "usage.sqlite"
        self.config = config
        self.plan_id = digest(config)
        self.folder = folder
        self.namespace = config["request_namespace"] + "/"
        self.allowed = {
            self.namespace + c["id"] + "/R" + str(n)
            for c in config["cases"]
            for n in range(1, config["max_repairs"] + 1)
        }
        if create:
            with path.open("xb"):
                pass
        require(
            path.is_file() and not path.is_symlink(), "missing or redirected ledger"
        )
        super().__init__(path)
        with self.locked() as db:
            if create:
                db.execute("CREATE TABLE campaign(plan_id TEXT PRIMARY KEY)")
                db.execute("INSERT INTO campaign VALUES(?)", (self.plan_id,))
            self.verify_id(db)

    def verify_id(self, db):
        if db.execute("SELECT plan_id FROM campaign").fetchone()[0] != self.plan_id:
            raise GateError("campaign mismatch")

    def available(self, db):
        self.verify_id(db)
        if (
            db.execute("SELECT 1 FROM stops").fetchone()
            or db.execute(
                "SELECT 1 FROM calls WHERE state!='settled' OR charged IS NULL OR reason!='ok'"
            ).fetchone()
        ):
            raise GateError(
                "unresolved response or usage. Reconcile before any further dispatch"
            )

    def reserve(self, uid, phase, body):
        p = self.config
        if (
            uid not in self.allowed
            or phase != PHASE
            or body.get("model") != p["model"]
            or body.get("store") is not False
            or body.get("reasoning") != {"effort": p["effort"]}
            or body.get("max_output_tokens") != p["max_output_tokens"]
            or body.get("text", {}).get("format", {}).get("schema") != SCHEMA
        ):
            raise GateError("request not in approved plan")
        messages = body.get("input", [])
        if (
            len(messages) != 2
            or messages[0] != {"role": "developer", "content": SYSTEM + "\n" + DSL}
            or messages[1].get("role") != "user"
            or set(json.loads(messages[1]["content"])) != set(p["outgoing"])
        ):
            raise GateError("unapproved payload")
        cur, amount, size, cap = authorization(p["model"], phase, body)
        if cur != p["currency"] or amount != p["reservation_nano"]:
            raise GateError("cost assumptions changed")
        key = digest(body)
        with self.locked() as db:
            self.available(db)
            prior = db.execute("SELECT * FROM calls WHERE id=?", (uid,)).fetchone()
            if prior:
                if prior["request_hash"] != key:
                    raise GateError("cannot change an existing attempt")
                return dict(prior)
            root, n = uid.rsplit("/R", 1)
            if (
                int(n) > 1
                and not db.execute(
                    "SELECT 1 FROM calls WHERE id=?", (root + "/R" + str(int(n) - 1),)
                ).fetchone()
            ):
                raise GateError("missing earlier attempt")
            spent = db.execute(
                "SELECT COALESCE(SUM(COALESCE(charged,reserve)),0) FROM calls"
            ).fetchone()[0]
            if spent + amount > p["cap_nano"]:
                raise BudgetError("approved currency ceiling reached")
            db.execute(
                """INSERT INTO calls(id,phase,model,currency,request_hash,wire_bytes,
                       max_tokens,reserve,started,state) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (
                    uid,
                    phase,
                    p["model"],
                    cur,
                    key,
                    size,
                    cap,
                    amount,
                    time.time(),
                    "pending",
                ),
            )
        return None

    def totals(self):
        rows = self.rows()
        return dict(
            requests=len(rows),
            cap_nano=self.config["cap_nano"],
            currency=self.config["currency"],
            **{
                state: sum(1 for r in rows if r["state"] == state)
                for state in ("pending", "unknown", "settled")
            },
            committed_nano=sum(
                r["charged"] if r["charged"] is not None else r["reserve"] for r in rows
            ),
        )


def approved(campaign, approval):
    folder = directory(campaign)
    config = read(folder / "plan.json")
    if not approval or digest(config) != approval:
        raise GateError("separate authorization of this exact plan is required")
    current = plan(
        campaign,
        config["model"],
        config["endpoint"],
        config["image"],
        config["max_repairs"],
        format(Decimal(config["cap_nano"]) / SCALE, "f"),
    )
    if config != current:
        raise GateError("plan, engine, input or rate drift")
    ledger = RecordingLedger(folder, config)
    with ledger.locked() as db:
        ledger.available(db)
    return config, ledger


def record(campaign, approval):
    config, ledger = approved(campaign, approval)
    folder = ledger.folder
    token = os.environ.get("GEOASSERT_RECORDING_TOKEN")
    if not token:
        raise GateError("no credential supplied for this campaign")

    def resolve(model):
        if model != config["model"]:
            raise GateError("unapproved model")
        return config["endpoint"], token

    runner = DockerRunner(config["image"], export=True)
    outcomes = {c["id"]: {"status": "pending"} for c in config["cases"]}

    def save():
        complete = sum(r["status"] == "measured" for r in outcomes.values())
        summary = {
            "cases": outcomes,
            "planned": len(outcomes),
            "measured": complete,
            "incomplete": len(outcomes) - complete,
            "usage": ledger.totals(),
            "public_export": False,
        }
        write_json(folder / "status.json", summary)
        return summary

    for case in cases():
        path = folder / case.id
        require(path.resolve() == path.absolute(), "redirected case")
        prefix = config["request_namespace"] + "/" + case.id
        try:
            if (path / "trace.json").exists():
                trace = validate(read(path / "trace.json"), path)
                require(
                    trace["provenance"]["model_version"] == config["model"]
                    and trace["run_id"] == campaign + "_" + case.id,
                    "record mismatch",
                )
            else:
                if path.exists() or any(
                    row["id"].startswith(prefix + "/") for row in ledger.rows()
                ):
                    raise GateError("interrupted attempt. Reconcile before resuming")
                path.mkdir()
                provider = CampaignProvider(
                    ledger,
                    resolve,
                    config["model"],
                    PHASE,
                    prefix,
                    effort=config["effort"],
                )
                args = case.kwargs()
                args.update(
                    provider=provider,
                    mode="recorded",
                    model_version=config["model"],
                    run_id=campaign + "_" + case.id,
                    isolated_runner=runner,
                    tools=None,
                    directory=path,
                    max_repairs=config["max_repairs"],
                    timeout=150,
                )
                trace = run(**args)
                write_json(
                    path / "receipts.json",
                    {"requests": provider.request_ids, "failure": provider.failure},
                )
            stop = trace["summary"]["stop_reason"]
            eligible = any(r["source"] == "model" for r in trace["rounds"])
            outcomes[case.id] = {
                "status": "measured"
                if eligible and stop not in ("cancelled", "error")
                else "incomplete",
                "stop": stop,
                "verdict": trace["summary"]["verdict"],
                "rounds": [
                    {
                        "i": r["round_index"],
                        "decision": r["decision"],
                        "coverage": r["coverage"],
                    }
                    for r in trace["rounds"]
                ],
            }
            if outcomes[case.id]["status"] != "measured":
                raise GateError("incomplete trajectory. No resampling")
        finally:
            save()
    return save()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    dry = commands.add_parser("preflight")
    dry.add_argument("--campaign")
    dry.add_argument("--model")
    dry.add_argument("--endpoint")
    dry.add_argument("--image")
    dry.add_argument("--max-repairs", type=int)
    dry.add_argument("--cap-usd")
    paid = commands.add_parser(
        "execute", help="Separate, metered execution only with documented authorization"
    )
    paid.add_argument("--campaign", required=True)
    paid.add_argument("--authorize-plan-sha256", required=True)
    paid.add_argument("--accept-paid-dispatch", action="store_true", required=True)
    args = parser.parse_args()
    if args.command == "execute":
        data = record(args.campaign, args.authorize_plan_sha256)
    else:
        fields = (
            args.campaign,
            args.model,
            args.endpoint,
            args.image,
            args.max_repairs,
            args.cap_usd,
        )
        if any(f is not None for f in fields) and not all(
            f is not None for f in fields
        ):
            parser.error("supply all campaign fields or none")
        data = preflight(plan(*fields) if args.campaign is not None else None)
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
