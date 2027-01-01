"""Turn qualified worker solids into a self-contained presentation staging tree."""

from __future__ import annotations

import hashlib
import math
from pathlib import Path

import cadquery as cq
import numpy as np
import trimesh
from qualify import read, sha

from geoassert.assertions import numbers, parse_assertions
from geoassert.contracts import require, validate
from geoassert.exporter import atomic, mesh_files, write_json
from geoassert.repair import results_of

SOURCE = "Seeded defect · Scripted repair · OCCT measured"
# CAD directions, before the one Z-up to Y-up transform. No screen-space offsets.
DIRECTIONS = {
    "compound_multi_round": [0.66, -1.3, 0.96],
    "direction_error": [0.58, -1.15, 1.18],
    "fillet_crash": [0.83, -1.35, 1.12],
    "topology_hole": [0.83, -1.48, 0.89],
    "dimension_drift": [0.68, -1.25, 1.04],
    "symmetry_violation": [0.48, -1.05, 1.78],
}
ROLES = dict(zip(DIRECTIONS, ("port", "cutters", "blend", "pin", "pitch", "mirror")))


class Geometry:
    def __init__(self, work, public, case_id):
        self.work = work
        self.public = public
        self.prefix = Path("models/v21") / case_id
        self.bodies = []
        for path in sorted((work / "brep").glob("*.brep")):
            require(sha(path) == path.stem, "modified worker frame")
            shape = cq.Shape.importBin(str(path))
            self.bodies.append((shape, path.stem, shape.Volume(), shape.Area()))
        self.links = {}

    def original(self, body):
        props = body["props"]
        matches = [
            (s, h)
            for s, h, v, a in self.bodies
            if abs(v - props["volume"]) < 1e-6
            and abs(a - props["area"]) < 1e-6
            and np.allclose(s.Center().toTuple(), props["center"], atol=1e-6, rtol=0)
        ]
        # A no-op cut may change B-Rep serialization but leave every mesh and edge
        # untouched. Require an exact export match in addition to mass properties.
        for solid, frame in matches:
            folder = self.work / "alignment"
            files = mesh_files(solid, folder, frame)
            if all(
                sha(folder / file) == sha(self.work / body[k])
                for k, file in files.items()
            ):
                return solid, frame
        raise ValueError("no registered worker frame for " + body["mesh_url"])

    def publish(self, file):
        data = file.read_bytes()
        suffix = file.suffix
        name = self.prefix / (hashlib.sha256(data).hexdigest()[:20] + suffix)
        out = self.public / name
        if out.exists():
            require(out.read_bytes() == data, "asset collision")
        else:
            atomic(out, data)
        self.links[file.name] = name.as_posix()
        return name.as_posix()

    def geometry(self, shape, stem, edges=True):
        work = self.work / "inspection"
        generated = mesh_files(shape, work, stem)
        return {
            key: self.publish(work / file)
            for key, file in generated.items()
            if edges or key == "mesh_url"
        }


