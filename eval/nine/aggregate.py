"""Public aggregation using planned denominators and integer native-currency totals."""

from collections import Counter
from .plan import ARMS, REPEATS, TASKS, ensure
from .meter import currency

GROUPS = dict(
    standard="T",
    complex="MGR",
    pressure="P",
    dependencies="M",
    topology="G",
    multiple="R",
    all="TMGRP",
)
OUTCOMES = ("correct", "incorrect", "unresolved", "missing")


def bills(calls):
    # Each item comes from a single native ledger. Failed exchanges count too.
    return dict(
        calls=len(calls),
        known_nano=sum(c["estimate"] or 0 for c in calls),
        charge_nano=sum(c["charge"] or 0 for c in calls),
        held_nano=sum(c["hold"] for c in calls if c["status"] != "settled"),
        unknown=sum(c["status"] != "settled" for c in calls),
        failures=sum(c["outcome"] != "ok" for c in calls),
        milliseconds=sum(c["latency"] or 0 for c in calls),
    )


def cost(rows):
    return bills([c for row in rows for c in row["calls"]])


def metric(rows):
    planned = len(rows)
    counts = Counter(r["outcome"] for r in rows)
    good = [r for r in rows if r["initial"] == "correct"]
    bad = [r for r in rows if r["initial"] == "incorrect"]

    def count(key):
        return sum(1 for r in rows if r[key])

    fee = cost(rows)
    known = not counts["missing"] and not fee["unknown"]
    return dict(
        planned=planned,
        **{k: counts[k] for k in OUTCOMES},
        initial_good=len(good),
        initial_bad=len(bad),
        repaired=sum(r["outcome"] == "correct" for r in bad),
        regressed=sum(r["outcome"] == "incorrect" for r in good),
        false_alarms=sum(r["signal"] for r in good),
        detected=sum(r["signal"] for r in bad),
        triggered=count("calls"),
        rewritten=count("rewritten"),
        modified=count("modified"),
        revised=count("revised"),
        weakened=count("weakened"),
        retargeted=count("retargeted"),
        skipped=sum(r["skipped"] for r in rows),
        skipped_tasks=count("skipped"),
        failed=count("failure"),
        no_call=planned - counts["missing"] - count("calls"),
        unresolved_good=sum(r["outcome"] in ("unresolved", "missing") for r in good),
        unresolved_bad=sum(r["outcome"] in ("unresolved", "missing") for r in bad),
        cost_nano=fee["known_nano"] if known else None,
        bill=fee,
    )


def compare(table, tids, k):
    values = Counter()
    for tid in tids:
        a, b = (table[tid, arm, 0]["outcome"] for arm in ("C", k))
        if a not in OUTCOMES[:2] or b not in OUTCOMES[:2]:
            values["unresolved"] += 1
        elif a == b:
            values["ties"] += 1
        elif a == "correct":
            values["wins"] += 1
        else:
            values["losses"] += 1
    return {x: values[x] for x in ("wins", "losses", "ties", "unresolved")}


def variability(table):
    detail = []
    for tid in REPEATS:
        runs = [table[tid, "C", n] for n in range(3)]
        outcomes = [r["outcome"] for r in runs]
        complete = all(s in OUTCOMES[:2] for s in outcomes)
        fee = [cost([r]) for r in runs]
        detail.append(
            dict(
                task=tid,
                outcomes=outcomes,
                consistent=(len(set(outcomes)) == 1) if complete else None,
                elapsed_ms=[r["elapsed_ms"] for r in runs],
                latency_ms=[
                    f["milliseconds"] if r["outcome"] != "missing" else None
                    for r, f in zip(runs, fee)
                ],
                cost_nano=[
                    f["known_nano"]
                    if not f["unknown"] and r["outcome"] != "missing"
                    else None
                    for r, f in zip(runs, fee)
                ],
            )
        )
    return dict(
        consistent=sum(d["consistent"] is True for d in detail),
        complete=sum(d["consistent"] is not None for d in detail),
        always_correct=sum(all(x == "correct" for x in d["outcomes"]) for d in detail),
        always_wrong=sum(all(x == "incorrect" for x in d["outcomes"]) for d in detail),
        details=detail,
    )


def summarize(model, rows, pilots):
    table = {(r["task"], r["arm"], r["repeat"]): r for r in rows}
    ensure(len(rows) == len(table) == 384, "wrong sample count")
    groups = {}
    for name, letters in GROUPS.items():
        tids = [tid for tid in TASKS if tid[0] in letters]
        groups[name] = dict(
            arms={k: metric([table[tid, k, 0] for tid in tids]) for k in ARMS},
            pairs={k: compare(table, tids, k) for k in "ABDE"},
        )
    main = [r for r in rows if not r["repeat"]]
    extra = [r for r in rows if r["repeat"]]
    calls = [c for r in rows for c in r["calls"]]
    versions = sorted({c["actual"] for c in calls if c["actual"]})
    return dict(
        id=model,
        currency=currency(model),
        versions=versions,
        unconfirmed=sum(not c["actual"] for c in calls),
        groups=groups,
        stability=variability(table),
        main=cost(main),
        extra=cost(extra),
        pilot=bills(pilots),
        missing=sum(r["outcome"] == "missing" for r in rows),
        unresolved=sum(r["outcome"] == "unresolved" for r in rows),
    )
