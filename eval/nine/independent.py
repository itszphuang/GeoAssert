"""Sealed-only scoring. No credential resolver, network requests or policy feedback.

Only a complete terminal program enters the first container. A fresh container
reads its opaque B-Rep and unlabeled probes. The comparison is host-side.
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
from .plan import (
    WORK,
    HERE,
    IMAGE,
    ROOT,
    TASKS,
    ensure,
    digest,
    pin,
    read,
    slots,
    tasks,
)
from .meter import Ledger
from .seal import verify_seal, selection_file
from .policy import sha
from geoassert.isolated import DockerRunner, IsolationError
from scoring.isolated_score import score


def score_file(slot, code_hash, original_hash):
    if code_hash == original_hash:
        return WORK / "independent" / "r0" / (slot.task + ".json")
    return WORK / "independent" / (slot.name + ".json")


def evaluate():
    from .freeze import check_protocol

    check_protocol()
    ensure(
        (WORK / "seal.json").is_file() and (WORK / "ledger.sqlite").is_file(),
        "delivery not sealed",
    )
    book = Ledger(WORK / "ledger.sqlite")
    sealed = verify_seal(book)
    fingerprint = digest(sealed)
    data = tasks()
    specifications = read(ROOT / "eval/scoring/requirements.json") | read(
        HERE / "rubrics.json"
    )
    ensure(set(specifications) == set(TASKS), "scoring coverage")
    queue = {}
    for s in slots():
        r0 = data[s.task]["r0_sha256"]
        queue[score_file(s, r0, r0)] = (s.task, r0, data[s.task]["code"])
        if s.name in sealed["missing"]:
            continue
        row = read(selection_file(s))
        if row["selected_round"] is None:
            continue
        code = row["rounds"][row["selected_round"]]["code"]
        h = row["selected_hash"]
        ensure(sha(code) == h, "incorrect delivery")
        path = score_file(s, h, r0)
        queue[path] = (s.task, h, code)
    runner = DockerRunner(IMAGE)

    def one(pair):
        path, (tid, h, code) = pair
        spec = specifications[tid]
        identity = dict(task=tid, code_hash=h, seal=fingerprint, spec=digest(spec))
        if path.is_file():
            prev = read(path)
            ensure(
                all(prev[k] == v for k, v in identity.items()), "wrong scoring receipt"
            )
            return
        try:
            result = score(runner, code, spec)
        except (IsolationError, RuntimeError, ValueError, KeyError, TypeError) as exc:
            result = dict(
                outcome="unresolved", executable=False, reason=type(exc).__name__
            )
        pin(path, dict(**identity, **result))

    print(
        "Deliveries sealed", fingerprint, "terminal executions", len(queue), flush=True
    )
    with ThreadPoolExecutor(max_workers=5) as pool:
        jobs = [pool.submit(one, pair) for pair in queue.items()]
        for i, job in enumerate(as_completed(jobs), 1):
            job.result()
            if i % 25 == 0 or i == len(queue):
                print("Independent results", i, "/", len(queue), flush=True)
    pin(
        WORK / "independent-seal.json",
        {p.relative_to(WORK).as_posix(): digest(read(p)) for p in queue},
    )


def rejudge(result, spec):
    """Recompute independent outcomes without running Python or querying a provider."""
    if "measurements" not in result:
        expect = (
            "unresolved"
            if result["reason"]
            in {
                "cancelled",
                "infrastructure",
                "IsolationError",
                "RuntimeError",
                "ValueError",
                "KeyError",
                "TypeError",
            }
            else "incorrect"
        )
        ensure(
            result["outcome"] == expect and result["reason"] != "all tests",
            "terminal failure mismatch",
        )
        return expect
    p = result["measurements"]
    near = lambda x, y: (
        len(x) == len(y) == 3 and all(abs(a - b) <= 0.01 for a, b in zip(x, y))
    )
    tests = dict(
        body=p["solids"] == 1 and p["valid"],
        minima=near(p["low"], spec["low"]),
        dimensions=near(p["dims"], spec["dims"]),
        volume=abs(p["volume"] - spec["volume"]) <= 0.05,
        location=p["inside"]
        == [True] * len(spec["inside"]) + [False] * len(spec["outside"]),
    )
    reason = ",".join(name for name, ok in tests.items() if not ok) or "all tests"
    label = "correct" if all(tests.values()) else "incorrect"
    ensure(
        label == result["outcome"] and reason == result["reason"],
        "independent result changed",
    )
    return label
