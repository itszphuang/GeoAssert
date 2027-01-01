"""Planning estimate, separate from the per-exchange worst-case reservation."""

import json
from math import ceil
from .meter import LIMIT, RATES, currency
from .plan import MODELS, ensure, wire, tasks, Slot
from .providers import payload

PLANNED = 384
BASE_CALLS = 420


def forecast(book, completed=None):
    from geoassert.repair import contract_record, freeze

    balances = book.balances()
    rows = book.rows()
    completed = completed or {}
    report = {
        cur: dict(future=0, available=balances[cur]["available"], models={})
        for cur in LIMIT
    }
    dataset = tasks() if not completed else None
    for m in MODELS:
        r = RATES[m]
        history = [x for x in rows if x["model"] == m]
        pilots = [
            x
            for x in history
            if x["phase"] == "pilot"
            and x["outcome"] == "ok"
            and x["status"] == "settled"
        ]
        ensure(len(pilots) == 1, "pilot not cleared")
        base = json.loads(pilots[0]["usage"])
        actual = [x for x in history if x["phase"] != "pilot"]
        remaining = PLANNED - completed.get(m, 0)
        cost_per_call = (
            max(2100, base["input"] * 4) * max(r["input"], r["write"])
            + max(640, base["output"] * 6) * r["output"]
        )
        calls = ceil(BASE_CALLS * remaining / PLANNED)
        amount = calls * cost_per_call
        if len(actual) >= 16 and completed.get(m, 0) > 0:
            observed = sum(
                x["charge"] if x["charge"] is not None else x["hold"] for x in actual
            )
            amount = max(amount, ceil(1.25 * observed * remaining / completed[m]))
        entry = dict(remaining=remaining, projected_calls=calls, nano=amount)
        if dataset:
            sizes = []
            for t in dataset.values():
                context = dict(
                    requirements=t["prompt"],
                    code=t["code"],
                    contract=contract_record(freeze(t["code"], t["checks"])),
                    discrepancies=[],
                    instruction="Return a corrected program.",
                    error=None,
                )
                sizes.append(len(wire(payload(Slot(m, t["task_id"], "D"), context))))
            entry["max_base_bytes"] = max(sizes)
        cur = currency(m)
        report[cur]["future"] += amount
        report[cur]["models"][m] = entry
    return report
