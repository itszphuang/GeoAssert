"""Post-seal scorer. Does not run the model's Python in this process.

A blank, disconnected container executes the complete designated program.
Only after its exit does a second blank container receive an opaque shape
and unlabeled probe coordinates. Neither container receives expected values.
"""

from pathlib import Path
import json
import sys

from geoassert.isolated import DockerRunner, IsolationError
from geoassert.exporter import write_json
from geoassert.contracts import require

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from paired import read_seal, protocol, MODELS
from run_mini_eval import sha
from concurrent.futures import ThreadPoolExecutor


def score(runner, code, spec):
    final = runner.terminal(code, capture=True, timeout=45)
    kind = final["kind"]
    if kind in {"infrastructure", "cancelled"}:
        return dict(outcome="unresolved", reason=kind, executable=False)
    if kind:
        return dict(
            outcome="incorrect", reason=kind, executable=kind == "invalid_output"
        )
    points = spec["inside"] + spec["outside"]
    p = runner.inspect(final["brep"], points)
    inside = [True] * len(spec["inside"]) + [False] * len(spec["outside"])
    tests = dict(
        body=p["solids"] == 1 and p["valid"],
        minima=all(
            abs(x - y) <= 0.01 for x, y in zip(p["low"], spec["low"], strict=True)
        ),
        dimensions=all(
            abs(x - y) <= 0.01 for x, y in zip(p["dims"], spec["dims"], strict=True)
        ),
        volume=abs(p["volume"] - spec["volume"]) <= 0.05,
        location=p["inside"] == inside,
    )
    return dict(
        outcome="correct" if all(tests.values()) else "incorrect",
        reason=",".join(k for k, v in tests.items() if not v) or "all tests",
        executable=True,
        measurements=p,
    )


def main(work, image):
    current = protocol(image)
    rows = []
    for phase, key in MODELS.values():
        require(
            json.loads((work / key / "protocol.json").read_text(encoding="utf8"))
            == current,
            "protocol mismatch",
        )
        rows.extend(read_seal(work / key))
    queue = {}
    for r in rows:
        for i, h in ((0, r["r0_sha256"]), (r["selected_round"], r["hash"])):
            code = r["rounds"][i]["code"]
            require(sha(code) == h, "hash mismatch")
            queue[r["task_id"], h] = code
    specs = json.loads((ROOT / "scoring/requirements.json").read_text())
    folder = work / "scores"
    folder.mkdir(exist_ok=True)
    runner = DockerRunner(image)

    def evaluate(job):
        (tid, h), code = job
        path = folder / (tid + "_" + h + ".json")
        if not path.exists():
            try:
                measured = score(runner, code, specs[tid])
            except (IsolationError, RuntimeError) as exc:
                measured = dict(
                    outcome="unresolved", executable=False, reason=type(exc).__name__
                )
            write_json(path, dict(task_id=tid, hash=h, **measured))

    with ThreadPoolExecutor(max_workers=3) as pool:
        for i, _ in enumerate(pool.map(evaluate, queue.items())):
            if (i + 1) % 10 == 0:
                print("independent scores", i + 1, "/", len(queue), flush=True)
    print("scored", len(queue))


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2])
