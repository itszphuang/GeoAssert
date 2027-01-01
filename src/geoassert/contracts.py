"""Portable schema checks plus semantic invariants that JSON Schema cannot express."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft7Validator

from .repair import fields, fingerprint, digest, diff, results_of, select, changes

ROOT = Path(__file__).resolve().parents[2]
RESOURCES = Path(__file__).resolve().parent / "resources"


def resource(name):
    if (ROOT / "pyproject.toml").is_file() and (ROOT / name).exists():
        return ROOT / name
    return RESOURCES / name


@lru_cache
def validator(name):
    if name not in {
        "trace",
        "event",
        "manifest",
        "evaluation",
        "presentation",
        "benchmark",
        "benchmark-records",
    }:
        raise ValueError("unknown schema")
    schema = json.loads(
        (resource("schemas") / f"{name}.schema.json").read_text(encoding="utf8")
    )
    Draft7Validator.check_schema(schema)
    return Draft7Validator(schema)


def require(condition, why):
    if not condition:
        raise ValueError(why)


def assets(obj, base):
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key.endswith("_url"):
                path = (base / value).resolve()
                require(
                    path.is_relative_to(base.resolve()) and path.is_file(),
                    f"asset unavailable: {value}",
                )
                yield path
            else:
                yield from assets(value, base)
    elif isinstance(obj, list):
        for item in obj:
            yield from assets(item, base)


def validate(trace, base=None, *, policy="C"):
    validator("trace").validate(trace)
    json.dumps(trace, allow_nan=False)
    if base is not None:
        list(assets(trace, Path(base)))
    rounds = trace["rounds"]
    original = trace["contract_assertions"]
    active = original
    retained = None
    previous = original
    for i, r in enumerate(rounds):
        require(
            r["round_index"] == i and r["parent_round"] == retained, "parent mismatch"
        )
        if "revised_contract" in r:
            require(policy == "D" and i > 0, "unexpected contract change")
            active = r["revised_contract"]
            require(
                changes(original, active) == r["contract_changes"], "unlogged change"
            )
        else:
            active = original
        require(r["contract_revision"] == digest(active), "contract mismatch")
        checks = {c["id"]: c for c in active}
        results = results_of(r)
        require(
            len(active) == len(checks) == len(results)
            and set(checks) == {c["check_id"] for c in results},
            "required and optional IDs must appear exactly once",
        )
        for c in results:
            a = checks[c["check_id"]]
            require(
                c["expected"] == a["expected"] and c["scope"] == a["scope"],
                "expectation mismatch",
            )
        require(
            all(c["scope"] == "final" for c in r["final_assertions"]),
            "nonfinal terminal result",
        )
        require(
            all(c["status"] == "skip" for c in r["unmapped_assertions"]),
            "unmapped result",
        )
        for s in r["steps"]:
            require(
                all(c.get("implicated_step") == s["index"] for c in s["assertions"]),
                "wrong step",
            )
        for k, value in fields(r, active).items():
            require(r[k] == value, f"invalid {k}")
        cov = r["coverage"]
        if active == original:
            require(r["baseline_coverage"] == cov, "baseline mismatch")
        t = r["terminal"]
        kind = t.get("failure_kind")
        require(
            t["completed"] == (kind in {None, "invalid_output"})
            and t["valid_output"] is ((kind is None) if t["completed"] else None),
            "invalid terminal state",
        )
        require(
            t["valid_output"]
            or not any(k in t for k in ("mesh_url", "edges_url", "step_url")),
            "diagnostic mesh promoted",
        )
        if kind in {"exception", "native_crash", "cancelled", "timeout"}:
            verdict = "EXEC_ERROR"
        elif kind == "invalid_output" or cov["failed"]:
            verdict = "FAIL"
        elif (
            r.get("infrastructure_error")
            or not t["valid_output"]
            or cov["skipped"]
            or not cov["required"]
        ):
            verdict = "UNVERIFIED"
        else:
            verdict = "PASS"
        require(r["verdict"] == verdict, "verdict mismatch")
        require(
            fingerprint(r["code"]) == r["code_fingerprint"], "code fingerprint mismatch"
        )
        parent = rounds[retained] if retained is not None else None
        require(
            r["unified_diff_from_parent"]
            == (diff(parent["code"], r["code"], retained, i) if parent else ""),
            "wrong parent diff",
        )
        decision, _ = select(parent, r, previous, active)
        if i and policy == "E":
            decision = "accepted"
        require(r["decision"] == decision, "selection rule mismatch")
        if decision in {"initial", "accepted"}:
            retained = i
            previous = active
        require(r["retained_round"] == retained, "invalid retention")
    result = trace["summary"]
    require(
        result["selected_round"] == retained and result["total_rounds"] == len(rounds),
        "selection mismatch",
    )
    if retained is not None:
        chosen = rounds[retained]
        require(
            result["verdict"] == chosen["verdict"]
            and result["final_passed"] == chosen["coverage"]["passed"]
            and result["initial_passed"] == rounds[0]["coverage"]["passed"]
            and result["total_assertions"] == len(previous),
            "summary mismatch",
        )
    else:
        require(
            result["verdict"] == "UNVERIFIED" and result["final_passed"] is None,
            "absent selection",
        )
    require(
        result["converged"]
        == (result["verdict"] == "PASS")
        == (result["stop_reason"] == "verified"),
        "convergence mismatch",
    )
    return trace