def section(geo, trace, r, y):
    """Keep y >= plane. Publish both the full measured common and its visible half."""
    body, origin = geo.original(r["terminal"])
    check = next(
        c
        for c in trace["contract_assertions"]
        if c["scope"] == "final" and c["id"] == "C01"
    )
    value = next(q for q in r["final_assertions"] if q["check_id"] == check["id"])
    (a,) = parse_assertions("@assert final " + check["raw"])
    require(
        a.key == "clear" and not a.tol_rel and value["status"] != "skip",
        "no absolute probe",
    )
    probe = numbers(a.value, 7)
    x, py, z, dx, dy, dz, radius = probe
    require(py == y and dy == 0, "section is off the bore axis")
    tool = cq.Solid.makeCylinder(
        radius, math.hypot(dx, dy, dz), (x, y, z), (dx, dy, dz)
    )
    common = body.intersect(tool)
    residual = max(common.Volume(), 0.0)
    require(abs(residual - value["measured"]) <= a.tol, "different probe or body")
    keep = cq.Solid.makeBox(600, 300, 600, (-300, y, -300))
    cut = body.intersect(keep)
    require(cut.isValid() and cut.Solids(), "invalid section")
    caps = [
        f
        for f in cut.Faces()
        if f.geomType() == "PLANE"
        and abs(f.Center().y - y) < 1e-6
        and f.normalAt().y < -0.999999
    ]
    require(caps and all(f.isValid() for f in caps), "open or empty section")
    key = "r" + str(r["round_index"])
    geometry = geo.geometry(cut, key + "_section")
    # Use the OCCT cap's perimeter, including openings. No overlay plane across voids.
    wires = []
    for face in caps:
        for edge in face.Edges():
            pts, _ = edge.sample(0.03)
            if edge.IsClosed():
                pts.append(pts[0])
            if len(pts) > 1:
                wires.append([[round(v, 4) for v in p.toTuple()] for p in pts])
    outline = geo.work / "inspection" / (key + "_cut_line.json")
    write_json(outline, wires)
    geometry.update(outline_url=geo.publish(outline))
    if residual > a.tol:
        visible = common.intersect(keep)
        require(visible.isValid() and visible.Volume() > 0, "hidden residual")
        geometry.update(
            residual_url=geo.geometry(common, key + "_stock", False)["mesh_url"],
            visible_url=geo.geometry(visible, key + "_half_stock", False)["mesh_url"],
        )
    # Offset by a few microns into the solid to test open and stopped sections.
    for fraction in (0.05, 0.35, 0.6, 0.95):
        point = (x + dx * fraction, y + 0.005, z + dz * fraction)
        require(cut.isInside(point) == body.isInside(point), "false cap at bore")
        if value["status"] == "pass":
            require(not cut.isInside(point), "open passage filled by cap")
    if trace["category"] == "compound_multi_round":
        require(not cut.isInside((-24, 0.01, 5)), "known open left probe occluded")
        require(
            cut.isInside((24, 0.01, 5)) == (value["status"] == "fail"), "incorrect exit"
        )
    return dict(
        round=r["round_index"],
        scope="final",
        check_id=check["id"],
        brep_sha256=origin,
        point=[0, y, 0],
        normal=[0, 1, 0],
        camera=[0.27, -1.6, 0.61],
        probe=probe,
        residual_mm3=residual,
        image_url=f"inspection/v21/{trace['id']}_{key}_section.webp",
        **geometry,
    )


def registration(trace, public, url, collection, sections=None):
    role = ROLES[trace["category"]]
    first = trace["rounds"][0]
    group = collection == "v21"
    result = next(
        q
        for q in results_of(first)
        if q["status"] != "pass" and (not group or q["check_id"] == "C01")
    )
    if role == "blend":
        result = next(q for q in first["unmapped_assertions"] if q["status"] == "skip")
    step = result.get("implicated_step")
    if role == "blend":
        # An execution failure has no successful measurement at the failing operation.
        step = None
    layer = (
        "section"
        if sections
        else "tool"
        if role == "cutters"
        else "plane"
        if role == "mirror"
        else "solid"
    )
    station = {
        "round": 0,
        "step_index": step,
        "check_id": result["check_id"],
        "layer": layer,
        "scope": "step"
        if step is not None
        else "unmapped"
        if result in first["unmapped_assertions"]
        else "final",
    }
    if group and role == "port":
        station["operation_check"] = next(
            a["id"]
            for a in trace["contract_assertions"]
            if a["scope"] != "final" and a["raw"].startswith("clear=")
        )
    prefix = f"inspection/{collection}/{trace['id']}"
    stills = []
    for r in trace["rounds"]:
        diagnostic = (
            None
            if r["terminal"].get("mesh_url")
            else next(s["index"] for s in reversed(r["steps"]) if s.get("mesh_url"))
        )
        stills.append(
            {
                "round": r["round_index"],
                "diagnostic_step": diagnostic,
                "image_url": f"{prefix}_r{r['round_index']}.webp",
            }
        )
    entry = {
        "case_id": trace["id"],
        "role": role,
        "trace_sha256": sha(public / url),
        "station": station,
        "camera": DIRECTIONS[trace["category"]],
        "stills": stills,
        "sections": sections or [],
    }
    if group and role in {"cutters", "pin"}:
        entry["gap"] = {
            "round": 0,
            "step_index": step,
            "before_url": prefix + "_gap.webp",
            "after_url": prefix + "_reveal.webp",
        }
    return entry


