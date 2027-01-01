"""Offline reconstruction using only the public protocol, observations and cost ledger."""

from collections import Counter
from .plan import (
    ARMS,
    BATCH,
    FX,
    HERE,
    MODELS,
    ROOT,
    WORK,
    Slot,
    digest,
    ensure,
    file_hash,
    read,
    slots,
    tasks,
    historical,
)
from .meter import LIMIT, bound, currency
from .disclosure import (
    VERSION,
    MANIFEST,
    V1_MANIFEST,
    V1_PROTOCOL,
    original,
    original_index,
    price_band,
    public_protocol,
    check_host_projection,
)
from .freeze import check_protocol
from .export import PUBLIC, SLUGS
from .aggregate import summarize, bills
from .independent import rejudge
from geoassert.benchmark import load_index, load_records


def verify_call(c, slot, i, seen):
    uid = slot.uid(i)
    ensure(c["uid"] == uid and uid not in seen, "duplicate or mismatched exchange")
    seen.add(uid)
    ensure(
        c["hold"] == (None if c["status"] == "settled" else bound(slot.model)),
        "incorrect reservation",
    )
    if c["status"] == "settled":
        ensure(
            price_band(slot.model, c["usage"], c["tariff_band"])
            == (c["charge"], c["estimate"]),
            "rate or token mismatch",
        )
    else:
        ensure(
            c["charge"] is None and c["estimate"] is None and not c["usage"],
            "unknown charge cannot be zero",
        )
    if c["outcome"] == "ok" and c["actual"] is not None:
        ensure(
            c["actual"] == slot.model
            or (
                currency(slot.model) == "USD"
                and c["actual"].startswith(slot.model + "-")
            ),
            "unknown model",
        )


def check_row(r, s, proof, pins, initial_hash):
    ensure(r["initial"] == proof[s.task, initial_hash], "initial result mismatch")
    ensure(r["selection_digest"] == pins["entries"].get(s.name), "choice digest")
    if r["outcome"] == "missing":
        ensure(
            s.name in pins["missing"] and not r["rounds"] and r["selected"] is None,
            "missing label",
        )
        return
    rounds = r["rounds"]
    ensure(rounds and rounds[0]["hash"] == initial_hash, "unpaired R0")
    retained = None
    changes = set()
    for i, rd in enumerate(rounds):
        ensure(
            rd["index"] == i
            and rd["parent"] == retained
            and (i == 0) == (rd["decision"] == "initial"),
            "parent sequence",
        )
        if rd["decision"] in {"initial", "accepted"}:
            retained = i
        ensure(
            rd["retained"] == retained and (s.arm != "E" or retained == i),
            "invalid rollback",
        )
        if s.arm != "D":
            ensure(
                not rd["changes"] and rd["revision"] == rounds[0]["revision"],
                "contract edit outside D",
            )
        changes.update(rd["changes"])
        ensure(
            (rd["postseal"] is not None) == (s.arm in "AB")
            and (rd["active"] is not None) == (s.arm in "CDE"),
            "wrong measurement phase",
        )
        for cov in [rd["active"], rd["baseline"], rd["postseal"]]:
            if cov is not None:
                ensure(
                    cov["required"] == cov["passed"] + cov["failed"] + cov["skipped"],
                    "coverage mismatch",
                )
        if rd["verdict"] == "PASS":
            cov = rd["active"]
            ensure(
                cov
                and cov["required"] == cov["passed"] > 0
                and not rd["terminal"]
                and not rd["infrastructure"]
                and not rd["invalid_revision"]
                and not {"deleted", "made_optional"}.intersection(rd["changes"]),
                "false verification",
            )
    ensure(len(rounds) - 1 <= len(r["calls"]) <= min(len(rounds), 3), "exchange count")
    if s.arm == "A":
        ensure(len(rounds) == 1 and not r["calls"], "initial repair not allowed")
    ensure(
        r["skipped"]
        == sum(
            (rd["active"] or rd["postseal"] or {}).get("skipped", 0) for rd in rounds
        ),
        "skipped",
    )
    ensure(
        r["signal"] == bool(s.arm in "CDE" and rounds[0]["active"]["failed"]), "signal"
    )
    ensure(
        r["revised"] == bool(changes)
        and r["retargeted"] == ("value_changed" in changes)
        and r["weakened"]
        == bool(changes.intersection({"deleted", "made_optional", "relaxed"})),
        "revision markers",
    )
    ensure(
        r["rewritten"] == any(rd["hash"] != initial_hash for rd in rounds),
        "rewrite marker",
    )
    if r["selected"] is None:
        ensure(
            s.arm == "E" and r["failure"] and r["outcome"] == "unresolved",
            "missing delivery",
        )
        return
    ensure(r["selected"] == retained, "different delivery selected")
    h = rounds[retained]["hash"]
    ensure(r["modified"] == (h != initial_hash), "selected change marker")
    key = (s.task, h) if h == initial_hash else (s.name, h)
    ensure(proof[key] == r["outcome"], "incorrect independent classification")


