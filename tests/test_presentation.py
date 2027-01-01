from copy import deepcopy
from pathlib import Path

import pytest
from jsonschema import ValidationError

from geoassert.contracts import require, validate, validator
from geoassert.presentation import (
    check_station,
    film_for,
    read,
    sha,
    validate_presentation,
)
from geoassert.repair import fields, results_of

PUBLIC = Path(__file__).resolve().parents[1] / "web/public"
INDEX = read(PUBLIC / "presentation.json")
V21 = next(g for g in INDEX["collections"] if g["collection_id"] == "v21")


def case(role):
    entry = next(e for e in V21["cases"] if e["role"] == role)
    listing = read(PUBLIC / V21["manifest_url"])
    card = next(c for c in listing["cases"] if c["id"] == entry["case_id"])
    return deepcopy(entry), read(PUBLIC / card["trace_url"])


@pytest.mark.parametrize("role", ["port", "pin", "mirror", "cutters", "pitch", "blend"])
def test_qualified_station(role):
    e, t = case(role)
    check_station(e, validate(t, PUBLIC), True)
    r0, end = t["rounds"][0], t["rounds"][t["summary"]["selected_round"]]
    assert end["terminal"]["props"]["solid_count"] == 1
    assert end["terminal"]["props"]["is_valid"] and end["verdict"] == "PASS"
    assert all(c["status"] == "pass" for c in results_of(end))
    assert not any("step_url" in r["terminal"] for r in t["rounds"])
    assert len({r["contract_revision"] for r in t["rounds"]}) == 1
    if role == "port":
        assert film_for(t, e) == INDEX["film"]
        assert e["sections"][0]["residual_mm3"] > 0
        assert "residual_url" not in e["sections"][-1]
        assert t["rounds"][1]["score"] > r0["score"] and end["parent_round"] == 0
        assert e["sections"][0]["residual_mm3"] != next(
            r["measured"]
            for r in results_of(r0)
            if r["check_id"] == e["station"]["operation_check"]
        )
    if role == "blend":
        assert r0["verdict"] == "EXEC_ERROR" and not r0["terminal"].get("mesh_url")
        assert (
            r0["terminal"]["failure_kind"] == "exception"
            and r0["coverage"]["skipped"] > 0
        )
        assert e["stills"][0]["diagnostic_step"] == r0["steps"][-2]["index"]
    if role == "cutters":
        assert r0["steps"][-1]["assertions"][0]["measured"] == 0
        assert end["steps"][-1]["assertions"][0]["measured"] < 0
        assert len([a for a in r0["final_assertions"] if a["status"] == "fail"]) == 6
    if role == "mirror":
        tol = t["contract_assertions"][0]["tolerance"]
        assert (
            r0["final_assertions"][0]["measured"][0]
            > tol
            >= end["final_assertions"][0]["measured"][0]
        )
    if role == "pitch":
        assert r0["final_assertions"][0]["measured"] == pytest.approx(8)
        assert end["final_assertions"][0]["measured"] == pytest.approx(9)
        assert [r["terminal"]["props"]["bbox_max"][2] - 7 for r in (r0, end)] == [
            14,
            22,
        ]
    if role == "pin":
        assert [a["status"] for a in r0["final_assertions"][:3]] == ["fail"] * 3
        assert e["sections"][0]["probe"][3] > 2 * 12


@pytest.mark.parametrize(
    "mutate",
    [
        lambda i: i["collections"].pop(),
        lambda i: i["collections"][0]["cases"].pop(),
        lambda i: i["collections"][0].update(manifest_url="../recorded.json"),
        lambda i: i.update(presentation_version="2.0"),
        lambda i: i["film"].update(frames=839),
        lambda i: i["film"].update(unit="mm"),
        lambda i: i["film"].update(extra="not registered"),
    ],
)
def test_schema_rejects_bad_index(mutate):
    index = deepcopy(INDEX)
    mutate(index)
    with pytest.raises(ValidationError):
        validator("presentation").validate(index)


@pytest.mark.parametrize(
    "corruption",
    [
        "origin",
        "digest",
        "duplicate",
        "scope",
        "case",
        "cap",
        "stock",
        "probe",
        "missing_asset",
        "fake_poster",
        "diff",
        "coverage",
        "step",
        "role",
        "cues",
        "swapped",
        "camera",
        "model",
        "missing_mapping",
    ],
)
def test_semantic_validation(corruption):
    index = deepcopy(INDEX)
    g = index["collections"][0]
    f = index["film"]
    e = next(c for c in g["cases"] if c["role"] == "port")
    s = e["sections"][0]
    mutations = {
        "origin": lambda: g.update(manifest_url="traces/recorded.json"),
        "digest": lambda: e.update(trace_sha256="0" * 64),
        "duplicate": lambda: index["collections"].__setitem__(1, g),
        "scope": lambda: e["station"].update(scope="step"),
        "case": lambda: e.update(case_id="other"),
        "cap": lambda: s.update(point=[0, 1, 0]),
        "stock": lambda: s.update(residual_mm3=3.5),
        "probe": lambda: s["probe"].__setitem__(6, 3),
        "missing_asset": lambda: s.update(mesh_url="models/unknown.glb"),
        "fake_poster": lambda: e["stills"][0].update(diagnostic_step=1),
        "diff": lambda: f["patch"].__setitem__(1, "+not the accepted change"),
        "coverage": lambda: f.update(passed=8),
        "step": lambda: e["station"].update(step_index=9),
        "role": lambda: e.update(role="blend"),
        "cues": lambda: f["cues"][0].update(start=1),
        "swapped": lambda: e.update(
            trace_sha256=sha(PUBLIC / "traces/stepped_manifold.json")
        ),
        "camera": lambda: s.update(camera=[0, 0, 0]),
        "model": lambda: g.update(mode="recorded"),
        "missing_mapping": lambda: e["station"].update(operation_check="C99"),
    }
    mutations[corruption]()
    with pytest.raises(ValueError):
        validate_presentation(index, PUBLIC)


def test_missing_terminal_reading_cannot_become_zero_stock():
    e, t = case("port")
    end = t["rounds"][-1]
    end["final_assertions"][0].update(measured=None, status="skip")
    with pytest.raises(ValueError, match="residual"):
        check_station(e, t, True)


def test_prefix_is_not_a_substitute_when_execution_fails():
    _e, t = case("blend")
    r = t["rounds"][0]
    r["terminal"]["mesh_url"] = r["steps"][-2]["mesh_url"]
    with pytest.raises(ValueError, match="diagnostic mesh"):
        validate(t)


def test_no_evidence_in_failed_program_can_be_counted_as_pass():
    _, t = case("port")
    r = t["rounds"][0]
    status = fields(r, t["contract_assertions"])
    require(status["coverage"]["failed"] > 0, "seed missing")
    r["verdict"] = "PASS"
    with pytest.raises(ValueError, match="verdict"):
        validate(t)
