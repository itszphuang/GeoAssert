"""Decision rules for the new sample frame. No scoring module is imported.

The only shared input measurements are the common R0 for each task and
execution mode. Different samples always use different model request keys.
"""

from dataclasses import replace
from hashlib import sha256
from threading import Lock, BoundedSemaphore
import time

from geoassert.assertions import parse_assertions
from geoassert.exporter import snapshot_record, result_record
from geoassert.isolated import DockerRunner, IsolationError
from geoassert.repair import (
    contract_record,
    diff,
    fields,
    feedback,
    fingerprint,
    freeze,
    results_of,
    select,
)
from meter import GateError
from .plan import IMAGE, MAX_ROUNDS, WORK, digest, ensure, pin, read

# Five simultaneous 2 GiB, two-CPU containers leave headroom for the host.
_CONTAINERS = BoundedSemaphore(5)
_STRIPES = [Lock() for _ in range(97)]


def sha(code):
    return sha256(code.encode()).hexdigest()


class Isolated(DockerRunner):
    """Durable per-attempt RPC journal so a restart reproduces identical feedback."""

    def __init__(self, slot, root=WORK):
        super().__init__(IMAGE)
        self.root = root / "visible-rpc"
        self.slot = slot
        self.step = 0

    def _rpc(self, request, cancel=None):
        ensure(
            self.image == IMAGE and request["mode"] in {"execute", "verify"},
            "invalid sandbox",
        )
        key = digest([IMAGE, request])
        folder = self.root / (self.slot.name if self.step else "initial")
        path = folder / f"{self.step}-{key}.json"
        with _STRIPES[int(key[:6], 16) % len(_STRIPES)]:
            if path.exists():
                record = read(path)
                ensure(
                    record["request"] == key
                    and record["result"] == digest(record["data"]),
                    "measurement receipt changed",
                )
                return record["data"]
            with _CONTAINERS:
                value = super()._rpc(request, cancel)
            if value.get("kind") in {"infrastructure", "cancelled"}:
                raise IsolationError("isolated measurement unavailable")
            pin(path, dict(request=key, result=digest(value), data=value))
            return value


def revise(code, revision):
    parsed = []
    for item in revision:
        (check,) = parse_assertions(item["assertion"])
        parsed.append(replace(check, id=item["id"]))
    return freeze(code, parsed)


def change_log(original, contract):
    before, after = ({c["id"]: c for c in group} for group in (original, contract))
    result = []
    for cid in sorted(before.keys() | after.keys()):
        old, new = before.get(cid), after.get(cid)
        if old == new:
            continue
        if not new:
            flags = ["deleted"]
        elif not old:
            flags = ["added"]
        else:
            flags = []
            if old["required"] and not new["required"]:
                flags.append("made_optional")
            if old["anchor"] != new["anchor"] or old["scope"] != new["scope"]:
                flags.append("scope_changed")
            if old["relative"] != new["relative"]:
                flags.append("tolerance_mode")
            elif (old["tolerance"] or 0) < (new["tolerance"] or 0):
                flags.append("relaxed")
            elif (old["tolerance"] or 0) > (new["tolerance"] or 0):
                flags.append("tightened")
            if (
                old["expected"] != new["expected"]
                or old["raw"].split(" tol=")[0] != new["raw"].split(" tol=")[0]
            ):
                flags.append("value_changed")
            if not flags:
                flags.append("rephrased")
        result.append(dict(id=cid, flags=flags))
    return result


def measure(runner, code, checks, i):
    report = runner(code, checks, timeout=45, remap=i > 0)
    terminal = snapshot_record(report.terminal, None, "terminal", terminal=True)
    steps = [snapshot_record(s, None, "step") for s in report.snapshots]
    mapping = {s["index"]: s for s in steps}
    end, missing = [], []
    for res in report.results:
        obj = result_record(res)
        if res.assertion.scope is None:
            end.append(obj)
        elif res.step and res.step.index in mapping:
            mapping[res.step.index]["assertions"].append(obj)
        else:
            missing.append(obj)
    row = dict(
        steps=steps,
        terminal=terminal,
        final_assertions=end,
        unmapped_assertions=missing,
        verdict=report.verdict.value,
    )
    if report.infrastructure_error:
        row["infrastructure_error"] = "incomplete isolated verification"
        row["verdict"] = "UNVERIFIED"
    row.update(fields(row, contract_record(checks)))
    return row


