import pytest
from geoassert import split_steps, check
from geoassert.splitter import TERMINAL_OPS


def test_helper_and_unicode_offsets():
    code = """import cadquery as cq
零件 = cq.Workplane().box(8,6,8).translate((1,0,0))
def helper(d):
    return d / 2
result = 零件.faces(">Z").workplane().circle(helper(2)).cutThruAll().edges("|Z").fillet(0.2)
"""
    steps = split_steps(code)
    assert [s.label for s in steps] == ["box", "translate", "cutThruAll", "fillet"]
    assert len(TERMINAL_OPS) == 28
    for s in steps:
        line = code.splitlines()[s.start_line - 1].encode()
        assert line[s.col_offset : s.end_col_offset].decode() == s.source_slice
        assert s.source_slice.startswith(s.label + "(")
    assert check(code, "@assert final through_holes=1", in_process=True).ok


@pytest.mark.parametrize(
    "chain",
    [
        'rect(10,20).extrude(2).faces(">Z").workplane().rarray(3,3,2,2).hole(1)',
        "slot2D(12,4).extrude(2)",
        "sketch().rect(12,4).finalize().extrude(2)",
        'rect(10,10).extrude(3).faces(">Z").workplane().polarArray(3,0,360,4).hole(1)',
    ],
)
def test_sketch_setup_and_selectors(chain):
    code = "result=cq.Workplane()." + chain
    report = check(code, "@assert final is_valid=true", in_process=True)
    assert report.ok, report.render()
    assert all(
        s.props and s.step.label in {"extrude", "hole"} for s in report.snapshots
    )


def test_terminal_body_can_differ():
    code = "result=cq.Workplane().box(3,4,5)\nresult = cq.Solid.makeBox(8,9,10)"
    r = check(
        code,
        "@assert step=1 bbox=(3,4,5)\n@assert final bbox=(8,9,10)",
        in_process=True,
    )
    assert r.ok and r.terminal.props.volume != r.snapshots[0].props.volume
