"""Visible contract verification for explicitly trusted CAD programs."""

from .assertions import evaluate, parse_assertions
from .geometry import check_symmetry
from .splitter import (
    split_steps,
    TERMINAL_OPS,
    _CONTROL_FLOW,
    _chain_calls,
    _chain_root_ok,
)
from .types import (
    Assertion,
    BBox,
    CheckResult,
    GeoProps,
    Report,
    Snapshot,
    Step,
    Verdict,
)

_REPAIR_TEMPLATE = """\
The CadQuery code below violates {n} geometric assertion(s) made in its own \
design reasoning. Patch ONLY the implicated step(s); keep all verified steps \
unchanged.

## Current code
```python
{code}
```

## Violated assertions
{violations}

Return the corrected code for the implicated step(s) only.
"""


def build_repair_prompt(code: str, report: Report) -> str:
    """Turn a failing report into a targeted, step-localized repair prompt."""
    items: list[str] = []
    if report.execution_error is not None:
        st = report.execution_error.step
        err = report.execution_error.error.strip().splitlines()[-1]
        items.append(
            f"- EXECUTION ERROR at step {st.index} [{st.label}]\n"
            f"  step code: `{st.step_source}`\n  error: {err}"
        )
    for r in report.failures:
        loc = (
            (
                f" at step {r.step.index} [{r.step.label}]\n"
                f"  step code: `{r.step.step_source}`"
            )
            if r.step
            else ""
        )
        items.append(
            f"- ASSERTION `{r.assertion.scope_text} {r.assertion.raw}` "
            f"FAILED: measured {r.detail}{loc}"
        )
    return _REPAIR_TEMPLATE.format(
        n=len(items), code=code.strip(), violations="\n".join(items)
    )


def execute_steps(
    steps: list[Step],
    timeout: float = 30.0,
    *,
    in_process=False,
    cancel=None,
    on_step=None,
):
    from .sandbox import supervise

    return supervise(
        [s for s in steps if not s.setup],
        timeout,
        in_process=in_process,
        cancel=cancel,
        on_step=on_step,
    )


def check(
    code: str,
    cot: str | list[Assertion],
    timeout: float = 30.0,
    *,
    output="result",
    in_process=False,
    cancel=None,
    on_step=None,
    remap=False,
) -> Report:
    """Verify caller-trusted code. Never use a diagnostic prefix as final output."""
    from concurrent.futures import ThreadPoolExecutor
    from .sandbox import supervise

    if not output.isidentifier():
        raise ValueError("declare one output variable")
    try:
        steps = split_steps(code)
    except SyntaxError:
        steps = []
    final = Step(
        len(steps) + 1,
        "terminal",
        output,
        code,
        code,
        1,
        max(1, len(code.splitlines())),
        anchor="final",
    )
    assertions = parse_assertions(cot) if isinstance(cot, str) else cot
    options = dict(in_process=in_process, cancel=cancel)
    if in_process:
        snaps = execute_steps(steps, timeout, on_step=on_step, **options)
        terminal = supervise([final], timeout, terminal=True, **options)[0]
    else:
        with ThreadPoolExecutor(max_workers=1) as pool:
            full = pool.submit(supervise, [final], timeout, terminal=True, **options)
            snaps = execute_steps(steps, timeout, on_step=on_step, **options)
            terminal = full.result()[0]
    err = None
    infra = next(
        (s.error for s in [terminal, *snaps] if s.failure_kind == "infrastructure"),
        None,
    )
    if terminal.failure_kind in {"exception", "timeout", "native_crash", "cancelled"}:
        err = next(
            (s for s in snaps if s.failure_kind == terminal.failure_kind), terminal
        )
    index = {s.step.index: s for s in snaps if s.ok and s.props}
    results = []
    for a in assertions:
        if a.scope is None:
            snap = terminal
            mapping = "complete program" if snap.ok else "terminal output unavailable"
            prev = index.get(snaps[-1].step.index - 1) if snaps else None
        else:
            pos = a.scope
            if remap:
                hits = [s.index for s in steps if s.anchor == a.anchor and not s.setup]
                pos = hits[0] if len(hits) == 1 else 0
            snap = index.get(pos)
            prev = index.get(pos - 1)
            mapping = (
                (
                    f"mapped to step={pos} by operation anchor"
                    if remap
                    else f"step={pos}"
                )
                if snap
                else (
                    "missing or ambiguous operation anchor"
                    if not pos
                    else "no solid at this scope"
                )
            )
        results.append(evaluate(a, snap, prev, mapping))
    return Report(results, snaps, err, terminal, infra)
