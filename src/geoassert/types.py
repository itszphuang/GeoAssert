"""Public evidence records. Coordinates are in the original Z-up frame."""

from __future__ import annotations

import ast
import math
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

import cadquery as cq


class Verdict(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    UNVERIFIED = "UNVERIFIED"
    EXEC_ERROR = "EXEC_ERROR"


@dataclass(frozen=True)
class BBox:
    x: float
    y: float
    z: float

    @property
    def volume(self) -> float:
        return self.x * self.y * self.z

    @property
    def diagonal(self) -> float:
        return math.sqrt(self.x**2 + self.y**2 + self.z**2)

    def sorted(self) -> tuple[float, float, float]:
        return tuple(sorted((self.x, self.y, self.z)))  # type: ignore[return-value]


@dataclass(frozen=True)
class GeoProps:
    """Snapshot of the measurable geometry of one execution prefix."""

    volume: float
    area: float
    bbox: BBox
    center: tuple[float, float, float]
    vertex_count: int
    edge_count: int  # non-degenerate edges
    face_count: int
    shell_count: int
    solid_count: int
    loop_count: int  # total per-face wire count
    genus: int | None  # None if Euler relation is non-integral
    is_valid: bool

    bbox_min: tuple[float, float, float] = (0, 0, 0)
    bbox_max: tuple[float, float, float] = (0, 0, 0)
    cylindrical_faces: int | None = None
    planar_faces: int | None = None
    connected_components: int | None = None
    aspect_ratio: float | None = None
    is_watertight: bool | None = None

    # -- derived ------------------------------------------------------
    @property
    def through_holes(self) -> int | None:
        """Euler genus proxy. Cannot identify a particular bore."""
        return self.genus

    def namespace(self) -> dict[str, Any]:
        """Names exposed to relational assertion expressions."""
        return {
            "volume": self.volume,
            "area": self.area,
            "bbox": self.bbox,
            "bbox_vol": self.bbox.volume,
            "vertex_count": self.vertex_count,
            "edge_count": self.edge_count,
            "face_count": self.face_count,
            "solid_count": self.solid_count,
            "through_holes": self.genus,
            "genus": self.genus,
            "planar_faces": self.planar_faces,
            "cylindrical_faces": self.cylindrical_faces,
            "aspect_ratio": self.aspect_ratio,
            "connected_components": self.connected_components,
        }

    # -- construction --------------------------------------------------
    @staticmethod
    def from_shape(shape: cq.Shape) -> GeoProps:
        from .geometry import measure

        return measure(shape)


@dataclass
class Step:
    """One verifiable unit of the generated program."""

    index: int  # 1-based global step index
    label: str  # terminal op name (or "stmt" in fallback mode)
    target: str  # variable holding the result after this step
    step_source: str  # the (possibly truncated) statement of this step
    prefix_source: str  # full cumulative program up to & incl. this step

    start_line: int = 1
    end_line: int = 1
    col_offset: int = 0
    end_col_offset: int = 0
    anchor: str = ""
    source_slice: str = ""
    setup: bool = False


@dataclass
class Snapshot:
    """Execution outcome of one cumulative prefix."""

    step: Step
    ok: bool
    props: GeoProps | None = None
    shape: cq.Shape | None = None
    error: str | None = None

    failure_kind: str | None = None
    exec_time_ms: float = 0
    artifacts: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Assertion:
    raw: str  # original text after "@assert"
    scope: int | None  # step index, or None for final
    kind: str  # "kv" | "rel" | "unparseable"
    key: str = ""  # for kv
    value: str = ""  # for kv (raw value string)
    tol: float | None = None  # for kv (absolute or fraction)
    tol_rel: bool = True  # tol given as percentage?
    expr: ast.Expression | None = None  # for rel (compiled, validated)
    error: str = ""  # for unparseable (why parsing failed)

    id: str = ""
    required: bool = True
    anchor: str = ""
    requirement: str = ""

    @property
    def scope_text(self) -> str:
        return "final" if self.scope is None else f"step={self.scope}"


@dataclass
class CheckResult:
    assertion: Assertion
    passed: bool | None  # None => skipped / indeterminate
    detail: str
    step: Step | None = None  # implicated step (for localization)

    expected: Any = None
    measured: Any = None
    normalized_error: float | None = None
    unit: str | None = None
    mapping: str = ""
    focus: tuple[float, float, float] | None = None

    @property
    def mark(self) -> str:
        return {True: "[PASS]", False: "[FAIL]", None: "[SKIP]"}[self.passed]


@dataclass
class Report:
    results: list[CheckResult]
    snapshots: list[Snapshot]
    execution_error: Snapshot | None = None

    terminal: Snapshot | None = None
    infrastructure_error: str | None = None

    @property
    def verdict(self) -> Verdict:
        if self.execution_error is not None:
            return Verdict.EXEC_ERROR
        if self.terminal and self.terminal.failure_kind == "invalid_output":
            return Verdict.FAIL
        required = [r.passed for r in self.results if r.assertion.required]
        if False in required:
            return Verdict.FAIL
        if (
            self.infrastructure_error
            or not self.terminal
            or not self.terminal.ok
            or not required
            or None in required
        ):
            return Verdict.UNVERIFIED
        return Verdict.PASS

    @property
    def ok(self) -> bool:
        return self.verdict == Verdict.PASS

    @property
    def failures(self) -> list[CheckResult]:
        return [r for r in self.results if r.passed is False]

    def counts(self) -> tuple[int, int, int]:
        p = sum(1 for r in self.results if r.passed is True)
        f = sum(1 for r in self.results if r.passed is False)
        s = sum(1 for r in self.results if r.passed is None)
        return p, f, s

    def render(self) -> str:
        lines: list[str] = []
        if self.execution_error is not None:
            st = self.execution_error.step
            lines.append(f"EXECUTION FAILED at step {st.index} [{st.label}]")
            lines.append(f"    -> step code: {st.step_source}")
            lines.append(
                "    -> " + self.execution_error.error.strip().splitlines()[-1]
            )
            lines.append("")
        p, f, s = self.counts()
        lines.append(f"ASSERTION REPORT - {p} passed, {f} failed, {s} skipped")
        for r in self.results:
            lines.append(
                f"{r.mark} {r.assertion.scope_text:8s} "
                f"{r.assertion.raw:42s} => {r.detail}"
            )
            if r.passed is False and r.step is not None:
                lines.append(
                    f"    -> step {r.step.index} [{r.step.label}] code: "
                    f"{r.step.step_source}"
                )
        lines.append(f"Verdict: {self.verdict}")
        if self.terminal and self.terminal.error:
            lines.append(self.terminal.error)
        if self.infrastructure_error:
            lines.append(self.infrastructure_error)
        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "verdict": self.verdict,
            "terminal_error": self.terminal.error if self.terminal else None,
            "infrastructure_error": self.infrastructure_error,
            "execution_error": (
                None
                if self.execution_error is None
                else {
                    "step": self.execution_error.step.index,
                    "error": self.execution_error.error,
                }
            ),
            "results": [
                {
                    "assertion": r.assertion.raw,
                    "scope": r.assertion.scope_text,
                    "passed": r.passed,
                    "detail": r.detail,
                    "step": r.step.index if r.step else None,
                }
                for r in self.results
            ],
        }
