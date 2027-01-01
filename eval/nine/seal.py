"""Verify the selection and request journals before any scoring or export."""

from .plan import WORK, HERE, BATCH, digest, ensure, pin, read, slots, tasks
from .policy import sha, change_log, reason_for
from geoassert.repair import (
    fields,
    diff,
    feedback,
    contract_record,
    freeze,
    fingerprint,
)
from .providers import payload


def selection_file(s, root=WORK):
    return root / "choices" / (s.name + ".json")


def replay(row, slot, task, ledger):
    """Rebuild parentage and acceptance from observed public measurements alone."""
    ensure(all(row[k] == v for k, v in slot.record().items()), "slot mismatch")
    rounds = row["rounds"]
    ensure(
        1 <= len(rounds) <= 4
        and row["r0_sha256"] == task["r0_sha256"] == sha(rounds[0]["code"]),
        "changed construction",
    )
    arm = slot.arm
    ensure(arm != "A" or len(rounds) == 1, "A changed")
    original = contract_record(freeze(task["code"], task["checks"]))
    ensure(
        digest(rounds[0]["contract"]) == digest(original), "original contract differs"
    )
    retained = None
    seen = set()
    early = None
    contexts = []
    for i, r in enumerate(rounds):
        ensure(
            not early
            and r["round_index"] == i
            and r["parent_round"] == retained
            and r["sha256"] == sha(r["code"]),
            "round sequence",
        )
        parent = rounds[retained] if i else None
        prev = parent["contract"] if i else original
        if i:
            ensure(
                r["patch"] == diff(parent["code"], r["code"], retained, i),
                "wrong patch",
            )
            contexts.append(public_context(arm, task, parent))
            call = ledger[slot.uid(i)]
            ensure(call["outcome"] == "ok", "round without a reply")
            import json

            ensure(json.loads(call["reply"])["code"] == r["code"], "receipt differs")
        contract = r["contract"]
        ensure(
            arm == "D" or digest(contract) == digest(original),
            "locked contract mutated",
        )
        if arm in "AB":
            decision = "accepted" if i else "initial"
            if arm == "A":
                early = "initial"
            elif r["terminal"]["kind"] in (None, "invalid_output"):
                early = "no_exception"
        else:
            check = fields(r, contract)
            ensure(
                digest(check["coverage"]) == digest(r["coverage"]), "coverage changed"
            )
            ensure(r["score"] == check["score"], "visible score changed")
            ensure(
                digest(r["edits"])
                == digest(change_log(rounds[0]["contract"], contract)),
                "revision mismatch",
            )
            decision, why = reason_for(dict(r), contract, original, parent, prev, arm)
            ensure(why == r["decision_reason"], "decision justification")
        ensure(r["decision"] == decision, "decision drift")
        if decision in {"initial", "accepted"}:
            retained = i
        ensure(r["retained_round"] == retained, "wrong retention")
        if arm in "CDE":
            key = (fingerprint(r["code"]), digest(contract))
            if rounds[retained]["verdict"] == "PASS":
                early = "verified"
            elif key in seen and (decision != "accepted" or arm == "E"):
                early = "stagnated"
            seen.add(key)
    if row["failure"]:
        ensure(not early and len(rounds) <= 3, "late request")
        contexts.append(public_context(arm, task, rounds[retained]))
        if arm == "E":
            retained = None
    else:
        ensure(
            (
                early == row["reason"]
                if early
                else len(rounds) == 4 and row["reason"] == "round_limit"
            ),
            "stop mismatch",
        )
    ensure(
        row["selected_round"] == retained
        and row["selected_hash"]
        == (rounds[retained]["sha256"] if retained is not None else None),
        "delivery mismatch",
    )
    keys = [slot.uid(i + 1) for i in range(len(contexts))]
    ensure(row["requests"] == keys, "request sequence")
    for uid, context in zip(keys, contexts, strict=True):
        if uid not in ledger:
            ensure(
                row["failure"] in {"withheld_context", "input_guard"}
                and uid == keys[-1],
                "orphan request",
            )
            continue
        ensure(
            digest(payload(slot, context)) == ledger[uid]["request_hash"],
            "prompt drift",
        )
    return [u for u in keys if u in ledger]


def public_context(arm, task, parent):
    if arm == "B":
        return dict(
            requirements=task["prompt"],
            code=parent["code"],
            execution_error=parent["terminal"]["error"],
        )
    return feedback(task["prompt"], parent, parent["contract"], arm == "D")


def make_index(book, root=WORK, first=False, partial=False):
    data = tasks()
    journals = {c["uid"]: c for c in book.rows()}
    ids = set()
    entries = {}
    absent = []
    for s in slots():
        if first and s.repeat:
            continue
        path = selection_file(s, root)
        if not path.exists():
            absent.append(s.name)
            continue
        row = read(path)
        used = replay(row, s, data[s.task], journals)
        ensure(not ids.intersection(used), "receipt reused")
        ids.update(used)
        entries[s.name] = digest(row)
    ensure(len(entries) + len(absent) == (3240 if first else 3456), "slot accounting")
    ensure(partial or not absent, "incomplete choices")
    bill = [x for x in journals.values() if not first or x["phase"] != "repeat"]
    orphan = [r for r in bill if r["phase"] != "pilot" and r["uid"] not in ids]
    ensure(
        all(
            f"{r['model']}/{r['task']}_{r['arm']}_{r['rep']}" in absent for r in orphan
        ),
        "unexplained receipt",
    )
    ensure(not any(r["status"] == "pending" for r in bill), "in-flight requests")
    return dict(
        batch=BATCH,
        protocol=digest(read(HERE / "protocol.json")),
        entries=entries,
        missing=absent,
        ledger=digest(bill),
    )


def seal(book, root=WORK, first=False, partial=False):
    index = make_index(book, root, first, partial)
    path = root / ("first-seal.json" if first else "seal.json")
    pin(path, index)
    return index


def verify_seal(book, root=WORK):
    sealed = read(root / "seal.json")
    ensure(sealed == make_index(book, root, partial=True), "selection seal mismatch")
    return sealed
