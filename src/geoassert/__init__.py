"""Public API for GeoAssert."""

__all__ = [
    "Verdict",
    "Assertion",
    "BBox",
    "CheckResult",
    "GeoProps",
    "Report",
    "Snapshot",
    "Step",
    "build_repair_prompt",
    "check",
    "check_symmetry",
    "execute_steps",
    "parse_assertions",
    "split_steps",
]

__version__ = "0.3.0"


def __getattr__(name):
    # Keep the worker entry point free of native imports until its limits
    # and diagnostic stream are installed.
    if name in __all__:
        from . import checker
        return getattr(checker, name)
    raise AttributeError(name)
