"""Pure selection logic. No reference programs, hidden scores or fault labels."""

from __future__ import annotations

import ast
import difflib
import hashlib
import json
from dataclasses import replace

from .assertions import UNITS, expected, parse_assertions
from .splitter import split_steps


def digest(value):
    data = json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(data.encode()).hexdigest()


def fingerprint(code):
    try:
        return digest(ast.dump(ast.parse(code), include_attributes=False))
    except SyntaxError:
        return digest(code.strip())


def diff(old, new, parent, index):
    def lines(s):
        return [line + "\n" for line in s.splitlines()]

    return "".join(
        difflib.unified_diff(lines(old), lines(new), f"R{parent}.py", f"R{index}.py")
    )


def steps_of(code):
    try:
        return [s for s in split_steps(code) if not s.setup]
    except SyntaxError:
        return []


def freeze(code, assertions):
    by_index = {s.index: s.anchor for s in steps_of(code)}
    checks = (
        parse_assertions(assertions)
        if isinstance(assertions, str)
        else list(assertions)
    )
    ids = [a.id for a in checks]
    if len(set(ids)) != len(ids) or "" in ids:
        raise ValueError("contract IDs must be unique and nonempty")
    return tuple(
        replace(
            a,
            anchor=a.anchor
            or (
                "final"
                if a.scope is None
                else by_index.get(a.scope, f"unresolved:{a.scope}")
            ),
        )
        for a in checks
    )


def contract_record(checks):
    record = []
    for a in checks:
        try:
            exp = expected(a)
        except (ValueError, OverflowError):
            exp = a.value or a.raw
        record.append(
            dict(
                id=a.id,
                raw=a.raw,
                requirement=a.requirement,
                required=a.required,
                scope=a.scope_text,
                anchor=a.anchor,
                expected=exp,
                tolerance=a.tol,
                relative=a.tol_rel,
                unit=UNITS.get(a.key),
            )
        )
    return record


def changes(baseline, active):
    before = {c["id"]: c for c in baseline}
    after = {c["id"]: c for c in active}
    return [
        f"{cid}: "
        + (
            "deleted"
            if cid not in after
            else "added"
            if cid not in before
            else "revised (possible weakening)"
        )
        for cid in sorted(before.keys() | after.keys())
        if before.get(cid) != after.get(cid)
    ]


def results_of(round_):
    return (
        [c for step in round_["steps"] for c in step["assertions"]]
        + round_["final_assertions"]
        + round_["unmapped_assertions"]
    )


def evidence(round_, contract):
    required = {a["id"] for a in contract if a["required"]}
    return {r["check_id"]: r for r in results_of(round_) if r["check_id"] in required}


def count(results):
    statuses = [r["status"] for r in results.values()]
    return dict(
        required=len(statuses),
        passed=statuses.count("pass"),
        failed=statuses.count("fail"),
        skipped=statuses.count("skip"),
    )


def fields(round_, contract):
    data = evidence(round_, contract)
    cov = count(data)
    failed = [r for r in data.values() if r["status"] == "fail"]
    errors = [
        r["normalized_error"] for r in failed if r["normalized_error"] is not None
    ]
    unavailable = [r["check_id"] for r in failed if r["normalized_error"] is None]
    score = [
        int(not round_["terminal"]["completed"]),
        cov["failed"],
        cov["skipped"],
        sum(errors),
    ]
    signature = digest(
        [
            (cid, c["status"], c["measured"], c["detail"])
            for cid, c in sorted(data.items())
        ]
        + [(digest(contract), cov, round_["terminal"].get("failure_kind"))]
    )
    return dict(
        coverage=cov,
        score=score,
        report_signature=signature,
        unavailable_error_terms=unavailable,
    )


def select(best, candidate, old_contract, contract):
    if best is None:
        return "initial", "Initial program measured."
    old = evidence(best, old_contract)
    new = evidence(candidate, contract)
    lost = [
        cid
        for cid in old
        if cid in new and old[cid]["status"] != "skip" and new[cid]["status"] == "skip"
    ]
    if lost:
        return "ineligible", "Lost measurable evidence for " + ", ".join(lost) + "."
    if best["terminal"]["valid_output"] and not candidate["terminal"]["valid_output"]:
        return "ineligible", "Lost the valid terminal solid."
    if candidate.get("infrastructure_error"):
        return "ineligible", "Verifier unavailable."
    if (best["verdict"] == "PASS") != (candidate["verdict"] == "PASS"):
        if candidate["verdict"] == "PASS":
            return "accepted", "All required measurements passed."
        return "rejected_rollback", "A verified round is retained."
    if candidate["score"] < best["score"]:
        return (
            "accepted",
            "Improved the visible score without losing required evidence.",
        )
    return "rejected_rollback", "No score improvement. Retain the earlier round."


def feedback(prompt, parent, contract, mutable=False):
    problems = []
    for c in results_of(parent):
        if c["status"] == "pass":
            continue
        step = next(
            (s for s in parent["steps"] if s["index"] == c.get("implicated_step")), None
        )
        problems.append(
            dict(
                check=c["check_id"],
                status=c["status"],
                detail=c["detail"],
                span=step["step_source"] if step else None,
            )
        )
    return dict(
        requirements=prompt,
        code=parent["code"],
        contract=contract,
        error=parent["terminal"].get("error"),
        discrepancies=problems,
        instruction="Return a complete corrected CadQuery program assigning result. Explain the change briefly. "
        + (
            "You may revise visible checks. Preserve surviving IDs."
            if mutable
            else "Keep the contract fixed."
        ),
    )
