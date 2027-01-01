"""Interface-only sequential requirement changes. Never included in evaluation."""

from meter import GateError
from providers import metered, payload
from geoassert.exporter import write_json
from geoassert.repair import contract_record, freeze
from geoassert.isolated import DockerRunner

BASE = "Create a regular hexagonal prism using cq.Workplane('XY').polygon(6, 36).extrude(7). Base Z=0. Center it at X=0, Y=0."
REQUIREMENTS = [
    BASE + " Leave it solid.",
    BASE + " Add one centered circular through hole, diameter 6 mm.",
    BASE + " Revise the centered circular through hole to diameter 9 mm.",
]
CHECKS = [
    "@assert final through_holes=0\n@assert final solid_count=1\n@assert final volume=5892.43685 tol=1%",
    "@assert final through_holes=1\n@assert final clear=(0,0,0,0,0,7,2.98)\n@assert final volume=5694.5 tol=1%",
    "@assert final through_holes=1\n@assert final clear=(0,0,0,0,0,7,4.48)\n@assert final volume=5447.0 tol=1%",
]


def exercise(model, ledger, resolve, runner, work, *, series="interface-v1"):
    assert isinstance(runner, DockerRunner)
    path = work / (series + "-" + model + ".json")
    records = []
    prior = None
    for i, (prompt, checks) in enumerate(zip(REQUIREMENTS, CHECKS)):
        uid = f"interface/{series}/{model}/change{i}"
        req = {"requirements": prompt}
        if prior:
            before = runner(prior, checks)
            req.update(
                code=prior,
                contract=contract_record(freeze(prior, checks)),
                error=before.terminal.error,
                discrepancies=[
                    dict(id=r.assertion.id, detail=r.detail)
                    for r in before.results
                    if r.passed is not True
                ],
            )
        try:
            patch = metered(
                ledger, uid, 1, payload(model, req, phase=1, limit=4096), resolve
            )
        except GateError as e:
            print(model, i, "STOP", str(e), flush=True)
            return False
        result = runner(patch.code, checks)
        prior = patch.code
        records.append(
            dict(
                request_id=uid,
                program=patch.code,
                checks=checks,
                verdict=result.verdict.value,
                evidence=result.to_dict(),
                usage=patch.usage,
            )
        )
        write_json(path, records)
        print(model, i, result.verdict.value, result.counts(), patch.usage, flush=True)
        if result.infrastructure_error:
            return False
    return len(records) == 3 and all(r["verdict"] == "PASS" for r in records)
