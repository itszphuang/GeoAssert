"""Reconcile planned denominators independently of how candidate programs were produced."""

from geoassert.contracts import require, validator

CONDITIONS = "ABCDE"
OUTCOMES = {"correct", "incorrect", "unresolved"}
PROTOCOL = "paired-2.1"


def ratio(n, total):
    return dict(n=n, total=total)


def condition_summary(rows, k, initial):
    attempted = [r for r in rows if r]
    good = {tid for tid, r in initial.items() if r["initial"] == "correct"}
    bad = {tid for tid, r in initial.items() if r["initial"] == "incorrect"}
    silent = {tid for tid in bad if initial[tid]["executable"]}

    def transitions(cohort, outcome):
        return sum(
            r["task_id"] in cohort and r["selected"] == outcome for r in attempted
        )

    def signals(cohort):
        if k in "AB":
            return None
        return ratio(
            sum(r["task_id"] in cohort and r["signal"] for r in attempted), len(cohort)
        )

    def cost(key):
        values = [r["cost"].get(key) for r in attempted]
        return (
            (round(sum(values), 9) if key == "estimated" else sum(values))
            if values and None not in values
            else None
        )

    correct = sum(r["selected"] == "correct" for r in attempted)
    incorrect = sum(r["selected"] == "incorrect" for r in attempted)
    convergence = [
        sum("PASS" in r["visible"][: i + 1] for r in attempted) for i in range(4)
    ]
    exposed = [r for r in attempted if r["cost"]["calls"]]
    return dict(
        initial=ratio(len(good), len(rows)),
        modified=ratio(sum(bool(r.get("modified")) for r in exposed), len(exposed)),
        weakened=ratio(sum(bool(r.get("weakened")) for r in exposed), len(exposed)),
        planned=len(rows),
        attempted=len(attempted),
        missing=len(rows) - len(attempted),
        correct=correct,
        incorrect=incorrect,
        unresolved=len(attempted) - correct - incorrect,
        detection=signals(silent),
        false_alarm=signals(good),
        repairs=ratio(transitions(bad, "correct"), len(bad)),
        regressions=ratio(transitions(good, "incorrect"), len(good)),
        unresolved_from_correct=transitions(good, "unresolved"),
        unresolved_from_incorrect=transitions(bad, "unresolved"),
        visible_pass_by=convergence,
        attempted_by=[sum(len(r["visible"]) > i for r in attempted) for i in range(4)],
        never_passed=len(attempted) - convergence[-1],
        unverified=sum(r["visible"][:1] == ["UNVERIFIED"] for r in attempted),
        skipped=sum(bool(r["skipped"]) for r in attempted),
        cost=dict(
            currency=next((r["cost"].get("currency", "N/A") for r in attempted), "N/A"),
            estimated=cost("estimated"),
            unknown=sum(r["cost"].get("unknown", 0) for r in attempted),
            reasoning_tokens=cost("reasoning_tokens"),
            calls=sum(r["cost"]["calls"] for r in attempted),
            repairs=sum(max(0, len(r["visible"]) - 1) for r in attempted),
            **{
                key: cost(key)
                for key in ("latency_ms", "input_tokens", "output_tokens")
            },
        ),
    )


def metrics(ids, table, initial):
    def pairs(k):
        out = dict(wins=0, losses=0, ties=0, unresolved=0)
        for tid in ids:
            a, b = [
                table.get((tid, c), {}).get("selected", "unresolved") for c in ("C", k)
            ]
            name = (
                "unresolved"
                if "unresolved" in {a, b}
                else "ties"
                if a == b
                else "wins"
                if a == "correct"
                else "losses"
            )
            out[name] += 1
        return out

    return dict(
        conditions={
            k: condition_summary(
                [table.get((tid, k)) for tid in ids],
                k,
                {tid: initial[tid] for tid in ids if tid in initial},
            )
            for k in CONDITIONS
        },
        pairs={"C_" + k: pairs(k) for k in "ABDE"},
    )


