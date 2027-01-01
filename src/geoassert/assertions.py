"""Parse the public DSL and evaluate checks without executing assertion text."""

from __future__ import annotations

import ast
import math
import operator
import re
from dataclasses import replace

import cadquery as cq

from .geometry import check_symmetry, SYMMETRY_SAMPLE_SEED
from .types import Assertion, CheckResult, GeoProps, Snapshot

VECTORS = {"bbox", "bbox_sorted", "center", "bbox_min", "bbox_max"}
COUNTS = {
    "face_count",
    "edge_count",
    "vertex_count",
    "solid_count",
    "through_holes",
    "connected_components",
    "cylindrical_faces",
    "planar_faces",
    "delta_faces",
}
BOOLS = {"is_valid", "is_watertight"}
SCALARS = {"volume", "area", "delta_volume", "aspect_ratio"}
PROBES = {"clear", "material", "pitch_x"}
KEYS = VECTORS | COUNTS | BOOLS | SCALARS | PROBES | {"symmetry"}
FUNCTIONS = {"abs": abs, "min": min, "max": max, "sqrt": math.sqrt}
NAMES = (COUNTS - {"delta_faces"}) | {
    "volume",
    "area",
    "bbox",
    "bbox_vol",
    "aspect_ratio",
    "genus",
}
OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Lt: operator.lt,
    ast.Gt: operator.gt,
    ast.LtE: operator.le,
    ast.GtE: operator.ge,
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
}
UNITS = {
    **{k: "mm" for k in VECTORS},
    "area": "mm²",
    "volume": "mm³",
    "delta_volume": "mm³",
    "clear": "mm³",
    "material": "mm³",
    "pitch_x": "mm",
    "symmetry": "relative deviation",
}


def finite(n):
    n = float(n)
    if not math.isfinite(n):
        raise ValueError("finite number required")
    return n


def _expr(body):
    tree = ast.parse(body, mode="eval")
    nodes = list(ast.walk(tree))
    if len(nodes) > 96 or not isinstance(tree.body, (ast.Compare, ast.BoolOp)):
        raise ValueError("expected a bounded comparison")
    if not any(isinstance(n, ast.Name) and n.id in NAMES for n in nodes):
        raise ValueError("comparison needs a measurement")
    for n in nodes:
        if isinstance(n, ast.Name) and n.id not in NAMES | FUNCTIONS.keys():
            raise ValueError("unknown name")
        if isinstance(n, ast.Attribute) and not (
            isinstance(n.value, ast.Name)
            and n.value.id == "bbox"
            and n.attr in {"x", "y", "z", "diagonal", "volume"}
        ):
            raise ValueError("unknown attribute")
        if isinstance(n, ast.Call) and not (
            isinstance(n.func, ast.Name) and n.func.id in FUNCTIONS and not n.keywords
        ):
            raise ValueError("unsupported call")
        if isinstance(n, ast.Constant) and type(n.value) not in {float, int}:
            raise ValueError("only numeric literals are allowed")
        if not isinstance(
            n,
            (
                ast.Expression,
                ast.Compare,
                ast.BoolOp,
                ast.And,
                ast.Or,
                ast.BinOp,
                ast.UnaryOp,
                ast.USub,
                ast.UAdd,
                ast.Name,
                ast.Attribute,
                ast.Load,
                ast.Constant,
                ast.Call,
                *OPS,
            ),
        ):
            raise ValueError("unsupported operator")
    return tree


