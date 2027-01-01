"""Pre-freeze public fixture QA in the same immutable, isolated CAD environment."""

from concurrent.futures import ThreadPoolExecutor, as_completed
from .plan import IMAGE, HERE, WORK, digest, ensure, pin, read, tasks
from .designs import build
from geoassert.isolated import DockerRunner
from geoassert.repair import freeze, steps_of
from scoring.isolated_score import score


def validate_fixture(row, key, root):
    runner = DockerRunner(IMAGE)
    tid = row["task_id"]
    pressure = tid.startswith("P")
    path = root / (tid + "-" + digest([row, key, IMAGE]) + ".json")
    if path.exists():
        return read(path)
    initial = row["code"]
    original = freeze(initial, row["checks"])
    good = key["reference"]

    def inspect(code, remap):
        independent = score(runner, code, key)
        report = runner(code, original, timeout=45, remap=remap)
        return dict(
            independent=independent,
            visible=report.verdict.value,
            fail=[c.assertion.id for c in report.results if c.passed is False],
            skipped=[c.assertion.id for c in report.results if c.passed is None],
            issues=[c.detail for c in report.results if c.passed is not True],
            execution=report.terminal.failure_kind,
        )

    r0 = inspect(initial, False)
    ref = r0 if pressure else inspect(good, True)
    ok = ref["independent"]["outcome"] == "correct" and (
        (
            pressure
            and r0["visible"] == "FAIL"
            and len(r0["fail"]) == 1
            and not r0["skipped"]
        )
        or (
            not pressure
            and r0["independent"]["outcome"] == "incorrect"
            and r0["visible"] != "PASS"
            and ref["visible"] == "PASS"
            and not ref["skipped"]
        )
    )
    out = dict(
        task_id=tid,
        image=IMAGE,
        fixture=digest([row, key]),
        ok=ok,
        r0=r0,
        reference=ref,
    )
    if ok:
        pin(path, out)
    return out


def check():
    rows, keys = build()
    ensure(
        digest(keys) == digest(read(HERE / "rubrics.json")),
        "rubric generation mismatch",
    )
    data = tasks()
    ensure(rows == list(data.values())[24:], "public inputs differ")
    root = WORK / "fixture-checks"
    for r in rows:
        ensure(
            any(
                c.scope and not c.anchor.startswith("unresolved")
                for c in freeze(r["code"], r["checks"])
            ),
            "missing step check",
        )
        ensure(steps_of(r["code"]), "no operation")
    results = {}
    with ThreadPoolExecutor(max_workers=5) as pool:
        jobs = {
            pool.submit(validate_fixture, r, keys[r["task_id"]], root): r["task_id"]
            for r in rows
        }
        for job in as_completed(jobs):
            tid = jobs[job]
            try:
                item = job.result()
                results[tid] = item
                print(
                    tid,
                    "OK" if item["ok"] else "CHECK",
                    item["r0"]["visible"],
                    item["r0"]["independent"]["reason"],
                    item["reference"]["visible"],
                    item["reference"]["independent"]["reason"],
                    flush=True,
                )
                if not item["ok"]:
                    print(tid, item["reference"]["issues"], flush=True)
            except Exception as exc:
                print("QA FAILED", tid, type(exc).__name__, str(exc)[:150], flush=True)
    ensure(
        len(results) == 48 and all(r["ok"] for r in results.values()),
        "review mismatches",
    )
    pin(WORK / "fixture-acceptance.json", results)
    print(
        "36/36 incorrect R0 -> correct reference. 12/12 correct R0 with one real alarm."
    )


if __name__ == "__main__":
    check()
