"""Pre-collection controls for representation invariance and terminal selection."""

from .plan import HERE, WORK, IMAGE, ensure, read, pin, digest
from geoassert.isolated import DockerRunner
from scoring.isolated_score import score


def controls():
    key = read(HERE / "rubrics.json")["M01"]
    runner = DockerRunner(IMAGE)
    equivalent = """import cadquery as cq
result = cq.Workplane('XY').rect(64,38).extrude(8)
result = result.faces('>Z').workplane().center(12,0).circle(9).extrude(15)
result = result.faces('>Z').workplane(centerOption='CenterOfMass').hole(8)
"""
    empty = key["reference"] + "result = cq.Workplane()\n"
    broken = key["reference"] + "raise ValueError('last operation failed')\n"
    evidence = {}
    for name, code in [
        ("alternate_primitives", equivalent),
        ("invalid_output", empty),
        ("no_prefix_fallback", broken),
    ]:
        path = WORK / "controls" / (name + "-" + digest([IMAGE, key, code]) + ".json")
        if path.exists():
            record = read(path)
        else:
            record = score(runner, code, key)
            print(name, record["outcome"], record["reason"], flush=True)
            ensure(
                record["outcome"]
                == ("correct" if name == "alternate_primitives" else "incorrect"),
                "terminal control",
            )
            pin(path, record)
        evidence[name] = record
    pin(WORK / "control-acceptance.json", evidence)


if __name__ == "__main__":
    controls()