def export_case(case, work, public):
    geo = Geometry(work, public, case.id)
    t = validate(read(work / "trace.json"), work)
    sections = []
    evidence = []
    for r in t["rounds"]:
        if t["category"] in {"compound_multi_round", "topology_hole"}:
            sections.append(
                section(
                    geo, t, r, 0 if t["category"] == "compound_multi_round" else -12
                )
            )
        if t["category"] == "dimension_drift":
            solid, _ = geo.original(r["terminal"])
            top = solid.BoundingBox().zmax
            xs = sorted(
                f.Center().x
                for f in solid.Faces()
                if f.geomType() == "PLANE"
                and abs(f.Center().z - top) < 1e-6
                and f.normalAt().z > 0.999
            )
            pitch = 8 if r["round_index"] == 0 else 9
            require(
                len(xs) == 9
                and np.allclose(xs, np.arange(-4, 5) * pitch)
                and abs(top - 7 - (14 if pitch == 8 else 22)) < 1e-6,
                "not the intended nine fin tops",
            )
            evidence.append(
                {"round": r["round_index"], "fin_x_mm": xs, "height_mm": top - 7}
            )
        for s in [*r["steps"], r["terminal"]]:
            s.pop("step_url", None)
            if "tool_url" in s:
                tool = case.tools[(r["round_index"], s["index"])]
                body, _ = geo.original(s)
                overlap = tool.intersect(body).Volume()
                require(
                    abs(overlap) < 1e-6 and len(tool.Solids()) == 6,
                    "cutters intersect stock",
                )
                evidence.append(
                    {
                        "round": r["round_index"],
                        "step": s["index"],
                        "tool_centers": [
                            list(q.Center().toTuple()) for q in tool.Solids()
                        ],
                        "tool_overlap_mm3": overlap,
                    }
                )
            for k in ("mesh_url", "edges_url", "tool_url"):
                if k not in s:
                    continue
                file = work / s[k]
                if k == "mesh_url" and file.stat().st_size >= 350000:
                    # Retessellate only the expensive fillets. Check bounds after export.
                    shape, _ = geo.original(s)
                    vertices, faces = shape.copy().tessellate(0.12, 0.24)
                    mesh = trimesh.Trimesh(
                        [v.toTuple() for v in vertices], faces, process=False
                    )
                    file = work / "inspection" / s[k]
                    atomic(
                        file,
                        trimesh.exchange.gltf.export_glb(mesh, include_normals=True),
                    )
                s[k] = geo.publish(file)
    validate(t, public)
    url = f"traces/v21_{case.id}.json"
    write_json(public / url, t)
    entry = registration(t, public, url, "v21", sections)
    selected = t["summary"]["selected_round"]
    first, last = t["rounds"][0], t["rounds"][selected]
    card = {
        "id": case.id,
        "title": case.title,
        "category": case.category,
        "trace_url": url,
        "poster_url": entry["stills"][0]["image_url"],
        "after_url": entry["stills"][selected]["image_url"],
        "finding": case.finding,
        "source": SOURCE,
        "verdict": last["verdict"],
        "selected_round": selected,
        "before": first["coverage"],
        "after": last["coverage"],
    }
    stats = read(work / "qualified.json") | {
        "asset_links": geo.links,
        "trace_url": url,
        "public_sha256": entry["trace_sha256"],
        "extra_checks": evidence,
        "sections": sections,
    }
    return card, entry, stats
