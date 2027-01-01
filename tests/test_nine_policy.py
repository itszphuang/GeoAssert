"""The fake transport returns a no-op on a public fixture. No model or keys."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))
from nine.plan import ROOT, MODELS, Slot, tasks, wire, digest
from nine.providers import call
from nine.meter import Ledger
from nine.policy import choose, Isolated, change_log, reason_for
from nine.seal import replay
from nine.freeze import historic_pins


def test_guardrails():
    required = [
        dict(
            id="A",
            required=True,
            expected=4,
            raw="volume=4",
            scope="final",
            anchor="final",
            relative=False,
            tolerance=0.01,
        )
    ]
    assert change_log(required, [dict(required[0], expected=3, raw="volume=3")])[0][
        "flags"
    ] == ["value_changed"]
    assert change_log(required, [dict(required[0], tolerance=1)])[0]["flags"] == [
        "relaxed"
    ]
    for candidate in ([], [dict(required[0], required=False)]):
        row = dict(verdict="PASS")
        assert (
            reason_for(row, candidate, required, {}, required, "D")[0] == "ineligible"
        )
        assert row["verdict"] == "UNVERIFIED"
    data = tasks()
    assert len(set(r["r0_sha256"] for r in data.values())) == 72
    assert len(set(t["design_id"] for t in data.values())) == 72
    assert historic_pins()["USD"]["requests"] == 72


@pytest.mark.skipif(
    not (ROOT / ".cache/runner.id").is_file(),
    reason="requires pinned isolated CAD image",
)
def test_independent_hidden_permutation(tmp_path):
    dataset = tasks()
    book = Ledger(tmp_path / "test.sqlite")

    def trial(arm):
        slot = Slot(MODELS[0], "T02", arm)
        t = dataset["T02"]
        calls = []

        def stub(body, _):
            calls.append(body)
            assert "expected_label" not in wire(body).decode()
            return 200, dict(
                model=slot.model,
                status="completed",
                usage=dict(input_tokens=1000, output_tokens=100, total_tokens=1100),
                output=[
                    dict(
                        type="message",
                        content=[
                            dict(
                                type="output_text",
                                text=wire(
                                    dict(
                                        code=t["code"], rationale="Fixture", revised=[]
                                    )
                                ).decode(),
                            )
                        ],
                    )
                ],
            )

        class Offline:
            def __init__(self):
                self.request_ids = []

            def propose(self, request):
                n = len(self.request_ids) + 1
                self.request_ids.append(slot.uid(n))
                return call(book, slot, n, request, None, stub)

        results = []
        for label in ("correct", "incorrect"):
            row = choose(
                dict(t, expected_label=label), slot, Offline(), Isolated(slot, tmp_path)
            )
            row = json.loads(wire(row))
            replay(
                row,
                slot,
                dict(t, expected_label=label),
                {r["uid"]: r for r in book.rows()},
            )
            row.pop("elapsed_ms")
            results.append(digest(row))
        assert results[0] == results[1] and len(calls) == len(row["requests"])
        if arm == "E":
            assert row["selected_round"] == 1
        else:
            assert row["selected_round"] == 0
        if arm == "D":
            assert row["rounds"][-1]["verdict"] == "UNVERIFIED"
            assert row["rounds"][-1]["decision"] == "ineligible"

    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(trial, "ABCDE"))