def reason_for(row, contract, baseline, previous, previous_contract, arm):
    expected = {x["id"] for x in baseline if x["required"]}
    active = {x["id"] for x in contract if x["required"]}
    lost = expected - active
    if lost or not active:
        row["verdict"] = "UNVERIFIED"
        return "ineligible", "Missing required check IDs."
    if row.get("infrastructure_error") and not previous:
        raise IsolationError("R0 measurement unavailable")
    if row["verdict"] == "PASS":
        ensure(
            row["terminal"]["valid_output"]
            and row["coverage"]["passed"] == len(active)
            and all(
                r["status"] == "pass"
                for r in results_of(row)
                if r["check_id"] in active
            ),
            "incomplete evidence",
        )
    if previous and arm == "E":
        return "accepted", "Keep the latest attempt, including regressions."
    return select(previous, row, previous_contract, contract)


def choose(task, slot, provider, runner):
    """Only the requirements, R0 and public contract enter the policy."""
    ensure(type(runner) is Isolated and runner.image == IMAGE, "unapproved runner")
    ensure(
        task["task_id"] == slot.task and sha(task["code"]) == task["r0_sha256"],
        "R0 mismatch",
    )
    arm = slot.arm
    initial = task["code"]
    frozen = freeze(initial, task["checks"])
    original = contract_record(frozen)
    rounds = []
    selected = None
    active = frozen
    seen = set()
    failure = None
    reason = "round_limit"
    started = time.monotonic()
    for i in range(MAX_ROUNDS + 1):
        runner.step = i
        parent = rounds[selected] if selected is not None else None
        proposal = None
        revision_error = False
        checks = active
        if i:
            context = (
                dict(
                    requirements=task["prompt"],
                    code=parent["code"],
                    execution_error=parent["terminal"]["error"],
                )
                if arm == "B"
                else feedback(
                    task["prompt"], parent, contract_record(active), arm == "D"
                )
            )
            try:
                proposal = provider.propose(context)
            except GateError as exc:
                failure = reason = str(exc)
                if arm == "E":
                    selected = None
                break
            ensure(proposal.source == "model", "unexpected proposal source")
            code = proposal.code
            if arm == "D" and proposal.revised is not None:
                try:
                    checks = revise(code, proposal.revised)
                except (ValueError, TypeError, KeyError, OverflowError):
                    revision_error = True
                    checks = ()
        else:
            code = initial
        contract = contract_record(checks)
        row = dict(
            round_index=i,
            parent_round=selected,
            code=code,
            sha256=sha(code),
            patch=diff(parent["code"], code, selected, i) if parent else "",
            rationale=proposal.rationale if proposal else None,
            source="model" if i else "constructed",
            contract=contract,
            edits=change_log(original, contract),
            revision_error=revision_error,
        )
        if arm in "AB":
            if arm == "B":
                terminal = runner.terminal(code, timeout=45)
                row["terminal"] = terminal
                row["verdict"] = "EXEC_ERROR" if terminal["kind"] else "EXECUTED"
            else:
                row.update(terminal=None, verdict="INITIAL")
            row.update(
                decision="accepted" if i else "initial",
                decision_reason="Deliver the program without geometric selection.",
                coverage=None,
                baseline_coverage=None,
            )
        else:
            row.update(measure(runner, code, checks, i))
            row["baseline_coverage"] = (
                row["coverage"]
                if contract == original
                else measure(runner, code, frozen, i)["coverage"]
            )
            decision, why = reason_for(
                row, contract, original, parent, contract_record(active), arm
            )
            row.update(decision=decision, decision_reason=why)
        if row["decision"] in ("accepted", "initial"):
            selected = i
            active = checks
        ensure(selected is not None, "no retained round")
        row["retained_round"] = selected
        rounds.append(row)
        if arm == "A":
            reason = "initial"
            break
        if arm == "B":
            if row["terminal"]["kind"] in (None, "invalid_output"):
                reason = "no_exception"
                break
            continue
        if rounds[selected]["verdict"] == "PASS":
            reason = "verified"
            break
        key = (fingerprint(code), digest(contract))
        if key in seen and (row["decision"] != "accepted" or arm == "E"):
            reason = "stagnated"
            break
        seen.add(key)
    return dict(
        **slot.record(),
        r0_sha256=sha(initial),
        rounds=rounds,
        selected_round=selected,
        selected_hash=rounds[selected]["sha256"] if selected is not None else None,
        reason=reason,
        failure=failure,
        requests=provider.request_ids,
        elapsed_ms=round((time.monotonic() - started) * 1000),
    )
