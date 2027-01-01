from copy import deepcopy
from threading import Event

import pytest
from jsonschema.exceptions import ValidationError

from geoassert.agent import mock_run, run
from geoassert.contracts import validate
from geoassert.llm import MOCK_CODE, MOCK_CHECKS, Proposal, ReplayProvider


def attempt(codes, *, code=MOCK_CODE, checks=MOCK_CHECKS, **opts):
    provider = ReplayProvider([Proposal(s) if isinstance(s, str) else s for s in codes])
    return run("Plate", code, checks, provider, trusted=True, in_process=True, **opts)


def test_anchor_equivalence_and_fail_to_skip_guard():
    trace = attempt(
        [MOCK_CODE.splitlines()[1], MOCK_CODE.replace("cutBlind(2)", "cutThruAll()")]
    )
    r0, r1, r2 = trace["rounds"]
    assert r1["decision"] == "ineligible" and r1["retained_round"] == 0
    assert r1["unmapped_assertions"][0]["status"] == "skip"
    assert r2["parent_round"] == 0 and r2["verdict"] == "PASS"
    assert (
        "--- R0.py" in r2["unified_diff_from_parent"]
        and "-result = result" in r2["unified_diff_from_parent"]
    )
    assert len(r2["steps"][1]["assertions"]) == 1


def test_real_rollback_and_normalized_ast_cycle():
    wrong = MOCK_CODE.replace("48, 32", "42, 32")
    trace = attempt([wrong, MOCK_CODE + " # spacing\n"])
    assert trace["rounds"][1]["decision"] == "rejected_rollback"
    assert trace["summary"]["stop_reason"] == "stagnated"
    assert trace["summary"]["selected_round"] == 0


def test_error_improves_on_same_ids():
    programs = [f"result=cq.Workplane().box({n},3,2)" for n in [5, 6, 7, 8]]
    trace = attempt(
        programs[1:], code=programs[0], checks="@assert bbox=(10,3,2) tol=0.01"
    )
    assert (
        trace["summary"]["selected_round"] == 3
        and trace["summary"]["stop_reason"] == "budget"
    )
    assert all(r["verdict"] == "FAIL" for r in trace["rounds"])
    assert [r["score"] for r in trace["rounds"]] == sorted(
        [r["score"] for r in trace["rounds"]], reverse=True
    )


def test_zero_budget_and_cancellation():
    assert attempt([], max_repairs=0)["summary"]["stop_reason"] == "budget"
    cancel = Event()
    cancel.set()
    trace = attempt([], cancel=cancel)
    assert (
        trace["summary"]["selected_round"] is None
        and trace["summary"]["stop_reason"] == "cancelled"
    )


def test_mutability_and_last_only():
    revised = Proposal(
        MOCK_CODE,
        revised=[{"id": "C04", "assertion": "@assert final bbox=(48,32,8) tol=10"}],
    )
    assert not attempt([revised])["summary"]["converged"]
    r = attempt([revised], policy="D")["rounds"][-1]
    assert (
        r["verdict"] == "PASS"
        and r["coverage"]["required"] == 1
        and r["baseline_coverage"]["required"] == 4
    )
    assert len(r["contract_changes"]) == 4
    assert attempt(["result=None"], policy="E")["summary"]["selected_round"] == 1


def test_untrusted_model_output_never_executes():
    with pytest.raises(PermissionError):
        attempt([Proposal("result=None", source="model")])
    with pytest.raises(PermissionError):
        run("a", MOCK_CODE, "", ReplayProvider([]))


def test_integrity():
    trace = mock_run(in_process=True)
    for key, val in [
        ("parent_round", 1),
        ("score", [0, 0, 0, 2]),
        ("retained_round", 0),
        ("verdict", "FAIL"),
        ("final_assertions", []),
        ("unified_diff_from_parent", "fabricated"),
    ]:
        broken = deepcopy(trace)
        broken["rounds"][1][key] = val
        with pytest.raises((ValueError, ValidationError)):
            validate(broken)