def aggregate(
    tasks, records, *, model_version=None, provenance="No authorized model run"
):
    summary = dict(
        schema_version="2.0", protocol_version=PROTOCOL, provenance=provenance
    )
    if not records:
        return dict(summary, status="EVAL_PENDING")
    require(bool(model_version), "freeze model snapshot first")
    ids = {t["task_id"]: t for t in tasks}
    families = sorted({t["family"] for t in tasks})
    require(
        len(ids) == len(tasks) == len({t["design_id"] for t in tasks}) == 24
        and len(families) == 6,
        "invalid planned matrix",
    )
    table = {}
    initial = {}
    for r in records:
        tid, k = r["task_id"], r["condition"]
        require(
            (tid, k) not in table and tid in ids and k in set(CONDITIONS),
            "duplicate or out-of-plan record",
        )
        require(
            r["r0_sha256"] == ids[tid]["r0_sha256"]
            and r["model_version"] == model_version,
            "pair mismatch",
        )
        require(r["initial"] in OUTCOMES and r["selected"] in OUTCOMES, "bad outcome")
        require(
            0 < len(r["visible"]) <= (1 if k == "A" else 4)
            and all(
                v in {"PASS", "FAIL", "EXEC_ERROR", "UNVERIFIED"} for v in r["visible"]
            ),
            "invalid round record",
        )
        require(0 <= r["cost"]["calls"] <= (0 if k == "A" else 3), "budget violation")
        if k == "A":
            require(r["initial"] == r["selected"], "one-shot changed R0")
        prior = initial.setdefault(tid, r)
        require(
            all(prior[name] == r[name] for name in ("initial", "executable")),
            "shared R0 outcome changed",
        )
        table[tid, k] = r
    missing = [f"{tid}/{k}" for tid in ids for k in CONDITIONS if (tid, k) not in table]
    unresolved = sorted(
        f"{tid}/{k}"
        for (tid, k), r in table.items()
        if "unresolved" in (r["selected"], r["initial"])
    )
    groups = {f: [tid for tid, t in ids.items() if t["family"] == f] for f in families}
    require(all(len(g) == 4 for g in groups.values()), "family size")
    summary.update(
        status="EVAL_PARTIAL" if missing else "EVAL_COMPLETE",
        model_version=model_version,
        overall=metrics(ids, table, initial),
        families={f: metrics(g, table, initial) for f, g in groups.items()},
        missing=missing,
        unresolved=unresolved,
    )
    validate_summary(summary)
    return summary


def validate_summary(result):
    validator("evaluation").validate(result)
    if result["status"] == "EVAL_PENDING":
        return
    groups = result["families"]
    require(len(groups) == 6, "wrong number of families")
    for m, total in [(result["overall"], 24), *((g, 4) for g in groups.values())]:
        for k, c in m["conditions"].items():
            require(
                total == c["planned"] == c["attempted"] + c["missing"]
                and c["attempted"] == c["correct"] + c["incorrect"] + c["unresolved"],
                "inconsistent totals",
            )
            for value in [
                c["modified"],
                c["weakened"],
                c["initial"],
                c["detection"],
                c["false_alarm"],
                c["repairs"],
                c["regressions"],
            ]:
                require(
                    value is None or value["n"] <= value["total"] <= total,
                    "invalid fraction",
                )
            require(
                c["visible_pass_by"] == sorted(c["visible_pass_by"])
                and c["attempted_by"] == sorted(c["attempted_by"], reverse=True)
                and c["visible_pass_by"][-1] + c["never_passed"]
                == c["attempted"]
                == c["attempted_by"][0],
                "round accounting",
            )
        for p in m["pairs"].values():
            require(sum(p.values()) == total, "pair mismatch")
    for k, c in result["overall"]["conditions"].items():
        for field in (
            "missing",
            "attempted",
            "correct",
            "incorrect",
            "unresolved",
            "skipped",
            "never_passed",
        ):
            require(
                sum(g["conditions"][k][field] for g in groups.values()) == c[field],
                "family mismatch",
            )
    require(
        len(result["missing"])
        == sum(c["missing"] for c in result["overall"]["conditions"].values())
        and bool(result["missing"]) == (result["status"] == "EVAL_PARTIAL"),
        "matrix incomplete",
    )
