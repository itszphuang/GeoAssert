"""Export only enumerated observations and commitments. Never expose source replies."""

from hashlib import sha256
import json
import re
from .aggregate import summarize, bills
from .meter import Ledger, LIMIT
from .plan import (
    HERE,
    ROOT,
    BATCH,
    MODELS,
    TASKS,
    WORK,
    FAMILIES,
    REPEATS,
    ARMS,
    FX,
    digest,
    ensure,
    historical,
    read,
    pin,
    slots,
    file_hash,
)
from .freeze import check_protocol
from .independent import score_file
from .seal import verify_seal, selection_file

PUBLIC = ROOT / "web/public/benchmark/v2"
SLUGS = dict(
    zip(
        MODELS,
        (
            "luna",
            "sol",
            "astra",
            "flash",
            "pro",
            "qwen-flash",
            "qwen-max",
            "glm",
            "kimi",
        ),
        strict=True,
    )
)
COLUMNS = (
    "uid",
    "request_hash",
    "response_hash",
    "actual",
    "usage",
    "latency",
    "status",
    "outcome",
    "started",
    "ended",
    "hold",
    "charge",
    "estimate",
)
OUTCOMES = {
    "ok",
    "parse_error",
    "invalid_usage",
    "missing_usage",
    "timeout",
    "transport_error",
    "truncated",
    "incomplete",
    "withheld",
    "invalid_program",
    "invalid_rationale",
    "invalid_revision",
    "version_mismatch",
    "tier_mismatch",
    "empty_message",
    "malformed_json",
    "invalid_controls",
    "missing_fields",
}


def safe_call(row):
    obj = {k: row[k] for k in COLUMNS}
    obj["usage"] = json.loads(obj["usage"]) if obj["usage"] else None
    ensure(
        obj["outcome"] in OUTCOMES
        or re.fullmatch("http_[1-5][0-9]{2}", obj["outcome"] or ""),
        "unknown outcome",
    )
    return obj


def postseal_snapshot(row, tid, chain, stamp):
    name = (
        tid
        + ("-repair-" if row["round_index"] else "-initial-")
        + row["sha256"]
        + ".json"
    )
    info = read(WORK / "postseal-visible" / name)
    ensure(
        chain[name] == digest(info)
        and info["seal"] == stamp
        and info["task"] == tid
        and info["code_hash"] == row["sha256"]
        and info["remap"] == bool(row["round_index"]),
        "audit mismatch",
    )
    return info["measurement"]


def delivery(r, audit=None):
    # No program text, diagnostic payloads, provider response IDs, private rationale or prompts.
    term = r["terminal"] or {}
    visible = audit if audit is not None else r
    props = (visible.get("terminal") or {}).get("props") or {}
    why = r["decision_reason"]
    if why.startswith("Lost measurable evidence"):
        why = "Lost measurable evidence."
    patch = sha256(r["patch"].encode()).hexdigest() if r["patch"] else None
    return dict(
        index=r["round_index"],
        parent=r["parent_round"],
        retained=r["retained_round"],
        hash=r["sha256"],
        patch=patch,
        decision=r["decision"],
        verdict=r["verdict"],
        why=why,
        volume_mm3=props.get("volume"),
        postseal=audit["coverage"] if audit is not None else None,
        active=r["coverage"],
        baseline=r["baseline_coverage"],
        revision=digest(r["contract"]),
        changes=sorted({flag for change in r["edits"] for flag in change["flags"]}),
        terminal=term.get("kind", term.get("failure_kind")),
        infrastructure=bool(visible.get("infrastructure_error")),
        invalid_revision=r["revision_error"],
    )


def records_for(s, choice, calls, initial, result, diagnostics, stamp):
    history = (
        [
            delivery(
                r,
                postseal_snapshot(r, s.task, diagnostics, stamp)
                if s.arm in "AB"
                else None,
            )
            for r in choice["rounds"]
        ]
        if choice
        else []
    )
    selected = choice["selected_round"] if choice else None
    edits = {action for r in history for action in r["changes"]}
    alarm = bool(history and s.arm in "CDE" and history[0]["active"]["failed"])
    skipped = sum(
        (r["active"] or r["postseal"] or {}).get("skipped", 0) for r in history
    )
    return dict(
        task=s.task,
        arm=s.arm,
        repeat=s.repeat,
        initial=initial or "unresolved",
        outcome=(
            "missing" if not choice else (result["outcome"] if result else "unresolved")
        ),
        reason=choice["reason"] if choice else "missing",
        failure=choice["failure"] if choice else None,
        selected=selected,
        reason_scored=result["reason"] if result else None,
        elapsed_ms=choice["elapsed_ms"] if choice else None,
        signal=alarm,
        rewritten=bool(
            history and any(h["hash"] != history[0]["hash"] for h in history[1:])
        ),
        modified=bool(
            selected is not None and history[selected]["hash"] != history[0]["hash"]
        ),
        revised=bool(edits),
        weakened=bool(edits.intersection({"deleted", "made_optional", "relaxed"})),
        retargeted="value_changed" in edits,
        skipped=skipped,
        rounds=history,
        calls=calls,
        selection_digest=digest(choice) if choice else None,
    )


