"""Source locations are UTF-8 byte offsets, just like Python's AST."""

import ast

from .types import Step

#: CadQuery methods that *change observable 3D geometry* and therefore
#: terminate a step.  Selector / sketch-setup calls (faces, workplane,
#: circle, ...) are glued to the following terminal op.
TERMINAL_OPS: frozenset[str] = frozenset(
    {
        # primitives
        "box",
        "sphere",
        "cylinder",
        "wedge",
        "text",
        # 2D -> 3D
        "extrude",
        "twistExtrude",
        "revolve",
        "loft",
        "sweep",
        # boolean / removal
        "cut",
        "cutBlind",
        "cutThruAll",
        "cutEach",
        "hole",
        "cboreHole",
        "cskHole",
        "union",
        "intersect",
        "combine",
        "split",
        # local features
        "fillet",
        "chamfer",
        "shell",
        # rigid transforms (move the bbox)
        "translate",
        "rotate",
        "rotateAboutCenter",
        "mirror",
    }
)

_CONTROL_FLOW = (
    ast.For,
    ast.While,
    ast.If,
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.With,
    ast.Try,
    ast.ClassDef,
)


def _chain_calls(node: ast.expr) -> list[tuple[str, ast.Call]] | None:
    """Decompose ``a.b(..).c(..)`` into [(name, call_node)] innermost→outermost.

    Returns None if the expression is not a pure attribute-call chain.
    """
    calls: list[tuple[str, ast.Call]] = []
    cur = node
    while isinstance(cur, ast.Call):
        fn = cur.func
        if isinstance(fn, ast.Attribute):
            calls.append((fn.attr, cur))
            cur = fn.value
        elif isinstance(fn, ast.Name):
            calls.append((fn.id, cur))
            cur = None  # type: ignore[assignment]
            break
        else:
            return None
    if cur is not None and not isinstance(cur, ast.Name):
        return None
    calls.reverse()
    return calls


def _chain_root_ok(value: ast.expr, known_vars: set[str]) -> bool:
    """Is this expression a call-chain rooted in cadquery or a known var?"""
    cur = value
    while isinstance(cur, ast.Call):
        cur = cur.func.value if isinstance(cur.func, ast.Attribute) else None
        if cur is None:
            return True  # rooted in a bare Name(...) constructor call
    if isinstance(cur, ast.Name):
        return cur.id in known_vars | {"cq", "cadquery"}
    if isinstance(cur, ast.Attribute):  # e.g. cq.Solid.makeTorus
        base = cur
        while isinstance(base, ast.Attribute):
            base = base.value
        return isinstance(base, ast.Name) and base.id in {"cq", "cadquery"}
    return False


def _intent(name):
    if name in {"cutBlind", "cutThruAll", "hole", "cboreHole", "cskHole"}:
        return "bore"
    return name


def split_steps(code: str) -> list[Step]:
    """Keep helper code in the prefix. Never splice text into unmatched parentheses."""
    tree = ast.parse(code)
    lines = code.encode().splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    source = code.encode()
    emitted, steps = [], []
    # Preserve the 0.1 statement numbering for the terminal-loop form.
    legacy = bool(
        tree.body
        and isinstance(tree.body[-1], (ast.For, ast.While))
        and not any(isinstance(s, _CONTROL_FLOW) for s in tree.body[:-1])
    )
    previous = {}
    last_target = "result"

    def add(node, label, target, snippet, anchor, start=None, setup=False):
        line, col = start or (node.lineno, node.col_offset)
        end = offsets[node.end_lineno - 1] + node.end_col_offset
        original = source[offsets[line - 1] + col : end].decode()
        steps.append(
            Step(
                len(steps) + 1,
                label,
                target,
                snippet,
                "\n".join([*emitted, snippet]),
                line,
                node.end_lineno,
                col,
                node.end_col_offset,
                anchor,
                original,
                setup,
            )
        )

    for stmt in tree.body:
        statement = ast.unparse(stmt)
        lhs = (
            stmt.targets[0]
            if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1
            else (stmt.target if isinstance(stmt, ast.AnnAssign) else None)
        )
        if isinstance(lhs, ast.Name):
            calls = _chain_calls(stmt.value) or []
            if calls:
                last_target = lhs.id
            chain_start = 0
            for i, (label, call) in enumerate(calls):
                if label not in TERMINAL_OPS:
                    continue
                fn = call.func
                start = (fn.end_lineno, fn.end_col_offset - len(label.encode()))
                intent = _intent(label)
                # Location-bearing selectors differentiate otherwise similar ports.
                selectors = [
                    ast.unparse(c).rsplit("." + n + "(", 1)[-1]
                    for n, c in calls[chain_start:i]
                    if n
                    in {
                        "center",
                        "pushPoints",
                        "faces",
                        "workplane",
                        "rarray",
                        "polarArray",
                    }
                ]
                root = calls[0][1].func
                entity = (
                    ast.unparse(root.value)
                    if isinstance(root, ast.Attribute)
                    else lhs.id
                )
                pred = previous.get(entity if not chain_start else lhs.id, "start")
                anchor = f"{lhs.id}:{intent}@{entity}/{pred}:" + "|".join(selectors)
                add(
                    call,
                    "stmt" if legacy else label,
                    lhs.id,
                    f"{lhs.id} = {ast.unparse(call)}",
                    anchor,
                    start,
                )
                previous[lhs.id] = intent
                chain_start = i + 1
        elif isinstance(
            stmt, (ast.For, ast.While, ast.Try, ast.With, ast.If, ast.Match)
        ):
            writes = {
                n.id
                for n in ast.walk(stmt)
                if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
            }
            target = "result" if "result" in writes else last_target
            if target in writes:
                add(
                    stmt,
                    "stmt",
                    target,
                    statement,
                    f"{target}:block:{type(stmt).__name__}",
                )
                previous[target] = "block"
        elif legacy and isinstance(stmt, (ast.Import, ast.ImportFrom)):
            add(stmt, "stmt", last_target, statement, "setup", setup=True)
        emitted.append(statement)
    return steps
