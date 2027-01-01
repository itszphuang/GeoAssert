import json
from pathlib import Path
import sys
from copy import deepcopy

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval"))
from aggregate import aggregate, validate_summary
from run_mini_eval import choose, tasks
from geoassert.contracts import assets, validate, validator
from geoassert.llm import Proposal, ReplayProvider


def matrix(data):
    return [
        dict(
            task_id=t["task_id"],
            condition=k,
            r0_sha256=t["r0_sha256"],
            model_version="fixture",
            selected="correct",
            initial="correct",
            visible=["PASS"],
            executable=True,
            skipped=False,
            signal=False,
            cost=dict(calls=0, input_tokens=0, output_tokens=0, latency_ms=0),
        )
        for t in data
        for k in "ABCDE"
    ]


def test_pending_and_missing():
    data = tasks()
    assert len(data) == 24 and len(set(t["r0_sha256"] for t in data)) == 24
    assert aggregate(data, [])["status"] == "EVAL_PENDING"
    summary = aggregate(data, matrix(data)[:1], model_version="fixture")
    assert summary["status"] == "EVAL_PARTIAL" and len(summary["missing"]) == 119
    assert summary["overall"]["conditions"]["C"]["missing"] == 24
    assert summary["overall"]["pairs"]["C_D"]["unresolved"] == 24


def test_complete_includes_failures_skips_and_unresolved():
    data = tasks()
    records = matrix(data)
    for i in range(5):
        records[i].update(
            initial="incorrect", selected="incorrect", visible=["FAIL"], signal=True
        )
    records[2].update(selected="correct", visible=["FAIL", "PASS"])
    records[8].update(selected="unresolved", visible=["UNVERIFIED"], skipped=True)
    records[9].update(selected="incorrect", visible=["PASS", "EXEC_ERROR"])
    result = aggregate(data, records, model_version="fixture")
    assert result["status"] == "EVAL_COMPLETE"
    c = result["overall"]["conditions"]
    assert c["A"]["detection"] is None and c["C"]["detection"] == dict(n=1, total=1)
    assert c["C"]["repairs"] == dict(n=1, total=1) and c["C"]["visible_pass_by"] == [
        23,
        24,
        24,
        24,
    ]
    assert c["D"]["unresolved"] == c["D"]["skipped"] == c["D"]["unverified"] == 1
    assert c["E"]["regressions"] == dict(n=1, total=23)
    assert result["overall"]["pairs"]["C_D"] == dict(
        wins=1, losses=0, ties=22, unresolved=1
    )
    assert result["overall"]["pairs"]["C_E"]["wins"] == 2
    assert result["families"]["washers"]["conditions"]["C"]["repairs"] == dict(
        n=0, total=0
    )
    wrong = deepcopy(result)
    wrong["overall"]["conditions"]["B"]["incorrect"] += 1
    with pytest.raises(ValueError):
        validate_summary(wrong)
    with pytest.raises(ValueError):
        aggregate(data, records + records[:1], model_version="fixture")
    records[1]["r0_sha256"] = "bad"
    with pytest.raises(ValueError):
        aggregate(data, records, model_version="fixture")


def test_b_cannot_see_geometry_and_c_cannot_see_independent_labels():
    row = tasks()[1]
    assert not choose(row, "B", ReplayProvider([]), in_process=True)["requests"]
    code = "result=cq.Workplane().box(57,23,11)"
    bad = {**row, "code": "raise ValueError('stop')"}
    b = choose(bad, "B", ReplayProvider([Proposal(code)]), in_process=True)
    assert set(b["requests"][0]) == {"requirements", "code", "execution_error"}
    selections = []
    for outcome in ["incorrect", "correct"]:
        provider = ReplayProvider([Proposal(code)])
        record = choose(
            dict(
                row,
                hidden_score=outcome,
                family="hidden_family",
                reference="hidden_reference",
            ),
            "C",
            provider,
            in_process=True,
        )
        selections.append((record["selected_round"], record["hash"]))
        assert "hidden" not in json.dumps(provider.requests)
    assert selections[0] == selections[1] and selections[0][0] == 1


def test_real_showcase():
    public = ROOT / "web/public"
    manifest = json.loads((public / "traces/manifest.json").read_text(encoding="utf8"))
    validator("manifest").validate(manifest)
    files = set(assets(manifest, public))
    rollback = False
    for c in manifest["cases"]:
        t = validate(
            json.loads((public / c["trace_url"]).read_text(encoding="utf8")), public
        )
        files.update(assets(t, public))
        assert (
            t["id"] == c["id"] and t["summary"]["selected_round"] == c["selected_round"]
        )
        assert t["provenance"]["defect_origin"] == "seeded"
        assert (
            c["before"] == t["rounds"][0]["coverage"]
            and c["after"] == t["rounds"][c["selected_round"]]["coverage"]
        )
        rollback |= any(r["decision"] == "rejected_rollback" for r in t["rounds"])
    assert rollback
    assert max(p.stat().st_size for p in files if p.suffix == ".glb") < 300000
    assert sum(p.stat().st_size for p in files) < 10000000
    assert (public / "traces/mini_eval.json").read_bytes() == (
        ROOT / "eval/summary.json"
    ).read_bytes()


def test_both_models_and_recorded_cases():
    from run_mini_eval import reproduce

    reproduce(verify=True)
    base = ROOT / "web/public"
    manifest = json.loads((base / "traces/recorded.json").read_text(encoding="utf8"))
    validator("manifest").validate(manifest)
    for c in manifest["cases"]:
        trace = validate(
            json.loads((base / c["trace_url"]).read_text(encoding="utf8")), base
        )
        assert (
            trace["provenance"]["mode"] == "recorded"
            and trace["provenance"]["defect_origin"] == "seeded"
        )
        assert trace["rounds"][0]["source"] == "scripted"
        assert all(r["source"] == "model" for r in trace["rounds"][1:])
        assert trace["provenance"]["model_version"] == "gpt-6.3-astra"
        assert all(r["usage"]["input_tokens"] > 0 for r in trace["rounds"][1:])


def test_presentation_delivery_budgets():
    from geoassert.presentation import (
        distribution_inventory,
        read,
        validate_media,
        validate_presentation,
    )

    public = ROOT / "web/public"
    registered = validate_presentation(read(public / "presentation.json"), public)
    inventory = distribution_inventory(public, registered)
    assert inventory["legacy_shared"]["files"] == 83
    assert inventory["legacy_data"]["max_glb"] < 300000
    assert inventory["legacy_data"]["bytes"] < 10000000
    assert inventory["v21"]["max_glb"] < 350000
    assert inventory["v21"]["bytes"] < 14000000
    assert len(validate_media(public)) == 6


@pytest.mark.parametrize(
    "legacy,max_glb,total", [(True, 300000, 10000000), (False, 350000, 14000000)]
)
def test_budget_strict_boundaries(legacy, max_glb, total):
    from geoassert.presentation import check_budget

    assert (
        check_budget({"a.glb": max_glb - 1, "b.json": total - max_glb}, legacy=legacy)[
            "bytes"
        ]
        == total - 1
    )
    for extra in (0, 1):
        with pytest.raises(ValueError, match="GLB budget"):
            check_budget({"a.glb": max_glb + extra}, legacy=legacy)
        with pytest.raises(ValueError, match="collection budget"):
            check_budget({"a.glb": 12, "b.json": total - 12 + extra}, legacy=legacy)