def _relation(expr, props: GeoProps):
    ns = props.namespace()
    seen = {}

    def read(n):
        if isinstance(n, ast.Constant):
            return finite(n.value)
        if isinstance(n, (ast.Name, ast.Attribute)):
            value = ns[n.id] if isinstance(n, ast.Name) else getattr(props.bbox, n.attr)
            seen[ast.unparse(n)] = finite(value)
            return finite(value)
        if isinstance(n, ast.UnaryOp):
            return (-1 if isinstance(n.op, ast.USub) else 1) * read(n.operand)
        if isinstance(n, ast.BinOp):
            return finite(OPS[type(n.op)](read(n.left), read(n.right)))
        if isinstance(n, ast.Call):
            return finite(FUNCTIONS[n.func.id](*(read(x) for x in n.args)))
        if isinstance(n, ast.BoolOp):
            vals = [read(x) for x in n.values]
            if not all(isinstance(x, bool) for x in vals):
                raise ValueError("use comparisons on both sides")
            return (all if isinstance(n.op, ast.And) else any)(vals)
        if isinstance(n, ast.Compare):
            vals = [read(x) for x in [n.left, *n.comparators]]
            return all(
                OPS[type(op)](vals[i], vals[i + 1]) for i, op in enumerate(n.ops)
            )
        raise ValueError("invalid expression")

    ok = read(expr.body)
    return ok, ", ".join(f"{name}={value:.6g}" for name, value in seen.items())


def parse_assertions(text: str) -> list[Assertion]:
    out = []
    for match in re.finditer(r"@assert\b([^\n]*)", text):
        full = body = match[1].strip()
        scope = None
        try:
            head = re.match(r"^(final|step=([0-9]+))(?:\s+|$)", body)
            if head:
                scope = int(head[2]) if head[2] else None
                body = body[head.end() :].strip()
            raw = body
            tol = None
            rel = False
            tm = re.search(r"\s+tol\s*=\s*([0-9.eE+-]+)\s*(%?)\s*$", body)
            if tm:
                rel = bool(tm[2])
                tol = finite(tm[1]) / (100 if rel else 1)
                if tol < 0:
                    raise ValueError("negative tolerance")
                body = body[: tm.start()].strip()
            kv = re.fullmatch(r"(\w+)\s*=(?!=)\s*(.+)", body)
            if kv and kv[1] in KEYS:
                k = kv[1]
                if tol is None:
                    if k in SCALARS | {"bbox", "bbox_sorted"}:
                        tol, rel = (0.10 if k == "delta_volume" else 0.05), True
                    elif k in VECTORS | PROBES:
                        tol = 0.0001
                    elif k == "symmetry":
                        tol, rel = 0.01, True
                    elif k in COUNTS:
                        tol = 0.0
                a = Assertion(raw, scope, "kv", k, kv[2], tol, rel)
            else:
                if tm:
                    raise ValueError("put the tolerance inside the comparison")
                a = Assertion(raw, scope, "rel", expr=_expr(body))
        except Exception as exc:
            a = Assertion(full, scope, "unparseable", error=str(exc))
        out.append(
            replace(
                a,
                id=f"C{len(out) + 1:02}",
                requirement=raw if a.kind != "unparseable" else full,
            )
        )
    return out


def numbers(value, length):
    parts = re.split(r"[,\s]+", value.strip().strip("()[]").strip())
    if len(parts) != length:
        raise ValueError(f"expected {length} numbers")
    return [finite(x) for x in parts]


def expected(a: Assertion):
    k, v = a.key, a.value
    if k in VECTORS:
        vals = numbers(v, 3)
        return sorted(vals) if k == "bbox_sorted" else vals
    if k in BOOLS:
        if v.lower() not in {"true", "false"}:
            raise ValueError("expected true or false")
        return v.lower() == "true"
    if k in {"delta_faces", "delta_volume"} and v in {"increase", "decrease", "zero"}:
        return v
    if k in COUNTS:
        return int(v)
    if k in SCALARS | {"pitch_x"}:
        return finite(v)
    if k in {"clear", "material"}:
        return 0.0
    if k == "symmetry":
        return v
    return a.raw


def _probe(shape, a):
    # Sweep a specified clearance or stock cylinder. Residual is the volume
    # inside a clear region, or missing from a required region.
    x, y, z, dx, dy, dz, r = numbers(a.value, 7)
    length = math.hypot(dx, dy, dz)
    if length <= 0 or r <= 0:
        raise ValueError("nonpositive cylinder length or radius")
    tool = cq.Solid.makeCylinder(r, length, (x, y, z), (dx, dy, dz))
    overlap = shape.intersect(tool).Volume()
    value = overlap if a.key == "clear" else tool.Volume() - overlap
    return max(0.0, value), (x + dx / 2, y + dy / 2, z + dz / 2)


