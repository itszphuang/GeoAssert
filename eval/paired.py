"""Freeze protocol, produce paired choices, seal them. No scoring imports."""

from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from hashlib import sha256
from threading import Lock, Event

from geoassert.agent import run
from geoassert.contracts import require, validate
from geoassert.exporter import write_json
from geoassert.isolated import DockerRunner
from geoassert.repair import digest, contract_record
from meter import SOL, FLASH, GateError, BudgetError
from providers import CampaignProvider, SYSTEM, DSL, EDIT, SCHEMA
from run_mini_eval import tasks, sha

ROOT = Path(__file__).resolve().parent
PROTOCOL = "paired-2.1"
LABELS = dict(
    A="Initial Program / No Repair",
    B="Execution-Only Repair",
    C="GeoAssert Full",
    D="Without Contract Lock",
    E="Without Rollback",
)
MODELS = {SOL: (2, "sol"), FLASH: (3, "flash")}


def pin(path, data):
    if path.exists():
        require(
            json.loads(path.read_text(encoding="utf8")) == data,
            "frozen record differs: " + path.name,
        )
    else:
        with path.open("x", encoding="utf8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=True)
            f.write("\n")


def protocol(image):
    dataset = tasks()
    files = [
        "tasks.jsonl",
        "freeze.json",
        "scoring/requirements.json",
        "scoring/score.py",
        "scoring/isolated_score.py",
        "providers.py",
        "meter.py",
        "paired.py",
        "../uv.lock",
        *[
            "../src/geoassert/" + n + ".py"
            for n in (
                "agent",
                "llm",
                "geometry",
                "repair",
                "sandbox",
                "assertions",
                "checker",
                "splitter",
                "isolated",
                "runner_child",
                "types",
            )
        ],
    ]
    return dict(
        protocol=PROTOCOL,
        conditions=LABELS,
        input_origin="constructed",
        image=image,
        input_max=16384,
        max_output_tokens=8192,
        max_repairs=3,
        temperature="provider default",
        models={
            SOL: dict(
                reasoning_effort="medium", service_tier="default", api="Responses"
            ),
            FLASH: dict(
                enable_thinking=False, region="Beijing", api="Chat Completions"
            ),
        },
        system=SYSTEM,
        geometry=DSL,
        revision=EDIT,
        format=SCHEMA,
        task_ids=[t["task_id"] for t in dataset],
        sha256={f: sha256((ROOT / f).read_bytes()).hexdigest() for f in files},
    )


class TaskRunner(DockerRunner):
    """Share a single visible R0 measurement within a task's geometry-aware arms."""

    def __init__(self, image):
        super().__init__(image)
        self.cache = {}

    def __call__(self, code, checks, **options):
        key = (sha(code), digest(contract_record(checks)), options.get("remap", False))
        if key not in self.cache:
            self.cache[key] = super().__call__(code, checks, **options)
        elif options.get("on_step"):
            for s in self.cache[key].snapshots:
                options["on_step"](s)
        return self.cache[key]


def execution_only(initial, prompt, provider, runner):
    rows = []
    code = initial
    for i in range(4):
        outcome = runner.terminal(code)
        rows.append(dict(code=code, **outcome))
        if (
            outcome["kind"] in {None, "invalid_output", "infrastructure", "cancelled"}
            or i == 3
        ):
            break
        try:
            reply = provider.propose(
                dict(requirements=prompt, code=code, execution_error=outcome["error"])
            )
        except GateError:
            break
        code = reply.code
    return rows


def select_one(task, k, model, runner, provider, work):
    initial, prompt, checks = task["code"], task["prompt"], task["checks"]
    failure = None
    if k == "A":
        rows = [dict(code=initial)]
        selected = 0
        reason = "initial_program"
    elif k == "B":
        rows = execution_only(initial, prompt, provider, runner)
        selected = len(rows) - 1
        last = rows[-1]
        reason = "completed" if last["kind"] in {None, "invalid_output"} else "budget"
        if last["kind"] in {"infrastructure", "cancelled"}:
            failure = last["kind"]
    else:
        trace = run(
            prompt,
            initial,
            checks,
            provider,
            policy=k,
            isolated_runner=runner,
            timeout=45,
            mode="live",
            initial_source="user",
            defect_origin="seeded",
            model_version=model,
        )
        validate(trace, policy=k)
        rows = trace["rounds"]
        selected = trace["summary"]["selected_round"]
        reason = trace["summary"]["stop_reason"]
        if reason in {"cancelled", "error", "policy_stop"}:
            failure = reason
        write_json(work / (task["task_id"] + "_" + k + ".trace.json"), trace)
    failure = provider.failure or failure
    return dict(
        task_id=task["task_id"],
        design_id=task["design_id"],
        model_version=model,
        condition=k,
        r0_sha256=task["r0_sha256"],
        rounds=rows,
        selected_round=selected,
        hash=sha(rows[selected]["code"]),
        reason=reason if not failure else failure,
        failure=failure,
        request_ids=provider.request_ids,
        visible_prompts=provider.requests,
    )


def campaign(model, ledger, resolve, image, work, parallelism=2):
    phase, key = MODELS[model]
    dataset = tasks()
    pinned = protocol(image)
    pin(ROOT / "protocol.json", pinned)
    folder = work / key
    folder.mkdir(parents=True, exist_ok=True)
    pin(folder / "protocol.json", pinned)
    if (folder / "seal.json").exists():
        sealed = read_seal(folder)
        print(key, len(sealed), "sealed, no requests")
        return
    lock = Lock()
    stop = Event()
    ledger_path = folder / "selections"
    ledger_path.mkdir(exist_ok=True)

    def one_task(row):
        tid = row["task_id"]
        runner = TaskRunner(image)
        outcomes = []
        for k in LABELS:
            if stop.is_set():
                return
            path = ledger_path / (tid + "_" + k + ".json")
            if path.exists():
                frozen = json.loads(path.read_text(encoding="utf8"))
                require(
                    frozen["r0_sha256"] == row["r0_sha256"]
                    and frozen["model_version"] == model
                    and frozen["hash"]
                    == sha(frozen["rounds"][frozen["selected_round"]]["code"]),
                    "corrupt selection",
                )
            else:
                provider = CampaignProvider(
                    ledger,
                    resolve,
                    model,
                    phase,
                    f"{PROTOCOL}/{key}/{tid}/{k}",
                    mutable=k == "D",
                )
                frozen = select_one(row, k, model, runner, provider, folder)
                if frozen["failure"] in {
                    "campaign or phase ceiling",
                    "channel paused",
                    "pending",
                    "resume mismatch",
                }:
                    stop.set()
                    raise BudgetError(str(frozen["failure"]))
                write_json(path, frozen)
            outcomes.append(
                k
                + str(frozen["selected_round"])
                + ("!" + str(frozen["failure"]) if frozen["failure"] else "")
            )
            if frozen["failure"] and frozen["failure"].startswith(
                (
                    "http_401",
                    "http_403",
                    "http_429",
                    "snapshot_mismatch",
                    "tier_mismatch",
                    "connection_or_auth",
                )
            ):
                stop.set()
                raise GateError("channel needs inspection")
        with lock:
            print(key, tid, " ".join(outcomes), flush=True)

    with ThreadPoolExecutor(max_workers=parallelism) as pool:
        for _ in pool.map(one_task, dataset):
            pass
    files = sorted(ledger_path.glob("*.json"))
    require(len(files) == 120, "incomplete selection")
    sealed = [json.loads(f.read_text(encoding="utf8")) for f in files]
    pin(folder / "seal.json", dict(protocol=digest(pinned), selection=digest(sealed)))
    print(key, "sealed", len(sealed), digest(sealed), flush=True)


def read_seal(folder):
    records = [
        json.loads(f.read_text(encoding="utf8"))
        for f in sorted((folder / "selections").glob("*.json"))
    ]
    seal = json.loads((folder / "seal.json").read_text())
    require(
        len(records) == 120
        and digest(records) == seal["selection"]
        and digest(json.loads((folder / "protocol.json").read_text()))
        == seal["protocol"],
        "seal mismatch",
    )
    return records
