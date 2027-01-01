"""Contract-first agent for trusted local tasks and scripted or reviewed replays."""

from __future__ import annotations

import time
import uuid
from dataclasses import replace
from pathlib import Path

import cadquery as cq
import OCP

from . import __version__
from .assertions import parse_assertions
from .checker import check
from .contracts import validator, validate
from .exporter import (
    FRAME,
    span_record,
    snapshot_record,
    result_record,
    write_json,
    step_file,
)
from .llm import MOCK_CODE, MOCK_CHECKS, MockProvider, Proposal
from .repair import (
    changes,
    freeze,
    contract_record,
    fingerprint,
    fields,
    diff,
    feedback,
    digest,
    select,
    steps_of,
)


def _revision(code, revision):
    checks = []
    for item in revision:
        (a,) = parse_assertions(item["assertion"])
        checks.append(replace(a, id=item["id"]))
    return freeze(code, checks)


def run(
    prompt,
    code,
    checks,
    provider,
    *,
    trusted=False,
    max_repairs=3,
    policy="C",
    directory=None,
    case_id="custom",
    title="Local verification",
    category="custom",
    difficulty="custom",
    initial_source="user",
    defect_origin="unknown",
    mode="scripted",
    run_id=None,
    on_event=None,
    cancel=None,
    in_process=False,
    tools=None,
    timeout=30.0,
    model_version=None,
    isolated_runner=None,
):
    from .isolated import DockerRunner

    if isolated_runner is not None and (
        not isinstance(isolated_runner, DockerRunner) or in_process
    ):
        raise PermissionError("A pinned isolated runner is required for model code.")
    if not trusted and isolated_runner is None:
        raise PermissionError(
            "Only reviewed local programs may run without an isolated runner."
        )
    if policy not in {"C", "D", "E"} or not 0 <= max_repairs <= 3:
        raise ValueError("unsupported policy or budget")
    start = time.monotonic()
    run_id = run_id or uuid.uuid4().hex
    directory = Path(directory) if directory else None
    baseline = freeze(code, checks)
    original = contract_record(baseline)
    initial = Proposal(code, source=initial_source)
    seq = 0

    def emit(kind, **data):
        nonlocal seq
        seq += 1
        event = dict(schema_version="2.0", run_id=run_id, seq=seq, type=kind, data=data)
        validator("event").validate(event)
        if directory:
            write_json(directory / "events" / f"{seq:04}.json", event)
        if on_event:
            on_event(event)

    emit("plan_ready", contract=original)
    trace = dict(
        schema_version="2.0",
        id=case_id,
        run_id=run_id,
        title=title,
        category=category,
        difficulty=difficulty,
        prompt=prompt,
        geometry=FRAME,
        contract_assertions=original,
        rounds=[],
        provenance=dict(
            mode=mode,
            defect_origin=defect_origin,
            initial_source=initial_source,
            model_name=getattr(provider, "model", None),
            model_version=model_version,
            prompt_version="cad-v2.0",
            engine_version=__version__,
            cadquery_version=cq.__version__,
            occt_version=OCP.__version__,
        ),
    )
    best = None
    best_shape = None
    selected_step = None
    best_checks = baseline
    best_contract = original
    seen = set()
    reason = "budget"
    for i in range(max_repairs + 1):
        if cancel and cancel.is_set():
            reason = "cancelled"
            break
        parent = best["round_index"] if best else None
        active = best_checks
        if i:
            try:
                proposal = provider.propose(
                    feedback(prompt, best, best_contract, policy == "D")
                )
                if policy == "D" and proposal.revised is not None:
                    active = _revision(proposal.code, proposal.revised)
            except StopIteration:
                reason = "policy_stop"
                break
            except Exception:
                reason = "error"
                break
        else:
            proposal = initial
        if cancel and cancel.is_set():
            reason = "cancelled"
            break
        if proposal.source == "model" and isolated_runner is None:
            raise PermissionError(
                "Generated Python requires an isolated, network-disabled runner."
            )
        contract = contract_record(active)
        code = proposal.code
        fp = fingerprint(code)
        emit("round_started", round_index=i, parent_round=parent, code=code)
        emit("steps_split", steps=[span_record(s) for s in steps_of(code)])
        steps = []
        previous = None

        def persist(snap):
            nonlocal previous
            if snap.ok and not snap.props:
                return
            tool = (tools or {}).get((i, snap.step.index))
            s = snapshot_record(
                snap, directory, f"r{i}_s{snap.step.index}", previous, tool
            )
            steps.append(s)
            emit("step_executed", round_index=i, step=s)
            if snap.ok:
                previous = snap.shape

        execute = isolated_runner or check
        rep = execute(
            code,
            active,
            in_process=in_process,
            on_step=persist,
            cancel=cancel,
            timeout=timeout,
            remap=i > 0,
        )
        t = snapshot_record(rep.terminal, directory, f"r{i}_terminal", terminal=True)
        end = []
        unmapped = []
        by_index = {s["index"]: s for s in steps}
        for res in rep.results:
            item = result_record(res)
            if res.assertion.scope is None:
                end.append(item)
            elif res.step and res.step.index in by_index:
                by_index[res.step.index]["assertions"].append(item)
            else:
                unmapped.append(item)
        issues = [
            f"{r.assertion.id} {r.detail}" for r in rep.results if r.passed is not True
        ]
        if t.get("error"):
            issues.insert(0, t["error"])
        r = dict(
            round_index=i,
            parent_round=parent,
            source=proposal.source,
            code=code,
            contract_revision=digest(contract),
            diagnosis_summary=" · ".join(issues) or "No discrepancy measured.",
            repair_rationale=proposal.rationale,
            prompt_status="withheld" if proposal.source == "model" else "not_sent",
            unified_diff_from_parent=diff(best["code"], code, parent, i) if i else "",
            code_fingerprint=fp,
            verdict=rep.verdict.value,
            steps=steps,
            terminal=t,
            final_assertions=end,
            unmapped_assertions=unmapped,
            usage=proposal.usage,
        )
        if rep.infrastructure_error:
            r["infrastructure_error"] = rep.infrastructure_error
        r.update(fields(r, contract))
        if policy == "D" and i:
            r.update(
                revised_contract=contract, contract_changes=changes(original, contract)
            )
        if contract != original:
            # Blind remeasurement is used for the audit only. Never pass it to feedback.
            from .assertions import evaluate

            baseline_results = []
            for a in baseline:
                matched = [s for s in rep.snapshots if s.step.anchor == a.anchor]
                scope = (
                    rep.terminal
                    if a.scope is None
                    else matched[0]
                    if len(matched) == 1
                    else None
                )
                prev = next(
                    (
                        s
                        for s in rep.snapshots
                        if scope and s.step.index == scope.step.index - 1
                    ),
                    None,
                )
                baseline_results.append(result_record(evaluate(a, scope, prev)))
            shadow = dict(
                steps=[],
                final_assertions=baseline_results,
                unmapped_assertions=[],
                terminal=t,
            )
            if isolated_runner is not None:
                audit = isolated_runner(
                    code, baseline, timeout=timeout, remap=True, cancel=cancel
                )
                shadow["final_assertions"] = [
                    result_record(res) for res in audit.results
                ]
            r["baseline_coverage"] = fields(shadow, original)["coverage"]
        else:
            r["baseline_coverage"] = r["coverage"]
        decision, why = select(best, r, best_contract, contract)
        if i and policy == "E":
            decision, why = "accepted", "Rollback disabled. Retain the latest attempt."
        if decision in {"accepted", "initial"}:
            best = r
            best_checks = active
            best_contract = contract
            best_shape = rep.terminal.shape if rep.terminal.ok else None
            selected_step = (
                rep.terminal.artifacts.get("step") if rep.terminal.ok else None
            )
        r.update(
            decision=decision, decision_reason=why, retained_round=best["round_index"]
        )
        trace["rounds"].append(r)
        if directory:
            write_json(directory / f"r{i}.json", r)
        emit("round_verified", round=r)
        if best["verdict"] == "PASS":
            reason = "verified"
            break
        if (cancel and cancel.is_set()) or t.get("failure_kind") == "cancelled":
            reason = "cancelled"
            break
        if rep.infrastructure_error:
            reason = "error"
            break
        key = (fp, r["contract_revision"])
        if key in seen and (decision != "accepted" or policy == "E"):
            reason = "stagnated"
            break
        seen.add(key)
    if directory and best_shape is not None and reason == "verified":
        best["terminal"]["step_url"] = step_file(best_shape, directory, "selected")
    if directory and selected_step and reason == "verified":
        from .exporter import atomic

        atomic(directory / "selected.step", selected_step)
        best["terminal"]["step_url"] = "selected.step"
    trace["summary"] = dict(
        selected_round=best["round_index"] if best else None,
        stop_reason=reason,
        verdict=best["verdict"] if best else "UNVERIFIED",
        converged=reason == "verified",
        total_rounds=len(trace["rounds"]),
        initial_passed=trace["rounds"][0]["coverage"]["passed"] if best else 0,
        final_passed=best["coverage"]["passed"] if best else None,
        total_assertions=len(best_contract),
        total_latency_ms=round((time.monotonic() - start) * 1000, 2),
    )
    validate(trace, directory, policy=policy)
    if directory:
        write_json(directory / "trace.json", trace)
    if reason in {"error", "cancelled"}:
        emit(
            reason,
            reason="Cancelled."
            if reason == "cancelled"
            else "Provider or verification unavailable.",
            trace=trace,
        )
    else:
        emit("run_complete", trace=trace)
    return trace


def mock_run(**kwargs):
    return run(
        "Drill a 10 mm through bore in a 48 × 32 × 8 mm plate.",
        MOCK_CODE,
        MOCK_CHECKS,
        MockProvider(),
        trusted=True,
        initial_source="mock",
        defect_origin="seeded",
        **kwargs,
    )