def write_once(path, obj):
    pin(path, obj)
    return file_hash(path)


def compile_site(dest=WORK / "private-export-v1", *, preview=False):
    """Reconstruct the original private export on the host, outside runtime assets."""
    ensure(dest.resolve().is_relative_to(WORK.resolve()), "v1 is host-only")
    ensure(
        not preview or dest.resolve().is_relative_to(WORK.resolve()),
        "preview outside working evidence",
    )
    protocol = check_protocol()
    ensure((WORK / "ledger.sqlite").is_file(), "no ledger")
    book = Ledger(WORK / "ledger.sqlite")
    if preview:
        sealed = dict(entries={}, missing=[s.name for s in slots()], ledger=None)
        scores = {}
    else:
        sealed = verify_seal(book)
        scores = read(WORK / "independent-seal.json")
    stamp = digest(sealed)
    diagnostics = {} if preview else read(WORK / "postseal-visible.json")
    rows = book.rows()
    pilots = {
        m: [safe_call(r) for r in rows if r["phase"] == "pilot" and r["model"] == m]
        for m in MODELS
    }
    journal = {m: [] for m in MODELS}
    calls = {}
    evidence = {}
    if not preview:
        for row in rows:
            if row["phase"] != "pilot":
                calls.setdefault(
                    (row["model"], row["task"], row["arm"], row["rep"]), []
                ).append(safe_call(row))

    def scored(s, h, r0):
        p = score_file(s, h, r0)
        key = p.relative_to(WORK).as_posix()
        if key not in evidence:
            result = read(p)
            ensure(
                scores[key] == digest(result)
                and result["seal"] == stamp
                and result["task"] == s.task
                and result["code_hash"] == h,
                "wrong independent receipt",
            )
            evidence[key] = result
        return evidence[key]

    r0_table = {t["id"]: t["r0"] for t in protocol["tasks"]}
    for s in slots():
        h = r0_table[s.task]
        initial = None if preview else scored(s, h, h)["outcome"]
        choice = None if s.name in sealed["missing"] else read(selection_file(s))
        after = (
            scored(s, choice["selected_hash"], h)
            if choice and choice["selected_hash"]
            else None
        )
        entry = records_for(
            s,
            choice,
            calls.pop((s.model, s.task, s.arm, s.repeat), []),
            initial,
            after,
            diagnostics,
            stamp,
        )
        journal[s.model].append(entry)
    ensure(
        not calls and set(evidence) == set(scores), "unattributed expenses or ratings"
    )
    models = []
    for m in MODELS:
        listing = dict(
            batch=BATCH, model=m, seal=stamp, pilots=pilots[m], rows=journal[m]
        )
        filename = SLUGS[m] + ".json"
        models.append(
            dict(
                **summarize(m, journal[m], pilots[m]),
                file=filename,
                sha256=write_once(dest / filename, listing),
            )
        )
    usage = {
        cur: dict(
            history=historical()[cur],
            cap=LIMIT[cur],
            **{
                phase: bills(
                    [
                        safe_call(c)
                        for c in rows
                        if c["phase"] == phase
                        and c["currency"] == cur
                        and (not preview or phase == "pilot")
                    ]
                )
                for phase in ("pilot", "main", "repeat")
            },
        )
        for cur in LIMIT
    }
    missing = sum(m["missing"] for m in models)
    unknown = sum(m["unresolved"] for m in models)
    protocol_sha = write_once(dest / "protocol.json", protocol)
    from .plan import tasks

    dataset = tasks()
    labels = [
        dict(
            id=t,
            family=dataset[t]["family"],
            group=FAMILIES[t[0]],
            title=dataset[t].get("title", dataset[t]["family"].capitalize()),
            brief=dataset[t]["prompt"],
        )
        for t in TASKS
    ]
    index = dict(
        batch=BATCH,
        version=1,
        protocol_sha256=protocol_sha,
        seal=stamp,
        frozen=protocol["frozen_at"],
        planned=3456,
        first=3240,
        repeats=216,
        missing=missing,
        unresolved=unknown,
        status="partial" if missing or unknown else "complete",
        fx=FX,
        tasks=labels,
        repeat_tasks=list(REPEATS),
        arms=ARMS,
        models=models,
        usage=usage,
    )
    index_hash = write_once(dest / "index.json", index)
    if not preview:
        evidence_hash = write_once(HERE / "evidence.json", evidence)
        write_once(
            HERE / "release.json",
            dict(
                batch=BATCH,
                seal=stamp,
                selection=sealed,
                score_sha256=evidence_hash,
                public={p.name: file_hash(p) for p in sorted(dest.glob("*.json"))},
                site_index=index_hash,
            ),
        )
    return index
