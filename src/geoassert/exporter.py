"""Atomic CAD-frame exports. One mm/Z-up to Y-up rotation belongs to the viewer."""

from __future__ import annotations

import json
import math
import os
import re
from dataclasses import asdict
from pathlib import Path
from uuid import uuid4

import cadquery as cq

FRAME = {
    "unit": "mm",
    "up": "Z",
    "cad_to_viewer": [1, 0, 0, 0, 0, 0, -1, 0, 0, 1, 0, 0, 0, 0, 0, 1],
}


def atomic(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    with temp.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    temp.replace(path)


def write_json(path, data):
    atomic(
        path,
        (
            json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            + "\n"
        ).encode(),
    )


def props_record(props):
    data = asdict(props)
    data["bbox"] = list(data["bbox"].values())
    for key in ("loop_count", "shell_count"):
        data.pop(key)
    data["through_holes"] = data.pop("genus")
    for key in ("bbox_min", "bbox_max", "center"):
        data[key] = list(data[key])
    return data


def span_record(step):
    return {
        k: getattr(step, k)
        for k in (
            "index",
            "label",
            "target",
            "anchor",
            "start_line",
            "end_line",
            "col_offset",
            "end_col_offset",
        )
    } | {"step_source": step.source_slice or step.step_source}


def focus(shape, prev=None, tool=None):
    region, basis = shape, "whole_part"
    if prev is not None:
        delta = shape.Volume() - prev.Volume()
        if abs(delta) > max(prev.Volume() * 1e-6, 1e-10):
            try:
                changed = shape.cut(prev) if delta > 0 else prev.cut(shape)
                if changed.Solids():
                    region, basis = changed, "changed_volume"
            except Exception:
                pass
        elif tool:
            region, basis = tool, "tool"
    bb = region.BoundingBox()
    return dict(
        target=list(bb.center.toTuple()), radius=bb.DiagonalLength / 2, basis=basis
    )


def mesh_files(shape, directory, stem):
    import trimesh

    if not re.fullmatch("[a-zA-Z0-9_-]+", stem):
        raise ValueError("invalid artifact stem")
    d = Path(directory)
    tolerance = max(shape.BoundingBox().DiagonalLength / 800, 0.05)
    vertices, faces = shape.copy().tessellate(tolerance, 0.15)
    mesh = trimesh.Trimesh([p.toTuple() for p in vertices], faces, process=False)
    glb = trimesh.exchange.gltf.export_glb(mesh, include_normals=True)
    lines = []
    for edge in shape.Edges():
        points, _ = edge.sample(float(min(tolerance, 0.05)))
        if len(points) < 2:
            continue
        if edge.IsClosed():
            points.append(points[0])
        lines.append([[round(x, 3) for x in p.toTuple()] for p in points])
    atomic(d / (stem + ".glb"), glb)
    write_json(d / (stem + "_edges.json"), lines)
    return {"mesh_url": stem + ".glb", "edges_url": stem + "_edges.json"}


def step_file(shape, directory, stem):
    if not re.fullmatch("[a-zA-Z0-9_-]+", stem):
        raise ValueError("invalid artifact stem")
    p = Path(directory) / (stem + ".step")
    temp = p.with_name(f"{uuid4().hex}.step")
    cq.exporters.export(shape, str(temp), exportType="STEP")
    temp.replace(p)
    return p.name


def show_value(x):
    if isinstance(x, list):
        return " × ".join(show_value(i) for i in x)
    if isinstance(x, float):
        return f"{x:.6g}"
    if isinstance(x, bool):
        return str(x).lower()
    return "Unavailable" if x is None else str(x)


def result_record(r):
    exp = r.expected if r.expected is not None else r.assertion.value or r.assertion.raw
    return dict(
        check_id=r.assertion.id,
        scope=r.assertion.scope_text,
        status={True: "pass", False: "fail", None: "skip"}[r.passed],
        expected=exp,
        measured=r.measured,
        expected_display=show_value(exp),
        measured_display=show_value(r.measured),
        detail=r.detail,
        mapping=r.mapping,
        normalized_error=r.normalized_error,
        **({"implicated_step": r.step.index} if r.step else {}),
        **({"focus": list(r.focus)} if r.focus else {}),
    )


def snapshot_record(snap, directory, stem, previous=None, tool=None, terminal=False):
    if terminal:
        kind = snap.failure_kind
        data = dict(
            output=snap.step.target,
            completed=kind in (None, "invalid_output"),
            valid_output=snap.ok if kind in (None, "invalid_output") else None,
        )
        if kind:
            data["failure_kind"] = kind
    else:
        data = span_record(snap.step) | dict(
            ok=snap.ok, exec_time_ms=snap.exec_time_ms, assertions=[]
        )
    if snap.error:
        data["error"] = snap.error
    if snap.props and (not terminal or snap.ok):
        data["props"] = props_record(snap.props)
        if snap.artifacts:
            if directory:
                atomic(Path(directory) / (stem + ".glb"), snap.artifacts["mesh"])
                write_json(
                    Path(directory) / (stem + "_edges.json"), snap.artifacts["edges"]
                )
                data.update(mesh_url=stem + ".glb", edges_url=stem + "_edges.json")
            if not terminal and snap.artifacts.get("focus"):
                data["camera_focus_hint"] = snap.artifacts["focus"]
            if not terminal and tool and directory:
                data["tool_url"] = mesh_files(tool, directory, stem + "_tool")[
                    "mesh_url"
                ]
        elif directory and snap.shape is not None:
            data.update(mesh_files(snap.shape, directory, stem))
        if not terminal and snap.shape is not None:
            data["camera_focus_hint"] = focus(snap.shape, previous, tool)
            if tool and directory:
                data["tool_url"] = mesh_files(tool, directory, stem + "_tool")[
                    "mesh_url"
                ]
    if directory:
        write_json(Path(directory) / (stem + ".json"), data)
    return data
