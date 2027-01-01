"""Small synthetic accounting examples. No production results are assumed."""

import copy
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))
from nine.aggregate import metric, compare, variability
from nine.plan import HERE, REPEATS, read, ROOT
from nine.independent import rejudge
from nine.verify import verify
from geoassert.benchmark import load_index, load_records, validate_index


def delivery(initial, after, amount=0):
    calls = []
    if amount != 0:
        calls = [
            dict(
                status="settled" if amount else "unknown",
                outcome="ok" if amount else "timeout",
                estimate=amount,
                charge=amount,
                hold=456,
                latency=42,
            )
        ]
    return dict(
        initial=initial,
        outcome=after,
        signal=bool(calls),
        calls=calls,
        skipped=0,
        rewritten=False,
        modified=False,
        revised=False,
        weakened=False,
        retargeted=False,
        failure="timeout" if amount is None else None,
        elapsed_ms=100,
    )


def test_planned_denominators_and_uncertain_money():
    rows = [
        delivery("incorrect", "correct", 12),
        delivery("correct", "incorrect", 21),
        delivery("correct", "correct"),
        delivery("incorrect", "unresolved", 3),
    ]
    v = metric(rows)
    assert v["planned"] == 4
    assert v["initial_good"] == 2 and v["initial_bad"] == 2
    assert v["repaired"] == v["regressed"] == 1
    assert v["unresolved_bad"] == 1 and v["unresolved_good"] == 0 and v["no_call"] == 1
    assert v["cost_nano"] == 36 and v["bill"]["calls"] == 3
    missing = metric(rows + [delivery("incorrect", "missing")])
    assert (
        missing["missing"] == 1
        and missing["cost_nano"] is None
        and missing["no_call"] == 1
    )
    disputed = metric(rows + [delivery("incorrect", "unresolved", None)])
    assert disputed["cost_nano"] is None and disputed["bill"]["held_nano"] == 456
    assert disputed["bill"]["known_nano"] == 36
    good = metric([delivery("correct", "correct")])
    assert good["initial_bad"] == good["repaired"] == good["cost_nano"] == 0


def test_pairs_and_independent_repetitions():
    ids = ("a", "b", "c", "d", "e")
    rows = {}
    for tid, b, c in zip(
        ids,
        ["incorrect", "correct", "incorrect", "missing", "correct"],
        ["correct", "incorrect", "incorrect", "correct", "unresolved"],
        strict=True,
    ):
        for arm, result in (("B", b), ("C", c)):
            rows[tid, arm, 0] = delivery("incorrect", result)
    assert compare(rows, ids, "B") == dict(wins=1, losses=1, ties=1, unresolved=2)
    runs = {
        (t, "C", i): delivery("incorrect", "correct", i * 3)
        for t in REPEATS
        for i in range(3)
    }
    runs[REPEATS[0], "C", 1] = delivery("incorrect", "incorrect", 15)
    runs[REPEATS[1], "C", 2] = delivery("incorrect", "unresolved", None)
    report = variability(runs)
    assert report["consistent"] == 10 and report["complete"] == 11
    assert report["details"][0]["cost_nano"] == [0, 15, 6]
    assert report["details"][1]["cost_nano"] == [0, 3, None]


def test_location_and_designated_terminal():
    spec = read(HERE / "rubrics.json")["M04"]
    p = dict(
        solids=1,
        valid=True,
        dims=spec["dims"],
        low=spec["low"],
        volume=spec["volume"],
        inside=[True] * len(spec["inside"]) + [False] * len(spec["outside"]),
    )
    receipt = dict(measurements=p, outcome="correct", reason="all tests")
    assert rejudge(receipt, spec) == "correct"
    p["inside"][0] = False
    with pytest.raises(ValueError):
        rejudge(receipt, spec)
    assert (
        rejudge(dict(receipt, outcome="incorrect", reason="location"), spec)
        == "incorrect"
    )
    assert (
        rejudge(dict(outcome="incorrect", reason="invalid_output"), spec) == "incorrect"
    )
    assert (
        rejudge(dict(outcome="unresolved", reason="infrastructure"), spec)
        == "unresolved"
    )


def test_public_recomputation_and_tamper_detection():
    result = verify()
    assert result["main"] == 3240 and result["repeat"] == 216
    base = ROOT / "web/public/benchmark/v2"
    index = load_index(base)
    assert sum(m["missing"] for m in index["models"]) == result["missing"]
    changed = copy.deepcopy(index)
    changed["models"][0]["groups"]["complex"]["arms"]["C"]["correct"] += 1
    with pytest.raises(ValueError):
        validate_index(changed)
    with pytest.raises(ValueError):
        load_records(base, index, dict(index["models"][0], sha256="0" * 64))
