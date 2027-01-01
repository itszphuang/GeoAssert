"""Post-seal accounting. Only de-identified operation and scoring records are exported."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from geoassert.contracts import require
from geoassert.exporter import write_json
from geoassert.isolated import DockerRunner
from geoassert.repair import freeze
from paired import MODELS, read_seal, protocol
from run_mini_eval import sha, tasks
from meter import Meter, SCALE
from accounting import reconcile_call, costing

ROOT = Path(__file__).resolve().parent


def changes_for(trace):
    base = {a["id"]: a for a in trace["contract_assertions"]}
    changes = []
    for r in trace["rounds"][1:]:
        active = {
            a["id"]: a for a in r.get("revised_contract", trace["contract_assertions"])
        }
        for cid in sorted(set(active) | set(base)):
            old, new = base.get(cid), active.get(cid)
            if new == old:
                continue
            if not old:
                kind = "addition"
            elif not new:
                kind = "deletion"
            elif new["required"] != old["required"] and not new["required"]:
                kind = "made_optional"
            elif (
                old["expected"] == new["expected"]
                and old["scope"] == new["scope"]
                and old["relative"] == new["relative"]
                and (new["tolerance"] or 0) > (old["tolerance"] or 0)
            ):
                kind = "wider_tolerance"
            elif old["expected"] != new["expected"] or old["scope"] != new["scope"]:
                kind = "changed_target"
            else:
                kind = "reworded_or_revised"
            changes.append(dict(round=r["round_index"], check_id=cid, action=kind))
    return changes


def collect(work, image):
    work = Path(work)
    dataset = {t["task_id"]: t for t in tasks()}
    models = {key: read_seal(work / key) for _, key in MODELS.values()}
    require(
        protocol(image)
        == json.loads((ROOT / "protocol.json").read_text(encoding="utf8")),
        "protocol mismatch",
    )
    meter = Meter(work / "campaign.sqlite")
    write_json(ROOT / "usage.json", costing(meter))
    budget = {r["id"]: r for r in meter.rows()}
    runner = DockerRunner(image)
    offline = work / "offline"
    offline.mkdir(exist_ok=True)
    used = set()

    def outcome(tid, h):
        row = json.loads(
            (work / "scores" / (tid + "_" + h + ".json")).read_text(encoding="utf8")
        )
        require(row["task_id"] == tid and row["hash"] == h, "outcome mismatch")
        return row

    for model, (phase, key) in MODELS.items():
        runs = models[key]
        visible_initial = {
            r["task_id"]: r["rounds"][0] for r in runs if r["condition"] == "C"
        }

        def assemble(run):
            tid, k = run["task_id"], run["condition"]
            t = dataset[tid]
            h = run["hash"]
            first = outcome(tid, t["r0_sha256"])
            last = outcome(tid, h)
            index = run["selected_round"]
            require(h == sha(run["rounds"][index]["code"]), "selection mismatch")
            changes = []
            if k in "AB":
                # No visible signal was delivered. Use the paired R0 for offline reporting.
                visible = [visible_initial[tid]["verdict"]]
                for r in run["rounds"][1:]:
                    path = offline / (tid + "_" + sha(r["code"]) + ".json")
                    if not path.exists():
                        report = runner(
                            r["code"], freeze(t["code"], t["checks"]), remap=True
                        )
                        write_json(path, report.to_dict())
                    visible.append(
                        json.loads(path.read_text(encoding="utf8"))["verdict"]
                    )
                signal = False
                skips = visible_initial[tid]["coverage"]["skipped"]
            else:
                trace = json.loads(
                    (work / key / f"{tid}_{k}.trace.json").read_text(encoding="utf8")
                )
                require(trace["rounds"] == run["rounds"], "trace changed since seal")
                visible = [r["verdict"] for r in run["rounds"]]
                signal = bool(run["rounds"][0]["coverage"]["failed"])
                skips = run["rounds"][0]["coverage"]["skipped"]
                if k == "D":
                    changes = changes_for(trace)
            receipts = []
            for uid in run["request_ids"]:
                if uid not in budget:
                    require(bool(run["failure"]), "unmetered request")
                    continue
                item = budget[uid]
                require(
                    item["model"] == model and item["phase"] == phase,
                    "model or phase mismatch",
                )
                used.add(uid)
                receipts.append(
                    dict(
                        usage=json.loads(item["usage"]),
                        cost_nano=reconcile_call(item),
                        budget_charge_nano=item["charged"],
                        reservation_nano=item["reserve"],
                        elapsed_ms=item["elapsed_ms"],
                        status=item["reason"],
                        request_sha256=item["request_hash"],
                    )
                )
            all_known = all(c["usage"] is not None for c in receipts)

            def measured(name):
                return sum(c["usage"][name] for c in receipts) if all_known else None

            cost = dict(
                calls=len(receipts),
                currency="USD" if key == "sol" else "CNY",
                input_tokens=measured("input"),
                output_tokens=measured("output"),
                reasoning_tokens=measured("reasoning"),
                latency_ms=sum(c["elapsed_ms"] for c in receipts),
                estimated=sum(c["cost_nano"] or 0 for c in receipts) / SCALE,
                unknown=sum(
                    c["reservation_nano"] for c in receipts if c["cost_nano"] is None
                )
                / SCALE,
            )
            return dict(
                task_id=tid,
                design_id=t["design_id"],
                condition=k,
                model_version=model,
                selected_round=index,
                selected_sha256=h,
                r0_sha256=t["r0_sha256"],
                initial=first["outcome"],
                initial_reason=first["reason"],
                selected="unresolved" if run["failure"] else last["outcome"],
                selected_reason=run["failure"] or last["reason"],
                executable=first["executable"],
                signal=signal,
                skipped=skips,
                visible=visible,
                visible_source="offline" if k in "AB" else "agent",
                modified=bool(changes),
                weakened=any(
                    c["action"] in {"deletion", "made_optional", "wider_tolerance"}
                    for c in changes
                ),
                changes=changes,
                stop_reason=run["reason"],
                receipts=receipts,
                cost=cost,
            )

        with ThreadPoolExecutor(max_workers=3) as pool:
            records = list(pool.map(assemble, runs))
        require(
            {uid for uid, item in budget.items() if item["phase"] == phase}
            == {uid for uid in used if budget[uid]["phase"] == phase},
            "orphan receipt",
        )
        write_json(ROOT / "records" / (key + ".json"), records)
        print(key, len(records), "accounted for", flush=True)
