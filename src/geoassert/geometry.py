"""Measurements on the current B-Rep, without walking Workplane parents."""

from __future__ import annotations

import math
import sys
from typing import Any

import cadquery as cq
import numpy as np
from OCP.BRep import BRep_Tool
from OCP.TopAbs import (
    TopAbs_EDGE,
    TopAbs_FACE,
    TopAbs_SHELL,
    TopAbs_SOLID,
    TopAbs_VERTEX,
    TopAbs_WIRE,
)
from OCP.TopExp import TopExp, TopExp_Explorer
from OCP.TopoDS import TopoDS
from OCP.TopTools import TopTools_IndexedMapOfShape

from .types import BBox, GeoProps


def current_shape(obj: Any) -> cq.Shape | None:
    items = obj.vals() if isinstance(obj, cq.Workplane) else [obj]

    def solid_tree(item):
        if isinstance(item, cq.Compound):
            return bool(item.Solids()) and all(solid_tree(child) for child in item)
        return isinstance(item, cq.Solid)

    if not items or not all(solid_tree(item) for item in items):
        return None
    return items[0] if len(items) == 1 else cq.Compound.makeCompound(items)


def components(solids, tolerance=1e-7):
    """Connected if OCCT distance <= tolerance, including face/edge/point contact."""
    groups = list(range(len(solids)))
    for i, solid in enumerate(solids):
        for j in range(i):
            if groups[i] != groups[j] and solid.distance(solids[j]) <= tolerance:
                old = groups[j]
                groups = [groups[i] if g == old else g for g in groups]
    return len(set(groups))


def watertight(shape, diagonal):
    import trimesh

    try:
        vertices, faces = shape.copy().tessellate(max(diagonal / 800, 0.05), 0.15)
        mesh = trimesh.Trimesh([p.toTuple() for p in vertices], faces, process=True)
        return bool(mesh.is_watertight) if len(faces) else None
    except Exception:
        return None


def measure(shape: cq.Shape) -> GeoProps:
    def umap(kind) -> TopTools_IndexedMapOfShape:
        m = TopTools_IndexedMapOfShape()
        TopExp.MapShapes_s(shape.wrapped, kind, m)
        return m

    v = umap(TopAbs_VERTEX).Extent()
    f = umap(TopAbs_FACE).Extent()
    s = umap(TopAbs_SHELL).Extent()
    n_solids = umap(TopAbs_SOLID).Extent()

    edge_map = umap(TopAbs_EDGE)
    e = sum(
        1
        for i in range(1, edge_map.Extent() + 1)
        if not BRep_Tool.Degenerated_s(TopoDS.Edge_s(edge_map.FindKey(i)))
    )

    loops = 0
    for face in shape.Faces():
        exp = TopExp_Explorer(face.wrapped, TopAbs_WIRE)
        while exp.More():
            loops += 1
            exp.Next()

    # Euler–Poincaré for B-rep:  V − E + F − (L − F) = 2(S − G)
    g_float = s - (v - e + f - (loops - f)) / 2
    genus = int(round(g_float)) if abs(g_float - round(g_float)) < 1e-9 else None

    if genus is not None and (genus < 0 or not shape.isValid()):
        genus = None
    bb = shape.BoundingBox()
    dims = (bb.xlen, bb.ylen, bb.zlen)
    surfaces = [face.geomType() for face in shape.Faces()]
    c = shape.Center()
    return GeoProps(
        volume=shape.Volume(),
        area=shape.Area(),
        bbox=BBox(bb.xlen, bb.ylen, bb.zlen),
        center=(c.x, c.y, c.z),
        vertex_count=v,
        edge_count=e,
        face_count=f,
        shell_count=s,
        solid_count=n_solids,
        loop_count=loops,
        genus=genus,
        is_valid=shape.isValid(),
        bbox_min=(bb.xmin, bb.ymin, bb.zmin),
        bbox_max=(bb.xmax, bb.ymax, bb.zmax),
        cylindrical_faces=surfaces.count("CYLINDER"),
        planar_faces=surfaces.count("PLANE"),
        connected_components=components(shape.Solids()),
        aspect_ratio=max(dims) / min(dims) if min(dims) > 1e-10 else None,
        is_watertight=watertight(shape, math.hypot(*dims)),
    )


_PLANE_NORMAL_AXIS = {"XY": 2, "XZ": 1, "YZ": 0}  # axis flipped by reflection

# On Windows, trimesh proximity queries can crash for OCCT-derived meshes, so
# symmetry checking uses a sampled cKDTree approximation on that platform.
_TRIMESH_PROXIMITY_OK = sys.platform != "win32"

# A fixed seed makes the symmetry measurement deterministic.
SYMMETRY_SAMPLE_SEED = 20260708
# Relative threshold plus an absolute floor for floating-point noise.
DELTA_VOL_EPS_REL = 1e-6
DELTA_VOL_EPS_ABS = 1e-12


def _sample_surface_seeded(mesh, n: int, seed: int):
    """Sample a mesh surface deterministically across trimesh versions."""
    import trimesh

    try:
        return trimesh.sample.sample_surface(mesh, n, seed=seed)
    except TypeError:
        state = np.random.get_state()
        np.random.seed(seed % (2**32))
        try:
            return trimesh.sample.sample_surface(mesh, n)
        finally:
            np.random.set_state(state)


def check_symmetry(
    shape: cq.Shape, plane: str, n_samples: int = 1500, rel_tol: float = 0.01
) -> tuple[bool, float]:
    """Test mirror symmetry across a bbox-center plane ("XY" | "XZ" | "YZ").

    Samples surface points, reflects them across the plane, and measures
    the 98th-percentile distance relative to the diagonal. Windows uses a
    dense cloud approximation. Other platforms use closest triangles.

    Returns ``(symmetric, relative_deviation)``.
    """
    import trimesh

    axis = _PLANE_NORMAL_AXIS[plane.upper()]
    bb = shape.BoundingBox()
    diag = math.sqrt(bb.xlen**2 + bb.ylen**2 + bb.zlen**2)

    verts, tris = shape.tessellate(max(diag / 1000.0, 1e-3))
    mesh = trimesh.Trimesh(
        vertices=[(p.x, p.y, p.z) for p in verts], faces=tris, process=False
    )
    pts, _ = _sample_surface_seeded(mesh, n_samples, SYMMETRY_SAMPLE_SEED)
    center = mesh.bounds.mean(axis=0)

    reflected = pts.copy()
    reflected[:, axis] = 2 * center[axis] - reflected[:, axis]

    if _TRIMESH_PROXIMITY_OK:
        # Exact distance to the triangle mesh.
        _, dist, _ = trimesh.proximity.closest_point(mesh, reflected)
    else:
        # Approximate point-to-surface distance using a dense reference cloud.
        from scipy.spatial import cKDTree

        # The cloud is intentionally dense relative to the default tolerance.
        ref_cloud, _ = _sample_surface_seeded(
            mesh, max(n_samples * 60, 100000), SYMMETRY_SAMPLE_SEED + 1
        )
        dist, _ = cKDTree(ref_cloud).query(reflected)
    rel = float(np.percentile(dist, 98)) / max(diag, 1e-9)
    return rel < rel_tol, rel
