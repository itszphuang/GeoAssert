"""Supplementary post-seal visible measurements for the two non-geometric arms.

These snapshots are for diagnostics only. The score and selection modules do
not import this tool. No baseline signal is introduced into A or B.
"""

from concurrent.futures import ThreadPoolExecutor, as_completed

from geoassert.isolated import DockerRunner
from geoassert.repair import freeze

from .plan import HERE, WORK, IMAGE, digest, ensure, read, pin, slots, tasks
from .policy import measure, sha
from .seal import selection_file


def audit():
    sealed = read(WORK / "seal.json")
    ensure(
        digest(read(HERE / "protocol.json")) == sealed["protocol"], "different protocol"
    )
    root = WORK / "postseal-visible"
    stamp = digest(sealed)
    data = tasks()
    queue = {}
    for s in slots():
        if s.arm not in "AB" or s.name in sealed["missing"]:
            continue
        choice = read(selection_file(s))
        ensure(
            digest(choice) == sealed["entries"][s.name], "different selected program"
        )
        for i, r in enumerate(choice["rounds"]):
            h = sha(r["code"])
            ensure(h == r["sha256"], "code mismatch")
            queue[s.task, h, bool(i)] = r["code"]
    runner = DockerRunner(IMAGE)

    def one(item):
        (tid, h, remap), code = item
        path = root / (tid + ("-repair-" if remap else "-initial-") + h + ".json")
        spec = data[tid]
        identity = dict(
            seal=stamp, task=tid, code_hash=h, remap=remap, source="postseal-visible"
        )
        if path.is_file():
            previous = read(path)
            ensure(
                all(previous[k] == v for k, v in identity.items()),
                "stale offline measurement",
            )
        else:
            snapshot = measure(
                runner, code, freeze(spec["code"], spec["checks"]), int(remap)
            )
            pin(path, dict(**identity, measurement=snapshot))
        return path

    results = {}
    with ThreadPoolExecutor(max_workers=1) as pool:
        jobs = [pool.submit(one, q) for q in queue.items()]
        for i, f in enumerate(as_completed(jobs), 1):
            path = f.result()
            results[path.name] = digest(read(path))
            if i % 10 == 0 or i == len(jobs):
                print("Post-seal A/B diagnostics", i, "/", len(jobs), flush=True)
    pin(WORK / "postseal-visible.json", results)


if __name__ == "__main__":
    audit()
