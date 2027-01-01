"""Qualify trusted, authored examples before any release export.

Each attempt is append-only. A replay is reusable only under the same input lock.
No loaded trace, uploaded example or network response is ever executed here.
"""

from __future__ import annotations

import hashlib
import json
import traceback
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import cadquery as cq
import OCP

from geoassert.agent import run
from geoassert.contracts import require, validate
from geoassert.exporter import write_json
from geoassert.repair import contract_record, digest, freeze, results_of, steps_of


def sha(path: Path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path: Path):
    return json.loads(path.read_text(encoding="utf8"))


def lock(case):
    inputs = case.kwargs()
    contract = freeze(case.code, inputs["checks"])
    sources = [case.code] + [p.code for p in case.patches]
    for check in contract:
        if check.scope is not None:
            for code in sources:
                hits = [s for s in steps_of(code) if s.anchor == check.anchor]
                require(len(hits) == 1, f"{case.id}: ambiguous or missing {check.id}")
    return {
        "id": case.id,
        "prompt": case.prompt,
        "code": case.code,
        "checks": contract_record(contract),
        "edits": [{"code": p.code, "rationale": p.rationale} for p in case.patches],
        "engine": {"cadquery": cq.__version__, "occt": OCP.__version__},
    }


def reimport(work, trace):
    selected = trace["summary"]["selected_round"]
    end = trace["rounds"][selected]["terminal"]
    require(end["valid_output"] and end.get("step_url"), "no verified STEP")
    path = work / end["step_url"]
    body = cq.importers.importStep(str(path)).val()
    reference = end["props"]["volume"]
    result = {
        "id": trace["id"],
        "round": selected,
        "step_sha256": sha(path),
        "valid": body.isValid(),
        "solids": len(body.Solids()),
        "volume_mm3": body.Volume(),
        "recorded_mm3": reference,
        "abs_delta_mm3": abs(body.Volume() - reference),
        "cadquery": cq.__version__,
        "occt": OCP.__version__,
    }
    write_json(work / "step-check.json", result)
    require(
        result["valid"] and result["solids"] == 1 and result["abs_delta_mm3"] < 0.01,
        f"STEP reimport failed: {result}",
    )
    return result


def check_case(case, work):
    trace = validate(read(work / "trace.json"), work)
    expected = lock(case)
    require(read(work / "locked.json") == expected, "input drift")
    rounds = trace["rounds"]
    require(
        [r["code"] for r in rounds] == [case.code] + [p.code for p in case.patches],
        "did not measure every authored checkpoint",
    )
    require(trace["contract_assertions"] == expected["checks"], "contract drift")
    require(
        trace["summary"]["converged"] and rounds[-1]["verdict"] == "PASS",
        f"{case.id}: qualification incomplete",
    )
    require(
        all(s["status"] == "pass" for s in results_of(rounds[-1])), "missing evidence"
    )
    initial = rounds[0]
    require(
        initial["verdict"]
        == ("EXEC_ERROR" if case.category == "fillet_crash" else "FAIL"),
        "seed did not reproduce",
    )
    first = {s["check_id"]: s for s in results_of(initial)}
    if case.category == "compound_multi_round":
        require(
            rounds[1]["decision"] == "rejected_rollback"
            and rounds[2]["parent_round"] == 0
            and rounds[1]["score"] > initial["score"]
            and first["C01"]["measured"] > 0,
            "retained-parent example failed",
        )
    if case.category == "direction_error":
        require(
            abs(first["C01"]["measured"]) < 1e-6
            and all(first[f"C{i:02}"]["status"] == "fail" for i in range(5, 11)),
            "unexpected bolt-circle cut",
        )
    if case.category == "fillet_crash":
        require(
            initial["terminal"]["failure_kind"] == "exception"
            and initial["steps"][-1]["label"] == "fillet"
            and not initial["steps"][-1]["ok"]
            and initial["coverage"]["skipped"] > 0,
            "expected a real rim blend exception",
        )
    if case.category == "symmetry_violation":
        require(
            first["C01"]["status"] == first["C02"]["status"] == "fail",
            "no sampled symmetry or center-clearance contrast",
        )
    return trace


@contextmanager
def file_transport(work):
    """Retain trusted worker frames, using OCCT's file reader on the same bytes.

    OCP 7.8 on Windows can misread large BytesIO buffers, including a 67,903 B
    manifold that round-trips exactly via a binary file. Only the offline parent
    uses this I/O adapter. Neither worker, measurement nor selection is replaced.
    """
    reader = cq.Shape.importBin
    cache = work / "brep"
    cache.mkdir()

    def from_file(stream):
        if not isinstance(stream, BytesIO):
            return reader(stream)
        data = stream.getvalue()
        file = cache / (hashlib.sha256(data).hexdigest() + ".brep")
        if not file.exists():
            file.write_bytes(data)
        require(file.read_bytes() == data, "B-Rep transport mismatch")
        return reader(str(file))

    with patch.object(cq.Shape, "importBin", staticmethod(from_file)):
        yield


def qualify(cases, stage):
    stage.mkdir(exist_ok=True, parents=True)
    # Persist every planned contract before the first worker starts.
    locks = {case.id: lock(case) for case in cases}
    plan = stage / ("plan-" + digest(locks)[:16] + ".json")
    if not plan.exists():
        write_json(plan, locks)
    require(read(plan) == locks, "plan mismatch")
    runs = {}
    for case in cases:
        expected = locks[case.id]
        directory = stage / "runs" / case.id
        previous = [
            p.parent
            for p in directory.glob("*/qualified.json")
            if read(p.parent / "locked.json") == expected
        ]
        if previous:
            require(len(previous) == 1, "ambiguous qualified attempts")
            work = previous[0]
            check_case(case, work)
            result = read(work / "qualified.json")
            require(
                result["trace_sha256"] == sha(work / "trace.json")
                and result["step"]["step_sha256"] == sha(work / "selected.step"),
                "qualified input changed",
            )
        else:
            work = directory / uuid4().hex
            write_json(work / "locked.json", expected)
            print("Measuring", case.id, work.name, flush=True)
            try:
                with file_transport(work):
                    run(**case.kwargs(), trusted=True, directory=work, timeout=150)
                trace = check_case(case, work)
                step = reimport(work, trace)
                result = {
                    "id": case.id,
                    "run": work.relative_to(stage).as_posix(),
                    "trace_sha256": sha(work / "trace.json"),
                    "step": step,
                    "rounds": [
                        {
                            "round": r["round_index"],
                            "verdict": r["verdict"],
                            "decision": r["decision"],
                            "coverage": r["coverage"],
                            "parent": r["parent_round"],
                            "error": r["terminal"].get("error"),
                        }
                        for r in trace["rounds"]
                    ],
                }
                write_json(work / "qualified.json", result)
            except Exception:
                write_json(work / "failed.json", {"error": traceback.format_exc()})
                raise
        runs[case.id] = work
        print(case.id, result["step"]["abs_delta_mm3"], "mm³", flush=True)
    return runs
