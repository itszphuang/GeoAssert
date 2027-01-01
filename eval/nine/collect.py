"""One locked dispatch process. Complete the first frame before resampling C."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from threading import Lock

from .dispatch import prepare, single
from .forecast import forecast
from .freeze import check_protocol
from .meter import Halt, currency
from .plan import WORK, MODELS, ensure, pin, read, slots, tasks, digest
from .policy import Isolated, choose
from .providers import Provider
from .seal import seal, selection_file, replay


def collect(resolve):
    with single():
        protocol = check_protocol()
        ensure(read(WORK / "protocol.json") == protocol, "host protocol differs")
        if (WORK / "seal.json").is_file():
            print("Complete selection seal already exists. No requests.")
            return
        book = prepare(resolve)
        journal = {r["uid"]: r for r in book.rows()}
        ensure(
            digest([r for r in journal.values() if r["phase"] == "pilot"])
            == protocol["reviewed"]["pilots"],
            "pilot drift",
        )
        dataset = tasks()
        frame = list(slots())
        completed = Counter({m: 0 for m in MODELS})
        gated = set()
        stopped = set()
        lock = Lock()
        for s in frame:
            path = selection_file(s)
            if path.exists():
                replay(read(path), s, dataset[s.task], journal)
                completed[s.model] += 1
        for row in journal.values():
            if row["status"] == "pending":
                stopped.add(row["model"])
                print("Pending without a confirmed reply", row["uid"], flush=True)

        def check_budget():
            projection = forecast(book, dict(completed))
            for cur, r in projection.items():
                if r["future"] > r["available"]:
                    book.pause(cur, "projected shortfall")
                    gated.add(cur)
                    print("BUDGET PAUSE", cur, r["future"], r["available"], flush=True)

        check_budget()

        def worker(model, repeat):
            cur = currency(model)
            for s in frame:
                if s.model != model or bool(s.repeat) != repeat:
                    continue
                path = selection_file(s)
                if cur in gated or model in stopped or (WORK / "pause").exists():
                    return
                if path.exists():
                    continue
                try:
                    provider = Provider(book, s, resolve)
                    row = choose(dataset[s.task], s, provider, Isolated(s))
                    receipts = {}
                    with book.transaction() as db:
                        for rec in db.execute(
                            """SELECT * FROM calls
                              WHERE model=? AND task=? AND arm=? AND rep=?""",
                            (s.model, s.task, s.arm, s.repeat),
                        ):
                            receipts[rec["uid"]] = dict(rec)
                    replay(row, s, dataset[s.task], receipts)
                    pin(path, row)
                    with lock:
                        completed[model] += 1
                        done = sum(completed.values())
                        if row["failure"]:
                            print("FAILURE", s.name, row["failure"], flush=True)
                            if row["failure"] in {
                                "tier_mismatch",
                                "version_mismatch",
                                "transport_error",
                                "invalid_usage",
                                "missing_usage",
                                "timeout",
                            } or row["failure"].startswith("http_"):
                                stopped.add(model)
                                print("MODEL PAUSED", model, flush=True)
                        if done % 50 == 0 or done in (1, 3240, 3456):
                            check_budget()
                            print(
                                "Progress",
                                done,
                                json.dumps(book.balances()),
                                flush=True,
                            )
                except Halt as exc:
                    with lock:
                        print("PAUSED", s.name, str(exc), flush=True)
                        if str(exc) in {
                            "channel paused",
                            "budget envelope",
                            "changed request digest",
                        }:
                            gated.add(cur)
                        else:
                            stopped.add(model)
                    return
                except Exception as exc:
                    # Only stable exception names are logged. No model material or paths.
                    with lock:
                        print("CHECK", s.name, type(exc).__name__, flush=True)
                        stopped.add(model)
                    return

        for repeat in (False, True):
            if not repeat and (WORK / "first-seal.json").exists():
                seal(book, first=True)
                continue
            with ThreadPoolExecutor(max_workers=len(MODELS)) as pool:
                jobs = [pool.submit(worker, m, repeat) for m in MODELS]
                for f in as_completed(jobs):
                    f.result()
            missing = [
                s.name
                for s in frame
                if bool(s.repeat) == repeat and not selection_file(s).exists()
            ]
            if missing:
                print(
                    "Phase incomplete",
                    len(missing),
                    "unsatisfied",
                    sorted(stopped),
                    sorted(gated),
                    flush=True,
                )
                break
            index = seal(book, first=not repeat)
            print("Sealed", len(index["entries"]), digest(index), flush=True)
        print("Balance", json.dumps(book.balances()), flush=True)