def _measure(result, snap, prev):
    a, p = result.assertion, snap.props
    k, v = a.key, a.value
    exp = result.expected = expected(a)
    if a.kind == "unparseable":
        raise ValueError(f"unparseable assertion ({a.error})")
    if a.kind == "rel":
        ok, detail = _relation(a.expr, p)
        result.passed, result.detail, result.measured = ok, detail, ok
        return
    if k == "symmetry":
        planes = [plane.strip().upper() for plane in v.split(",")]
        dev = [check_symmetry(snap.shape, plane)[1] for plane in planes]
        result.measured = dev
        result.passed = max(dev) <= a.tol
        result.normalized_error = max(dev) / max(a.tol, 1e-9)
        result.detail = (
            f"{v} · p98 {max(dev):.5f} · 1500 samples · seed {SYMMETRY_SAMPLE_SEED}"
        )
        return
    if k in {"clear", "material"}:
        got, result.focus = _probe(snap.shape, a)
    elif k == "pitch_x":
        top = p.bbox_max[2]
        xs = sorted(
            f.Center().x
            for f in snap.shape.Faces()
            if f.geomType() == "PLANE"
            and abs(f.Center().z - top) < 1e-6
            and f.normalAt().z > 0.999
        )
        if len(xs) < 2:
            raise ValueError("need at least two coplanar fin tops")
        got = max(
            (y - x for x, y in zip(xs, xs[1:])), key=lambda pitch: abs(pitch - exp)
        )
    elif k in {"delta_volume", "delta_faces"}:
        if not prev or not prev.props:
            raise ValueError("no previous step to diff against")
        got = (
            p.volume - prev.props.volume
            if k == "delta_volume"
            else p.face_count - prev.props.face_count
        )
        if isinstance(exp, str):
            eps = max(prev.props.volume * 1e-6, 1e-12) if k == "delta_volume" else 0
            result.passed = {
                "increase": got > eps,
                "decrease": got < -eps,
                "zero": abs(got) <= eps,
            }[exp]
            result.measured, result.detail = got, f"{k}={got:+.6g}"
            return
    elif k == "bbox":
        got = [p.bbox.x, p.bbox.y, p.bbox.z]
    elif k == "bbox_sorted":
        got = list(p.bbox.sorted())
    elif k in VECTORS:
        got = list(getattr(p, k))
    else:
        got = getattr(p, k)
    if got is None:
        raise ValueError("measurement unavailable for this geometry")
    result.measured, result.detail = got, f"{k}={got}"
    if k in BOOLS:
        result.passed = got == exp
        return
    errors = []
    ok = True
    for x, y in zip(
        got if isinstance(got, list) else [got],
        exp if isinstance(exp, list) else [exp],
        strict=True,
    ):
        tolerance = a.tol * abs(y) if a.tol_rel else a.tol
        if a.tol_rel and y == 0 and a.tol > 0:
            tolerance = 1e-7
        err = abs(x - y)
        ok &= err <= tolerance
        errors.append(finite(err / (tolerance or max(abs(y), 1))))
    result.normalized_error = max(errors)
    result.passed = bool(ok)


def evaluate(
    a: Assertion, snap: Snapshot | None, prev: Snapshot | None = None, mapping=""
) -> CheckResult:
    r = CheckResult(
        a, None, "no solid at this scope", unit=UNITS.get(a.key), mapping=mapping
    )
    try:
        r.expected = expected(a)
        if a.kind == "unparseable":
            r.detail = f"unparseable assertion ({a.error})"
        elif snap is None or not snap.ok or not snap.props:
            r.detail = mapping or r.detail
        else:
            r.step = snap.step if a.scope is not None else None
            _measure(r, snap, prev)
    except Exception as exc:
        r.passed = None
        r.detail = f"measurement unavailable ({exc})"
    return r
