"""The public sample frame. No labels, answer keys, private responses or credentials."""

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path
import os
from uuid import uuid4

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BATCH = "paired-nine-1"
WORK = ROOT / "results" / BATCH
IMAGE = "sha256:1d0345af0c139bffdee63998f44b25731e6b35477df5ed06f1d306e269a48fdb"
MODELS = (
    "gpt-6-luna",
    "gpt-6.2-sol",
    "gpt-6.3-astra",
    "deepseek-v4.1-flash-1214",
    "deepseek-v4-pro-0813",
    "qwen3.8-flash",
    "qwen4-max",
    "glm-5.4",
    "kimi-k3.1-pro",
)
ARMS = dict(
    A="Initial Program",
    B="Execution Only",
    C="GeoAssert Full",
    D="Without Contract Lock",
    E="Without Rollback",
)
FAMILIES = dict(
    T="standard", M="dependencies", G="topology", R="multiple", P="pressure"
)
TASKS = tuple(
    f"{letter}{n:02}"
    for letter in FAMILIES
    for n in range(1, 25 if letter == "T" else 13)
)
REPEATS = tuple(f"{letter}{n:02}" for letter in "MGRP" for n in (2, 6, 10))
MAX_INPUT, MAX_OUTPUT, MAX_ROUNDS = 16384, 8192, 3
FX = dict(
    date="2026-12-31",
    usd_cny="6.6988",
    source="https://www.chinamoney.com.cn/chinese/ccprnoticecontent/index.html?searchDate=2026-12-31",
)


def ensure(ok, why):
    if not ok:
        raise ValueError(why)


def wire(value):
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf8")


def digest(value):
    return sha256(wire(value)).hexdigest()


def file_hash(p):
    return sha256(p.read_bytes()).hexdigest()


def read(p):
    return json.loads(p.read_text(encoding="utf8"))


def pin(path, value):
    """Write-once JSON. Install atomically, never replace an earlier record."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        ensure(read(path) == value, "pinned file differs: " + path.name)
        return
    tmp = path.with_suffix("." + uuid4().hex + ".pending")
    with tmp.open("xb") as f:
        f.write(wire(value) + b"\n")
        f.flush()
        os.fsync(f.fileno())
    if os.name == "nt":
        tmp.rename(path)
    else:
        os.link(tmp, path)
        tmp.unlink()


@dataclass(frozen=True)
class Slot:
    model: str
    task: str
    arm: str
    repeat: int = 0

    def __post_init__(self):
        ensure(
            self.model in MODELS and self.arm in ARMS and type(self.repeat) is int,
            "outside approved sample frame",
        )
        ensure(
            (self.repeat == 0 and self.task in TASKS)
            or (self.repeat in (1, 2) and self.task in REPEATS and self.arm == "C")
            or (self.repeat == 0 and self.task == "DEV01" and self.arm == "C")
            or (
                self.repeat == 0
                and self.task in ("DEV02", "DEV03")
                and self.arm == "C"
                and self.model == "qwen4-max"
            ),
            "invalid task or repetition",
        )

    @property
    def phase(self):
        return (
            "pilot"
            if self.task in ("DEV01", "DEV02", "DEV03")
            else ("repeat" if self.repeat else "main")
        )

    @property
    def name(self):
        return f"{self.model}/{self.task}_{self.arm}_{self.repeat}"

    def uid(self, step):
        ensure(
            type(step) is int
            and 1 <= step <= MAX_ROUNDS
            and self.arm != "A"
            and (self.phase != "pilot" or step == 1),
            "outside round budget",
        )
        return f"{BATCH}/{self.model}/{self.task}/{self.arm}/{self.repeat}/{step}"

    def record(self):
        return asdict(self)


def slots():
    for tid in TASKS:
        for model in MODELS:
            for arm in ARMS:
                yield Slot(model, tid, arm)
    for repeat in (1, 2):
        for tid in REPEATS:
            for model in MODELS:
                yield Slot(model, tid, "C", repeat)


def historical():
    ledger = read(ROOT / "eval/usage.json")
    ensure(ledger["scale"] == 10**9, "historical ledger unit")
    rows = list(ledger["stages"].values())
    ensure(all(not row["unknown_nano"] for row in rows), "check historical holds")
    totals = {}
    for c in ("USD", "CNY"):
        totals[c] = {
            k: sum(r[k] for r in rows if r["currency"] == c)
            for k in ("requests", "budget_charge_nano", "estimate_nano")
        }
    ensure(
        totals
        == dict(
            USD=dict(
                requests=72, budget_charge_nano=295355000, estimate_nano=295355000
            ),
            CNY=dict(requests=68, budget_charge_nano=75923000, estimate_nano=51399480),
        ),
        "reconcile historical ledger before sending",
    )
    return totals


def tasks():
    from run_mini_eval import tasks as standard

    rows = standard() + [
        json.loads(line)
        for line in (HERE / "tasks.jsonl").read_text(encoding="utf8").splitlines()
    ]
    ensure(tuple(r["task_id"] for r in rows) == TASKS, "task set differs")
    ensure(
        all(
            sha256(r["code"].encode()).hexdigest() == r["r0_sha256"]
            and r["origin"] == "constructed"
            for r in rows
        ),
        "input differs",
    )
    return {r["task_id"]: r for r in rows}
