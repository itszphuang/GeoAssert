"""No network calls. Freeze reviewed replay selections before offline scoring."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from aggregate import aggregate, validate_summary
from geoassert.agent import run
from geoassert.contracts import require
from geoassert.exporter import write_json
from geoassert.sandbox import supervise
from geoassert.types import Step

ROOT = Path(__file__).resolve().parent


def sha(code):
    return sha256(code.encode()).hexdigest()


def tasks():
    freeze = json.loads((ROOT / "freeze.json").read_text())
    for p, h in freeze["sha256"].items():
        require(
            sha256((ROOT / p).read_bytes()).hexdigest() == h,
            "input changed since freeze: " + p,
        )
    rows = [
        json.loads(line)
        for line in (ROOT / "tasks.jsonl").read_text(encoding="utf8").splitlines()
    ]
    require(all(sha(t["code"]) == t["r0_sha256"] for t in rows), "changed R0")
    return rows


def choose(task, condition, provider, *, in_process=False):
    """Only these public fields can cross into the policy."""
    code, prompt, checks = (task[k] for k in ("code", "prompt", "checks"))
    rounds = []
    trace = None
    missing = False
    if condition in ("A", "B"):
        rounds.append(dict(code=code))
        if condition == "B":
            for _ in range(3):
                s = supervise(
                    [Step(1, "terminal", "result", code, code)],
                    terminal=True,
                    in_process=in_process,
                )[0]
                if s.ok or s.failure_kind == "invalid_output":
                    break
                if s.failure_kind == "infrastructure":
                    missing = True
                    break
                try:
                    p = provider.propose(
                        dict(requirements=prompt, code=code, execution_error=s.error)
                    )
                except (StopIteration, ValueError):
                    missing = True
                    break
                require(p.source != "model", "unreviewed model program")
                code = p.code
                rounds.append(dict(code=code, usage=p.usage))
        selected = len(rounds) - 1
    else:
        trace = run(
            prompt,
            code,
            checks,
            provider,
            policy=condition,
            trusted=True,
            in_process=in_process,
        )
        rounds = trace["rounds"]
        selected = trace["summary"]["selected_round"]
        missing = trace["summary"]["stop_reason"] in {
            "policy_stop",
            "error",
            "cancelled",
        }
    return dict(
        rounds=rounds,
        selected_round=selected,
        hash=sha(rounds[selected]["code"]),
        missing_provider=missing,
        trace=trace,
        requests=provider.requests,
    )


def reconcile(records, model):
    for r in records:
        receipts = r["receipts"]
        cost = r["cost"]
        require(len(receipts) == cost["calls"], "usage count")
        require(r["selected_round"] in range(len(r["visible"])), "round outside trace")
        if r["condition"] in "BE":
            require(
                r["selected_round"] == len(r["visible"]) - 1, "latest delivery required"
            )
        if r["selected_round"] == 0:
            require(r["selected_sha256"] == r["r0_sha256"], "changed initial code")
        require(
            cost["latency_ms"] == sum(c["elapsed_ms"] for c in receipts),
            "latency mismatch",
        )
        require(
            cost["estimated"] == sum(c["cost_nano"] or 0 for c in receipts) / 10**9,
            "cost mismatch",
        )
        require(
            cost["unknown"]
            == sum(c["reservation_nano"] for c in receipts if c["cost_nano"] is None)
            / 10**9,
            "unknown reservation mismatch",
        )
        for key in ("input", "output", "reasoning"):
            if all(c["usage"] is not None for c in receipts):
                require(
                    cost[key + "_tokens"] == sum(c["usage"][key] for c in receipts),
                    "token mismatch",
                )
        require(r["modified"] == bool(r["changes"]), "revision mismatch")
        require(
            r["weakened"]
            == any(
                c["action"] in {"deletion", "made_optional", "wider_tolerance"}
                for c in r["changes"]
            ),
            "weakening mismatch",
        )
    settings = (
        "medium reasoning · Standard"
        if model.startswith("gpt-")
        else "thinking off · Beijing"
    )
    return aggregate(
        tasks(),
        records,
        model_version=model,
        provenance=settings + " · constructed initial programs",
    )


def reproduce(verify=False):
    dataset = tasks()
    public = ROOT.parent / "web/public/traces"
    for key, model in (("sol", "gpt-6.2-sol"), ("flash", "deepseek-v4.1-flash-1214")):
        ledger = ROOT / "records" / (key + ".json")
        suffix = "" if key == "sol" else "_flash"
        dests = [
            ROOT / ("summary" + suffix + ".json"),
            public / ("mini_eval" + suffix + ".json"),
        ]
        summary = aggregate(dataset, [])
        if ledger.exists():
            records = json.loads(ledger.read_text(encoding="utf8"))
            summary = reconcile(records, model)
            artifact = public / ("records_" + key + ".json")
            if not verify:
                write_json(artifact, records)
            require(
                ledger.read_bytes() == artifact.read_bytes(), "task records changed"
            )
        validate_summary(summary)
        for dest in dests:
            if not verify:
                if (
                    not ledger.exists()
                    and dest.exists()
                    and json.loads(dest.read_text())["status"] != "EVAL_PENDING"
                ):
                    raise ValueError("preserve previous evidence")
                write_json(dest, summary)
            require(
                json.loads(dest.read_text(encoding="utf8")) == summary,
                "aggregate drift",
            )
        print(model, summary["status"])


def main():
    parser = argparse.ArgumentParser(
        description="Offline recomputation from the sealed, sanitized ledgers"
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Compare Python and website summaries without writing",
    )
    reproduce(parser.parse_args().verify)


if __name__ == "__main__":
    main()
