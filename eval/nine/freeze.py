"""Freeze the research design once. Reading a protocol cannot start a paid run."""

from collections import Counter
from datetime import datetime

from .plan import (
    HERE,
    ROOT,
    WORK,
    BATCH,
    IMAGE,
    ARMS,
    MAX_INPUT,
    MAX_OUTPUT,
    MAX_ROUNDS,
    MODELS,
    REPEATS,
    TASKS,
    FX,
    digest,
    ensure,
    file_hash,
    historical,
    pin,
    read,
    tasks,
    Slot,
    slots,
)
from .meter import CN, LIMIT, Ledger
from .providers import (
    settings,
    SYSTEM,
    EXTRA,
    EDIT,
    DSL,
    SCHEMA,
    DEV,
    DEV2,
    DEV3,
    payload,
)
from .forecast import forecast

PINNED = [
    "uv.lock",
    "eval/usage.json",
    "eval/tasks.jsonl",
    "eval/protocol.json",
    "eval/freeze.json",
    "eval/paired.py",
    "eval/providers.py",
    "eval/meter.py",
    "eval/aggregate.py",
    "eval/accounting.py",
    "eval/run_mini_eval.py",
    "eval/scoring/requirements.json",
    "eval/scoring/isolated_score.py",
    "eval/nine/history/sandbox.py.txt",
    "eval/nine/tasks.jsonl",
    "eval/nine/rubrics.json",
    "eval/nine/rates.json",
    *[
        "eval/nine/" + n + ".py"
        for n in (
            "plan",
            "providers",
            "meter",
            "forecast",
            "policy",
            "dispatch",
            "collect",
            "seal",
            "independent",
            "designs",
            "preflight",
            "controls",
            "freeze",
        )
    ],
    *[
        "src/geoassert/" + n + ".py"
        for n in (
            "assertions",
            "checker",
            "geometry",
            "isolated",
            "llm",
            "repair",
            "runner_child",
            "splitter",
            "types",
            "exporter",
            "sandbox",
        )
    ],
]


def historic_pins():
    old = read(ROOT / "eval/protocol.json")
    ensure(old["image"] == IMAGE, "image identity")
    for path, h in old["sha256"].items():
        source = (
            HERE / "history/sandbox.py.txt"
            if path == "../src/geoassert/sandbox.py"
            else ROOT / "eval" / path
        )
        ensure(file_hash(source) == h, "historical pin mismatch: " + path)
    return historical()


def design():
    records = tasks()
    frame = list(slots())
    ensure(len(set(frame)) == len(frame) == 3456, "slot collisions")
    return dict(
        batch=BATCH,
        version=1,
        common_input="constructed",
        models={m: settings(Slot(m, "M01", "C")) for m in MODELS},
        arm_labels=ARMS,
        ceiling=LIMIT,
        opening=historic_pins(),
        image=IMAGE,
        max_input_tokens=MAX_INPUT,
        max_output_including_reasoning=MAX_OUTPUT,
        max_repairs=MAX_ROUNDS,
        temperature="provider default",
        input_origin="public constructed fixtures",
        prompts=dict(system=SYSTEM + EXTRA, geometry=DSL, revision=EDIT, reply=SCHEMA),
        diagnostic_policy="Full code plus execution error for B. Only the active contract and visible discrepancies for C/D/E.",
        algorithm=dict(
            A="Deliver the construction.",
            B="Call only after an execution exception.",
            C="Protect coverage, rollback to the retained parent, stop on pass, stagnation or limit.",
            D="Allow active assertion edits. Preserve required IDs. Remeasure the baseline for audit only.",
            E="Always replace the parent. No valid final reply means no delivery on that attempt.",
            failure="Record paid failures. C/D retain the prior selected candidate on missing replies. No automatic retries.",
        ),
        scoring="Final valid single solid, location and extents ±0.01 mm, volume ±0.05 mm³, independent point tests. No prefixes.",
        groups=dict(standard=24, complex=36, pressure=12),
        tasks=[
            dict(
                id=k,
                design=r["design_id"],
                family=r["family"],
                r0=r["r0_sha256"],
                input=digest(r),
            )
            for k, r in records.items()
        ],
        families=dict(Counter(r["family"] for r in records.values())),
        repeat_tasks=list(REPEATS),
        repeat_arm="C",
        extra_runs=2,
        first=3240,
        additional=216,
        placement_sha256=digest([s.record() for s in frame]),
        fx=FX,
        hashes={p: file_hash(ROOT / p) for p in PINNED},
    )


def check_protocol():
    frozen = read(HERE / "protocol.json")
    current = design()
    ensure(all(current[k] == frozen.get(k) for k in current), "protocol drift")
    return frozen


def freeze():
    if (HERE / "protocol.json").is_file():
        return check_protocol()
    ensure((WORK / "ledger.sqlite").is_file(), "missing pilot ledger")
    book = Ledger(WORK / "ledger.sqlite")
    dev = book.rows()
    ensure(
        len(dev) == 11
        and all(r["phase"] == "pilot" and r["status"] == "settled" for r in dev),
        "unexpected charges before freeze",
    )
    for row in dev:
        key = Slot(row["model"], row["task"], "C")
        sample = dict(DEV01=DEV, DEV02=DEV2, DEV03=DEV3)[key.task]
        ensure(digest(payload(key, sample)) == row["request_hash"], "pilot hash")
    qa = read(WORK / "fixture-acceptance.json")
    controls = read(WORK / "control-acceptance.json")
    ensure(
        len(controls) == 3 and set(qa) == set(TASKS[24:]), "offline review incomplete"
    )
    data = tasks()
    rubrics = read(HERE / "rubrics.json")
    for tid, r in qa.items():
        ensure(
            r["ok"]
            and r["fixture"] == digest([data[tid], rubrics[tid]])
            and r["image"] == IMAGE,
            "stale fixture QA",
        )
    projection = forecast(book)
    pin(WORK / "forecast.json", projection)
    for cur, row in projection.items():
        ensure(row["future"] <= row["available"], "forecast exceeds " + cur)
    reviewed = dict(
        controls=digest(controls),
        fixtures=digest(qa),
        pilots=digest(dev),
        projected_nano={cur: row["future"] for cur, row in projection.items()},
    )
    result = dict(
        **design(),
        reviewed=reviewed,
        frozen_at=datetime.now(CN).isoformat(timespec="seconds"),
    )
    pin(HERE / "protocol.json", result)
    pin(WORK / "protocol.json", result)
    return result


if __name__ == "__main__":
    value = freeze()
    print(BATCH, digest(value), value["reviewed"]["projected_nano"])