def verify(folder=PUBLIC):
    protocol = check_protocol()
    release = original()
    ensure(read(folder / "protocol.json") == public_protocol(protocol), "site protocol")
    manifest = read(MANIFEST)
    ensure(
        manifest["original_manifest_sha256"] == V1_MANIFEST
        and manifest["original_protocol_sha256"] == V1_PROTOCOL
        and manifest["version"] == VERSION
        and manifest["seal"] == release["seal"]
        and manifest["batch"] == BATCH,
        "derived source mismatch",
    )
    ensure(
        release["batch"] == BATCH
        and manifest["public"]
        == {p.name: file_hash(p) for p in folder.iterdir() if p.is_file()},
        "public inventory",
    )
    index = load_index(folder)
    original_index(index, release, protocol)
    ensure(
        index["protocol_sha256"] == file_hash(folder / "protocol.json")
        and index["fx"] == FX
        and index["arms"] == ARMS
        and manifest["public"]["index.json"] == file_hash(folder / "index.json"),
        "site metadata drift",
    )
    pins = release["selection"]
    ensure(
        index["seal"] == release["seal"] == digest(pins)
        and pins["protocol"] == digest(protocol),
        "seal mismatch",
    )
    frame = {s.name: s for s in slots()}
    ensure(
        set(pins["entries"]).isdisjoint(pins["missing"])
        and set(pins["entries"]) | set(pins["missing"]) == set(frame),
        "incomplete sample frame",
    )
    data = tasks()
    ensure(
        [r["id"] for r in index["tasks"]] == list(data)
        and all(data[t["id"]]["prompt"] == t["brief"] for t in index["tasks"]),
        "different tasks",
    )
    ensure(
        file_hash(HERE / "evidence.json") == release["score_sha256"],
        "score file changed",
    )
    evidence = read(HERE / "evidence.json")
    specs = read(ROOT / "eval/scoring/requirements.json") | read(HERE / "rubrics.json")
    proof = {}
    expected_evidence = set()
    for name, result in evidence.items():
        tid = result["task"]
        h = result["code_hash"]
        ensure(
            result["seal"] == index["seal"] and result["spec"] == digest(specs[tid]),
            "wrong scoring record",
        )
        rating = rejudge(result, specs[tid])
        prefix = name.removeprefix("independent/").removesuffix(".json")
        ident = tid if prefix == "r0/" + tid else prefix
        ensure(
            (ident, h) not in proof and (ident == tid or frame[ident].task == tid),
            "unknown score",
        )
        proof[ident, h] = rating
    seen = set()
    counts = Counter()
    ledger = {cur: {p: [] for p in ("pilot", "main", "repeat")} for cur in LIMIT}
    ensure(tuple(m["id"] for m in index["models"]) == MODELS, "model order drift")
    for model in index["models"]:
        m = model["id"]
        cur = currency(m)
        ensure(model["file"] == SLUGS[m] + ".json", "record path mismatch")
        records = load_records(folder, index, model)
        for pilot in records["pilots"]:
            s = Slot(m, pilot["uid"].split("/")[2], "C")
            ensure(s.phase == "pilot", "non-pilot charge")
            verify_call(pilot, s, 1, seen)
            ledger[cur]["pilot"].append(pilot)
        ensure(
            sum(c["outcome"] == "ok" for c in records["pilots"]) == 1,
            "no accepted pilot",
        )
        for row in records["rows"]:
            s = Slot(m, row["task"], row["arm"], row["repeat"])
            r0 = data[s.task]["r0_sha256"]
            check_row(row, s, proof, pins, r0)
            expected_evidence.add((s.task, r0))
            if row["selected"] is not None:
                h = row["rounds"][row["selected"]]["hash"]
                if h != r0:
                    expected_evidence.add((s.name, h))
                    result = evidence["independent/" + s.name + ".json"]
                else:
                    result = evidence["independent/r0/" + s.task + ".json"]
                ensure(result["reason"] == row["reason_scored"], "explanation changed")
            for i, c in enumerate(row["calls"], 1):
                verify_call(c, s, i, seen)
                ledger[cur][s.phase].append(c)
            counts[s.phase] += 1
        expected = summarize(m, records["rows"], records["pilots"])
        ensure(
            all(model[k] == v for k, v in expected.items()), "aggregate mismatch: " + m
        )
    returned = [
        c["response_hash"]
        for groups in ledger.values()
        for entries in groups.values()
        for c in entries
        if c["response_hash"] is not None
    ]
    ensure(len(returned) == len(set(returned)), "reused provider response identifier")
    ensure(set(proof) == expected_evidence, "extra or missing evidence")
    ensure(counts == {"main": 3240, "repeat": 216}, "aggregate frame")
    distribution = Counter(
        c["tariff_band"]
        for groups in ledger.values()
        for calls in groups.values()
        for c in calls
    )
    ensure(dict(distribution) == manifest["tariff_bands"], "band inventory mismatch")
    for cur in LIMIT:
        expected = {p: bills(items) for p, items in ledger[cur].items()}
        amount = historical()[cur]["budget_charge_nano"] + sum(
            fee["charge_nano"] + fee["held_nano"] for fee in expected.values()
        )
        ensure(
            index["usage"][cur] == expected and amount <= LIMIT[cur],
            "currency ledger does not reconcile",
        )
    return dict(
        batch=BATCH,
        **counts,
        exchanges=len(seen),
        distinct_responses=len(returned),
        scores=len(proof),
        status=index["status"],
        missing=index["missing"],
        unresolved=index["unresolved"],
        seal=index["seal"],
    )


def verify_host():
    """Replay decisions against original and shuffled labels after the seal."""
    from .seal import verify_seal, replay, selection_file

    ensure((WORK / "seal.json").exists(), "seal required")
    import sqlite3
    from contextlib import closing

    class ReadOnly:
        def rows(self):
            uri = (WORK / "ledger.sqlite").resolve().as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True)) as db:
                db.row_factory = sqlite3.Row
                return [dict(r) for r in db.execute("SELECT * FROM calls ORDER BY uid")]

    book = ReadOnly()
    equivalent = check_host_projection()
    pinned = verify_seal(book)
    journal = {r["uid"]: r for r in book.rows()}
    evidence = read(HERE / "evidence.json")
    data = tasks()
    labels = [evidence["independent/r0/" + t + ".json"]["outcome"] for t in data]
    shuffled = dict(zip(data, labels[32:] + labels[:32], strict=True))
    count = 0
    for s in slots():
        if s.name in pinned["missing"]:
            continue
        row = read(selection_file(s))
        replay(row, s, dict(data[s.task], hidden_label=shuffled[s.task]), journal)
        count += 1
    return dict(
        choices_checked=count, changed_decisions=0, original_prices_verified=equivalent
    )
