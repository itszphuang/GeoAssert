"""Container-only verifier. No scoring rules, providers or credential interfaces."""

from __future__ import annotations

import base64
import io
import json
import os
import sys
from pathlib import Path
from dataclasses import asdict, replace

import cadquery as cq
from .assertions import parse_assertions
from .checker import check
from .exporter import snapshot_record
from .sandbox import supervise
from .types import Step


def packed(snapshot, stem, export, prev=None, terminal=False):
    data = dict(
        index=snapshot.step.index,
        ok=snapshot.ok,
        error=snapshot.error,
        kind=snapshot.failure_kind,
        elapsed=snapshot.exec_time_ms,
        props=asdict(snapshot.props) if snapshot.props else None,
    )
    if export and snapshot.shape is not None and snapshot.ok:
        row = snapshot_record(snapshot, "/tmp", stem, prev, terminal=terminal)
        data["mesh"] = base64.b64encode(
            Path("/tmp", row["mesh_url"]).read_bytes()
        ).decode()
        data["edges"] = json.loads(Path("/tmp", row["edges_url"]).read_bytes())
        if "camera_focus_hint" in row:
            data["focus"] = row["camera_focus_hint"]
        if terminal:
            cq.exporters.export(snapshot.shape, "/tmp/terminal.step")
            data["step"] = base64.b64encode(
                Path("/tmp/terminal.step").read_bytes()
            ).decode()
    return data


def evaluate(req):
    mode = req["mode"]
    if mode == "inspect":
        raw = base64.b64decode(req["brep"], validate=True)
        shape = cq.Shape.importBin(io.BytesIO(raw))
        bb = shape.BoundingBox()
        return dict(
            valid=bool(shape.isValid()),
            solids=len(shape.Solids()),
            volume=shape.Volume(),
            low=[bb.xmin, bb.ymin, bb.zmin],
            dims=[bb.xlen, bb.ylen, bb.zlen],
            inside=[bool(shape.isInside(tuple(p), 1e-6)) for p in req["points"]],
        )
    code = req["code"]
    if mode in {"execute", "terminal"}:
        step = Step(1, "terminal", "result", code, code)
        final = supervise([step], req["timeout"], terminal=True)[0]
        result = dict(kind=final.failure_kind, error=final.error)
        if mode == "terminal" and final.ok:
            data = io.BytesIO()
            final.shape.exportBin(data)
            result["brep"] = base64.b64encode(data.getvalue()).decode()
        return result
    checks = []
    for item in req["checks"]:
        (one,) = parse_assertions("@assert " + item["text"])
        checks.append(
            replace(
                one, id=item["id"], required=item["required"], anchor=item["anchor"]
            )
        )
    report = check(code, checks, timeout=req["timeout"], remap=req["remap"])
    steps = []
    prev = None
    for i, snap in enumerate(report.snapshots):
        steps.append(packed(snap, f"s{i}", req["export"], prev))
        if snap.ok and snap.shape is not None:
            prev = snap.shape
    results = [
        dict(
            id=r.assertion.id,
            step=r.step.index if r.step else None,
            passed=r.passed,
            measured=r.measured,
            expected=r.expected,
            detail=r.detail,
            unit=r.unit,
            mapping=r.mapping,
            focus=r.focus,
            normalized_error=r.normalized_error,
        )
        for r in report.results
    ]
    return dict(
        steps=steps,
        terminal=packed(report.terminal, "final", req["export"], terminal=True),
        results=results,
        infra=report.infrastructure_error,
        verdict=report.verdict.value,
    )


def main():
    if os.getuid() != 65534 or os.access("/site", os.W_OK) or os.path.exists("/mnt/c"):
        raise PermissionError("invalid runner context")
    payload = json.load(sys.stdin)
    result = evaluate(payload)
    print(json.dumps(result, allow_nan=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
