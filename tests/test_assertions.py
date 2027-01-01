from dataclasses import replace

import pytest
from geoassert import check, parse_assertions

BOX = "result=cq.Workplane().box(10,12,8)"


@pytest.mark.parametrize(
    "tail,verdict",
    [
        ("", "PASS"),
        ("\nraise ValueError('tail')", "EXEC_ERROR"),
        ("\nresult=None", "FAIL"),
        ("\nresult=cq.Workplane()", "FAIL"),
        ("\nresult=result.faces('>Z')", "FAIL"),
        ("\nresult=result.faces('>Z').workplane()", "FAIL"),
        ("\ndel result", "FAIL"),
        ("\nresult=cq.Compound.makeCompound([])", "FAIL"),
    ],
)
def test_strict_terminal(tail, verdict):
    r = check(BOX + tail, "@assert final is_valid=true", in_process=True)
    assert r.verdict == verdict and r.ok == (verdict == "PASS")
    assert r.snapshots[0].props
    if verdict != "PASS":
        assert r.results[0].passed is None


@pytest.mark.parametrize(
    "checks",
    [
        "",
        "@assert",
        "@assert step=9 is_valid=true",
        "@assert bad=1",
        "@assert volume=nan",
        "@assert volume=3 tol=-2",
        "@assert final bbox.x.__class__ == 2",
    ],
)
def test_no_vacuous_pass(checks):
    r = check(BOX, checks, in_process=True)
    assert r.verdict == "UNVERIFIED" and r.counts() == (0, 0, int(bool(checks)))


def test_optional_checks_and_precedence():
    a, b = parse_assertions("@assert volume=1\n@assert step=7 volume=4")
    assert check(BOX, [a, b], in_process=True).verdict == "FAIL"
    assert (
        check(BOX, [replace(a, required=False)], in_process=True).verdict
        == "UNVERIFIED"
    )
    assert check(
        BOX,
        [replace(a, required=False), *parse_assertions("@assert solid_count=1")],
        in_process=True,
    ).ok


def test_cut_that_misses_material():
    code = BOX + '.faces(">Z").workplane().circle(2).'
    checks = """@assert step=2 delta_volume=decrease
@assert final through_holes=1
@assert final clear=(0,0,-4,0,0,8,1.9)
@assert final bbox=(10,12,8)"""
    bad = check(code + "cutBlind(2)", checks, in_process=True)
    good = check(code + "cutThruAll()", checks, in_process=True)
    assert bad.counts() == (1, 3, 0) and good.ok
    assert bad.results[2].measured > 85
    assert good.results[2].measured == pytest.approx(0)


@pytest.mark.parametrize("offset,count", [(10, 1), (11, 2)])
def test_connectivity(offset, count):
    r = check(
        BOX
        + f"\nresult=result.add(cq.Workplane().box(10,12,8).translate(({offset},0,0)))",
        f"@assert solid_count=2\n@assert connected_components={count}",
        in_process=True,
    )
    assert r.ok, r.render()


def test_new_measurements_and_relations():
    r = check(
        BOX,
        """@assert bbox_min=(-5,-6,-4)
@assert bbox_max=(5,6,4)
@assert center=(0,0,0) tol=0.00001
@assert planar_faces=6
@assert cylindrical_faces=0
@assert aspect_ratio=1.5
@assert is_watertight=true
@assert abs(volume - 960) < 0.01 and max(bbox.x, bbox.y) == 12""",
        in_process=True,
    )
    assert r.ok and r.counts() == (8, 0, 0), r.render()
