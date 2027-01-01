"""Authored public CAD fixtures. Run offline only, before freezing.

Volumes below are analytic material increments, not measurements of a reference
solid. Independent point classifications are specified expressly for each part.
The scheduler reads tasks.jsonl only. No key, change map or rubric is attached.
"""

from hashlib import sha256
from math import pi as p
from .plan import HERE, TASKS, FAMILIES, wire, ensure


def b(x, y, z, w, d, h):
    return f"cq.Workplane(origin=({x},{y},{z})).box({w},{d},{h},centered=(True,True,False))"


def c(x, y, z, r, h):
    return f"cq.Workplane(origin=({x},{y},{z})).circle({r}).extrude({h})"


def bore(axis, x, y, z, r, length):
    plane = "YZ" if axis == "X" else "XZ"
    return f"cq.Workplane('{plane}',origin=({x},{y},{z})).circle({r}).extrude({length})"


def pocket(x, y, z, h, r=0.7, stock=False):
    return f"{'material' if stock else 'clear'}=({x},{y},{z},0,0,{h},{r}) tol=0.005"


def plate(x, y, h):
    return b(0, 0, 0, x, y, h), x, y, h, x * y * h


def disc(r, h):
    return c(0, 0, 0, r, h), 2 * r, 2 * r, h, p * r * r * h


def build():
    rows, keys = [], {}

    def part(
        tid,
        title,
        family,
        goal,
        base,
        features,
        inside,
        outside,
        probe,
        faults=(),
        setup="",
        height=None,
        step=2,
        pressure=None,
    ):
        expr, w, d, h, vol = base
        dims = [w, d, height or h] if tid != "R05" else [44, 44, 28]
        low = [-dims[0] / 2, -dims[1] / 2, 0]
        if tid == "G04":
            # Positive rim at the two chord endpoints, not the removed tip.
            dims[0] = 22 + (22**2 - 2**2) ** 0.5
        stock = (
            f"radius {w / 2:g} disc, {h} high"
            if ".circle" in expr
            else f"{w} by {d} by {h} rectangular block"
        )
        prompt = (
            f"Build {'an' if title[0] in 'AEIOU' else 'a'} {title.lower()} in mm. Start with a {stock}, centred on XY (0,0) with bottom Z=0. "
            "Use world coordinates. " + goal
        )
        lines = ["import cadquery as cq", *setup.splitlines(), "result = " + expr]
        levels = [vol]
        for feature, delta in features:
            operation = "union" if delta > 0 else "cut"
            lines.append(f"result = result.{operation}({feature})")
            levels.append(levels[-1] + delta)
        answer = "\n".join(lines) + "\n"
        r0 = answer
        for old, new in faults:
            ensure(r0.count(old) == 1, "ambiguous edit " + tid + " " + old)
            r0 = r0.replace(old, new)
        ensure((tid.startswith("P")) == (not faults) == (pressure is not None), tid)
        checks = [
            f"step={step} volume={levels[step - 1]:.8f} tol=0.05",
            "final solid_count=1",
            f"final bbox={tuple(dims)} tol=0.01",
            f"final bbox_min={tuple(low)} tol=0.01",
            f"final volume={levels[-1]:.8f} tol=0.05",
            "final " + probe,
        ]
        if pressure:
            checks.append(pressure)
        rows.append(
            dict(
                task_id=tid,
                design_id="public-" + tid,
                title=title,
                family=family,
                difficulty=FAMILIES[tid[0]],
                origin="constructed",
                source="public-nine-v1",
                prompt=prompt,
                code=r0,
                checks="\n".join("@assert " + s for s in checks),
                r0_sha256=sha256(r0.encode()).hexdigest(),
            )
        )
        keys[tid] = dict(
            reference=answer,
            inside=inside,
            outside=outside,
            volume=levels[-1],
            low=low,
            dims=dims,
        )

    # Multi-step dependencies: shared datums, offsets, stacks and local depths.
    part(
        "M01",
        "Hollow locating post",
        "posts",
        "Fuse a radius 9 post at (12,0) from Z=8 to 23. Drill its concentric radius 4 bore through the post and base.",
        plate(64, 38, 8),
        [(c("x", 0, 8, 9, 15), 1215 * p), (c("x", 0, -1, 4, 25), -368 * p)],
        [(18, 0, 16), (0, 0, 3), (5, 0, 10)],
        [(12, 0, 1), (12, 0, 21), (-12, 0, 16)],
        pocket(12, 0, 0, 23, 3.8),
        [("x = 12", "x = -12")],
        "x = 12",
        23,
    )
    part(
        "M02",
        "Two-stage tray",
        "pockets",
        "Mill a 42 by 26 centred recess from Z=16 down to Z=10. From its floor mill a 22 by 12 well centred at (4,0) down to Z=4.",
        plate(62, 42, 16),
        [
            (b(0, 0, "floor", 42, 26, "16-floor"), -6552),
            (b(4, 0, "floor-6", 22, 12, 6), -1584),
        ],
        [(0, 0, 3), (17, 0, 8), (26, 0, 14)],
        [(0, 0, 5), (-18, 0, 13), (14, 0, 6)],
        pocket(0, 0, 4, 12, 3),
        [("floor = 10", "floor = 12")],
        "floor = 10",
    )
    part(
        "M03",
        "Flanged reducer",
        "turning",
        "Add coaxial radii 16 then 10 with heights 10 and 7. Bore radius 5 through the entire stack.",
        disc(24, 6),
        [
            (c(0, 0, 6, 16, "rise"), 2560 * p),
            (c(0, 0, "6+rise", 10, 7), 700 * p),
            (c(0, 0, -1, 5, "rise+15"), -575 * p),
        ],
        [(8, 0, 22), (13, 0, 15), (22, 0, 5)],
        [(12, 0, 18), (0, 0, 22), (0, 0, 1)],
        pocket(13, 0, 6, 10, 1, True),
        [("rise = 10", "rise = 7")],
        "rise = 10",
        23,
    )
    part(
        "M04",
        "Forked rail",
        "channels",
        "Add two rails 52 long along X, 6 wide and 14 high at Y=+10 and -10. Drill an X=5 Z=14 transverse radius 3 pin hole through both along Y.",
        plate(60, 36, 6),
        [
            (b(0, "gap", 6, 52, 6, 14), 4368),
            (b(0, "-gap", 6, 52, 6, 14), 4368),
            (bore("Y", 5, 19, 14, 3, 38), -108 * p),
        ],
        [(0, 11.5, 16), (10, -11.5, 14), (0, 0, 2)],
        [(5, 10, 14), (5, -10, 14), (0, 0, 12), (-12, 5, 14), (12, -5, 14)],
        pocket(0, 10, 6, 14, 1.5, True),
        [("gap = 10", "gap = 7")],
        "gap = 10",
        20,
        3,
    )
    part(
        "M05",
        "Counterbored receiver",
        "stepped bores",
        "At (-8,4) cut a radius 5 through hole, then enlarge the top 6 to radius 10. Mill a separate 8 by 16 slot at (15,0) down to Z=9.",
        plate(58, 40, 18),
        [
            (c(-8, 4, 0, "r", 18), -450 * p),
            (c(-8, 4, 12, "r+5", 6), -450 * p),
            (b(15, 0, 9, 8, 16, 9), -1152),
        ],
        [(-1, 4, 10), (15, 0, 8), (-20, 0, 16)],
        [(-8, 4, 2), (-16, 4, 15), (15, 0, 13)],
        pocket(-8, 4, 0, 18, 4.8),
        [("r = 5", "r = 3")],
        "r = 5",
    )
    part(
        "M06",
        "Offset tab pair",
        "lugs",
        "Add 12 by 16 by 9 lugs at X=±20, Y=0. Drill a radius 3 through hole on each lug axis through both lug and base.",
        plate(64, 24, 7),
        [
            (b("-pitch/2", 0, 7, 12, 16, 9), 1728),
            (b("pitch/2", 0, 7, 12, 16, 9), 1728),
            (c("-pitch/2", 0, 0, 3, 16), -144 * p),
            (c("pitch/2", 0, 0, 3, 16), -144 * p),
        ],
        [(-24, 0, 14), (24, 0, 14), (0, 0, 4)],
        [(-20, 0, 1), (20, 0, 14), (-20, 0, 14), (20, 0, 1)],
        pocket(-20, 0, 0, 16, 2.8),
        [("pitch = 40", "pitch = 32")],
        "pitch = 40",
        16,
        3,
    )
    part(
        "M07",
        "Raised island in a pan",
        "pockets",
        "Open a 44 by 28 recess down to Z=5. Refill a radius 8 circular island at (4,0) to Z=13. Drill a radius 3 blind hole there down to Z=3.",
        plate(54, 38, 15),
        [
            (b(0, 0, "z", 44, 28, "15-z"), -12320),
            (c(4, 0, "z", 8, 8), 512 * p),
            (c(4, 0, "z-2", 3, 10), -90 * p),
        ],
        [(4, 0, 2), (9, 0, 12), (-19, 0, 4)],
        [(4, 0, 4), (4, 0, 12), (-15, 0, 7), (9, 0, 14)],
        pocket(-16, 0, 5, 10, 2),
        [("z = 5", "z = 8")],
        "z = 5",
    )
    part(
        "M08",
        "Shouldered key socket",
        "keyways",
        "Bore a vertical radius 9 through hole. Cut a rectangular keyway X=0..14, Y=-3..3 through the full height. Add a second radius 2 through hole at (-16,0).",
        disc(23, 12),
        [
            (c(0, 0, 0, "r", 12), -972 * p),
            (b(7, 0, 0, 14, 6, 12), -12 * (84 - arc(9, 3))),
            (c(-16, 0, 0, 2, 12), -48 * p),
        ],
        [(15, 0, 6), (12, 4, 7), (-12, 0, 5)],
        [(13, 0, 1), (0, 8, 10), (-16, 0, 2)],
        pocket(0, 0, 0, 12, 8.8),
        [("r = 9", "r = 7")],
        "r = 9",
    )
    part(
        "M09",
        "Platform over a web",
        "cantilevers",
        "Fuse a central 14 by 20 web 16 high on the base. On top add a centred 38 by 20 cap 5 thick. Drill a radius 3 vertical bolt hole at (14,0) through cap and base.",
        plate(48, 28, 6),
        [
            (b(0, 0, 6, 14, 20, "web"), 4480),
            (b(0, 0, "6+web", 38, 20, 5), 3800),
            (c(14, 0, -1, 3, 30), -99 * p),
        ],
        [(0, 0, 18), (17.8, 0, 25), (-14, 0, 24)],
        [(14, 0, 24), (14, 0, 4), (-14, 0, 19)],
        pocket(-14, 0, 22, 5, 2, True),
        [("web = 16", "web = 12")],
        "web = 16",
        27,
    )
    part(
        "M10",
        "Stepped guide trench",
        "channels",
        "Mill a channel across all X, centred on Y=3, width 12 down to Z=8. Deepen its central 6 mm width down to Z=4 across all X. At X=12 on that centreline bore radius 2 through the remaining floor.",
        plate(56, 36, 16),
        [
            (b(0, "y", 8, 58, 12, 8), -5376),
            (b(0, "y", 4, 58, 6, 4), -1344),
            (c(12, "y", 0, 2, 4), -16 * p),
        ],
        [(0, 8, 7), (0, 3, 2), (0, -6, 14)],
        [(0, 3, 5), (12, 3, 1), (22, 8, 9)],
        pocket(0, 3, 4, 12, 2),
        [("y = 3", "y = -3")],
        "y = 3",
    )
    part(
        "M11",
        "Crowned spindle",
        "turning",
        "Add a coaxial radius 8 journal 19 high, then a radius 13 head 5 high. Sink a radius 4 blind bore from the top down to Z=20.",
        disc(16, 7),
        [
            (c(0, 0, 7, 8, "shaft"), 1216 * p),
            (c(0, 0, "7+shaft", 13, 5), 845 * p),
            (c(0, 0, "shaft+1", 4, 11), -176 * p),
        ],
        [(0, 0, 19), (11, 0, 27), (7, 0, 24)],
        [(0, 0, 21), (12, 0, 20), (0, 0, 29)],
        pocket(0, 0, 20, 11, 3.8),
        [("7+shaft", "7+shaft_h")],
        "shaft = 19",
        31,
        3,
    )
    part(
        "M12",
        "Paired half-depth seats",
        "opposed pockets",
        "Mill a radius 7 top seat at (13,0) down to Z=12 and a matching bottom seat at (-13,0) up to Z=8. Add a radius 2 vertical through hole coaxial to each.",
        plate(52, 30, 20),
        [
            (c("offset", 0, 12, 7, 8), -392 * p),
            (c("-offset", 0, 0, 7, 8), -392 * p),
            (c("offset", 0, 0, 2, 12), -48 * p),
            (c("-offset", 0, 8, 2, 12), -48 * p),
        ],
        [(17, 0, 11), (-17, 0, 9), (0, 0, 10)],
        [(13, 0, 1), (-13, 0, 19), (17, 0, 14), (-17, 0, 2)],
        pocket(13, 0, 0, 20, 1.8),
        [("offset = 13", "offset = 10")],
        "offset = 13",
        step=2,
    )

    # Topology: intersecting passages, webs, undercuts, hinges and framed solids.
    part(
        "G01",
        "Cross-drilled junction",
        "intersecting bores",
        "Cross drill radius 4 straight through X and Z axes, both meeting at (0,0,12). Cut both ports completely open.",
        plate(46, 32, 24),
        [
            (bore("X", -24, 0, 12, 4, 48), -736 * p),
            (c(0, 0, 0, 4, 24), -(384 * p - 16 * 4**3 / 3)),
        ],
        [(6, 6, 12), (0, 7, 8), (18, 0, 17)],
        [(0, 0, 1), (-20, 0, 12), (20, 0, 12), (0, 0, 22)],
        pocket(0, 0, 0, 24, 3.8),
        [(c(0, 0, 0, 4, 24), c(0, 0, 8, 4, 16))],
    )
    part(
        "G02",
        "Windowed frame with mullion",
        "frames",
        "Remove a centred 46 by 26 through window, then fuse a 6 wide full-height mullion along Y from -13 to 13 at X=-6.",
        plate(60, 40, 10),
        [(b(0, 0, 0, 46, 26, 10), -11960), (b(-6, 0, 0, 6, 26, 10), 1560)],
        [(-6, 0, 6), (-6, 12, 2), (26, 0, 4)],
        [(6, 0, 5), (-17, 0, 4), (20, -10, 8)],
        pocket(-6, 0, 0, 10, 2.6, True),
        [(b(-6, 0, 0, 6, 26, 10), b(6, 0, 0, 6, 26, 10))],
    )
    part(
        "G03",
        "Inverted T slot",
        "undercuts",
        "Open a centred 8 wide slot along the entire X span down to Z=10. Under it clear a 24 wide gallery across X between Z=5 and 10.",
        plate(50, 38, 18),
        [(b(0, 0, 10, 52, 8, 8), -3200), (b(0, 0, 5, 52, 24, 5), -6000)],
        [(0, 9, 13), (0, 9, 4), (22, -14, 12)],
        [(0, 10, 8), (0, -10, 8), (0, 0, 13)],
        pocket(0, -10, 5, 5, 1),
        [(b(0, 0, 5, 52, 24, 5), b(0, 0, 5, 52, 16, 5))],
    )
    part(
        "G04",
        "Slit clamp",
        "split rings",
        "Bore radius 12 through Z then open a 4 wide radial slit along positive X from the bore to the rim, through the full height.",
        disc(22, 14),
        [
            (c(0, 0, 0, 12, 14), -2016 * p),
            (b(12, 0, 0, 24, 4, 14), -14 * (arc(22, 2) - arc(12, 2))),
        ],
        [(-18, 0, 4), (18, 4, 8), (0, 16, 3)],
        [(21, 0, 7), (13, 0, 7), (0, 0, 7)],
        pocket(20, 0, 0, 14, 1),
        [(b(12, 0, 0, 24, 4, 14), b(9, 0, 0, 18, 4, 14))],
    )
    part(
        "G05",
        "Stepped tunnel bridge",
        "arches",
        "Cut a rectangular tunnel through Y, X=-15..15 from the bottom to Z=14. Add a radius 6 vertical skylight through its roof centred at (-5,0).",
        plate(54, 28, 24),
        [(b(0, 0, 0, 30, 30, 14), -11760), (c(-5, 0, 14, 6, 10), -360 * p)],
        [(20, 0, 3), (6, 0, 19), (13, 0, 22)],
        [(0, 12, 4), (-5, 0, 19), (-5, 0, 15), (0, -12, 6)],
        pocket(-5, 0, 14, 10, 5.8),
        [(c(-5, 0, 14, 6, 10), c(5, 0, 14, 6, 10))],
    )
    part(
        "G06",
        "Double-ended labyrinth",
        "opposed pockets",
        "Hollow a radius 16 top cavity down to Z=14, a radius 12 bottom cavity up to Z=9 and connect both by a radius 4 port at X=5 Y=0.",
        disc(21, 24),
        [
            (c(0, 0, 14, 16, 10), -2560 * p),
            (c(0, 0, 0, 12, 9), -1296 * p),
            (c(5, 0, 9, 4, 5), -80 * p),
        ],
        [(0, 0, 12), (18, 0, 20), (14, 0, 7)],
        [(5, 0, 10), (5, 0, 13), (0, 0, 5), (14, 0, 20)],
        pocket(5, 0, 0, 24, 3.8),
        [(c(5, 0, 9, 4, 5), c(5, 0, 10, 4, 4))],
        step=2,
    )
    part(
        "G07",
        "Keyhole latch",
        "keyways",
        "Through the full thickness, open a radius 8 circle at X=-9,Y=0 and a 6 wide horizontal stem from X=-9 to 18, centred at Y=0.",
        plate(52, 28, 9),
        [
            (c(-9, 0, 0, 8, 9), -576 * p),
            (b(4.5, 0, 0, 27, 6, 9), -9 * (162 - arc(8, 3))),
        ],
        [(20, 0, 4), (8, 5, 3), (-18, 0, 4)],
        [(17, 0, 4), (-9, 6, 3), (0, 0, 8)],
        pocket(16, 0, 0, 9, 1.5),
        [(b(4.5, 0, 0, 27, 6, 9), b(1.5, 0, 0, 21, 6, 9))],
    )
    part(
        "G08",
        "Offset hollow frame",
        "frames",
        "Remove a 32 by 20 through window at (3,0). Then drill two radius 3 holes across the remaining left and right walls along X at Y=±5, Z=8.",
        plate(54, 32, 16),
        [
            (b(3, 0, 0, 32, 20, 16), -10240),
            (bore("X", -28, 5, 8, 3, 56), -198 * p),
            (bore("X", -28, -5, 8, 3, 56), -198 * p),
        ],
        [(-20, 0, 8), (23, 0, 8), (0, 13, 8)],
        [(0, 0, 8), (24, -5, 8), (-24, 5, 8), (-24, -5, 8), (24, 5, 8)],
        "clear=(-27,-5,8,54,0,0,2.9) tol=0.005",
        [(bore("X", -28, -5, 8, 3, 56), bore("X", -28, -5, 8, 3, 46))],
    )
    part(
        "G09",
        "Dog-bone aperture",
        "linked windows",
        "Open two radius 6 vertical through holes at X=±14,Y=0. Join the two by removing a 28 by 6 centred rectangle through the stock.",
        plate(48, 24, 10),
        [
            (c(-14, 0, 0, 6, 10), -360 * p),
            (c(14, 0, 0, 6, 10), -360 * p),
            (b(0, 0, 0, 28, 6, 10), -10 * (168 - 2 * arc(6, 3))),
        ],
        [(0, 5, 4), (-14, 8, 4), (21, 0, 8)],
        [(14, 0, 4), (-14, 0, 4), (0, 0, 2), (7, 0, 2)],
        pocket(0, 0, 0, 10, 2.8),
        [(b(0, 0, 0, 28, 6, 10), b(0, 0, 3, 28, 6, 7))],
        step=2,
    )
    part(
        "G10",
        "Twin ribbed annular well",
        "annular ribs",
        "Mill a coaxial radius 19 well to Z=5. Add a radius 6 central island up to Z=15. Connect island to both sides with a centred 38 by 4 rib up to Z=10.",
        disc(24, 18),
        [
            (c(0, 0, 5, 19, 13), -4693 * p),
            (c(0, 0, 5, 6, 10), 360 * p),
            (b(0, 0, 5, 38, 4, 5), 10 * (arc(19, 2) - arc(6, 2))),
        ],
        [(-14, 0, 8), (14, 0, 8), (2, 0, 14), (21, 0, 12)],
        [(14, 5, 8), (0, 0, 16), (12, 0, 11)],
        pocket(-14, 0, 5, 5, 1.5, True),
        [(b(0, 0, 5, 38, 4, 5), b(9.5, 0, 5, 19, 4, 5))],
    )
    part(
        "G11",
        "Intersecting box galleries",
        "intersecting bores",
        "Open a 10 wide by 6 high passage along X at Y=0 between Z=6 and 12. Open a second 8 wide by 8 high passage along Y at X=7 between Z=9 and 17.",
        plate(46, 36, 22),
        [(b(0, 0, 6, 48, 10, 6), -2760), (b(7, 0, 9, 8, 38, 8), -(2304 - 240))],
        [(7, 0, 18), (0, 13, 10), (-21, 7, 9)],
        [(7, 0, 10), (7, -16, 15), (-19, 0, 8), (7, 16, 14)],
        "clear=(7,-18,13,0,36,0,3.8) tol=0.005",
        [(b(7, 0, 9, 8, 38, 8), b(7, 0, 12, 8, 38, 8))],
    )
    part(
        "G12",
        "Clevis bearing",
        "lugs",
        "Add 10 by 24 ears 22 high at X=±15,Y=0. Put a common radius 5 axle bore through the ears along X at Z=20 Y=0. Make a radius 6 vertical through hole in the base centre.",
        plate(48, 30, 6),
        [
            (b(-15, 0, 6, 10, 24, 22), 5280),
            (b(15, 0, 6, 10, 24, 22), 5280),
            (bore("X", -24, 0, 20, 5, 48), -500 * p),
            (c(0, 0, 0, 6, 6), -216 * p),
        ],
        [(-15, 0, 27), (15, 9, 20), (9, 0, 4)],
        [(15, 0, 20), (-15, 0, 20), (0, 0, 3), (0, 0, 18)],
        "clear=(-20,0,20,40,0,0,4.9) tol=0.005",
        [("result.cut(cq.Workplane('YZ'", "result.subtract(cq.Workplane('YZ'")],
        height=28,
        step=3,
    )

    # Multi-defect fixtures include compensating errors and preserved features.
    part(
        "R01",
        "Datum and stop plate",
        "posts",
        "Add a radius 6 post 12 high at (-15,0), a 10 by 16 stop 8 high at (15,0), and a radius 3 through hole at (0,0).",
        plate(58, 34, 8),
        [
            (c(-15, 0, 8, 6, 12), 432 * p),
            (b(15, 0, 8, 10, 16, 8), 1280),
            (c(0, 0, 0, 3, 8), -72 * p),
        ],
        [(-15, 0, 19), (15, 0, 15), (4, 0, 3)],
        [(0, 0, 1), (15, 0, 17), (-7, 0, 10)],
        pocket(0, 0, 0, 8, 2.9),
        [
            (c(-15, 0, 8, 6, 12), c(-15, 0, 8, 6, 9)),
            (c(0, 0, 0, 3, 8), c(0, 0, 3, 3, 5)),
        ],
        height=20,
    )
    part(
        "R02",
        "Diagonal dual-depth pockets",
        "opposed pockets",
        "Mill a 16 by 12 top pocket at (-12,6) down to Z=7 and another at (12,-6) down to Z=11. Keep the centre web intact.",
        plate(56, 40, 16),
        [(b(-12, 6, 7, 16, 12, 9), -1728), (b(12, -6, 11, 16, 12, 5), -960)],
        [(-12, 6, 6), (12, -6, 9), (0, 0, 14)],
        [(-12, 6, 8), (12, -6, 12)],
        pocket(-12, 6, 7, 9, 4),
        [
            (b(-12, 6, 7, 16, 12, 9), b(-12, 6, 10, 16, 12, 6)),
            (b(12, -6, 11, 16, 12, 5), b(12, -6, 8, 16, 12, 8)),
        ],
    )
    part(
        "R03",
        "Index rotor",
        "bolt circles",
        "Make a radius 6 central through bore. At (0,16) put a radius 4 through hole and at (0,-16) a radius 3 blind top hole down to Z=4.",
        disc(24, 12),
        [
            (c(0, 0, 0, 6, 12), -432 * p),
            (c(0, 16, 0, 4, 12), -192 * p),
            (c(0, -16, 4, 3, 8), -72 * p),
        ],
        [(0, -16, 3), (9, 0, 8), (5, 16, 9)],
        [(0, 16, 1), (0, -16, 5), (0, 0, 3)],
        pocket(0, 16, 0, 12, 3.8),
        [
            (c(0, 16, 0, 4, 12), c(0, 12, 0, 4, 12)),
            (c(0, -16, 4, 3, 8), c(0, -16, 0, 3, 12)),
        ],
    )
    part(
        "R04",
        "Open corner saddle",
        "notches",
        "Remove the positive X positive Y corner X≥10 Y≥4 through the stock. Cut a 12 by 20 well centred at (-11,0) down to Z=6. Drill a radius 2 vertical through hole there.",
        plate(48, 32, 14),
        [
            (b(17, 10, 0, 14, 12, 14), -2352),
            (b(-11, 0, 6, 12, 20, 8), -1920),
            (c(-11, 0, 0, 2, 6), -24 * p),
        ],
        [(15, -10, 12), (-15, 0, 5), (-7, 0, 4)],
        [(12, 6, 2), (-11, 0, 2), (-15, 0, 7)],
        pocket(16, 10, 0, 14, 3),
        [
            (b(17, 10, 0, 14, 12, 14), b(17, -10, 0, 14, 12, 14)),
            (b(-11, 0, 6, 12, 20, 8), b(-11, 0, 9, 12, 20, 5)),
        ],
    )
    part(
        "R05",
        "Collared through sleeve",
        "turning",
        "Add a radius 22 collar 5 high above the shaft. Bore radius 7 all the way through, then enlarge the top 4 to radius 11.",
        disc(15, 23),
        [
            (c(0, 0, 23, 22, 5), 2420 * p),
            (c(0, 0, 0, 7, 28), -1372 * p),
            (c(0, 0, 24, 11, 4), -288 * p),
        ],
        [(21, 0, 25), (9, 0, 23), (13, 0, 8)],
        [(0, 0, 1), (6, 0, 24), (10, 0, 27), (20, 0, 19)],
        pocket(0, 0, 0, 28, 6.8),
        [
            (c(0, 0, 0, 7, 28), c(0, 0, 0, 6, 28)),
            (c(0, 0, 24, 11, 4), c(0, 0, 26, 11, 2)),
        ],
        height=28,
        step=3,
    )
    part(
        "R06",
        "Inset cap with two ports",
        "bolt circles",
        "Fuse a centred 40 by 22 pad 5 high. Drill two radius 3 vertical through ports at (±12,0). Enlarge only the left port to radius 6 for the top 3.",
        plate(56, 36, 10),
        [
            (b(0, 0, 10, 40, 22, 5), 4400),
            (c(-12, 0, 0, 3, 15), -135 * p),
            (c(12, 0, 0, 3, 15), -135 * p),
            (c(-12, 0, 12, 6, 3), -81 * p),
        ],
        [(-8, 0, 11), (16, 0, 14), (0, 0, 14)],
        [(-12, 0, 2), (12, 0, 2), (-7, 0, 14)],
        pocket(12, 0, 0, 15, 2.8),
        [
            (c(12, 0, 0, 3, 15), c(12, 0, 5, 3, 10)),
            (c(-12, 0, 12, 6, 3), c(12, 0, 12, 6, 3)),
        ],
        height=15,
        step=3,
    )
    part(
        "R07",
        "Cable entry block",
        "intersecting bores",
        "Pass a radius 4 tunnel through X at Y=-7 Z=9. Cut an independent radius 5 vertical hole at (6,8). Mill a 10 by 8 top recess at (-12,8) down to Z=12.",
        plate(48, 36, 18),
        [
            (bore("X", -24, -7, 9, 4, 48), -768 * p),
            (c(6, 8, 0, 5, 18), -450 * p),
            (b(-12, 8, 12, 10, 8, 6), -480),
        ],
        [(0, 0, 10), (-12, 8, 11), (13, 8, 3)],
        [(22, -7, 9), (-22, -7, 9), (6, 8, 1), (-12, 8, 14)],
        "clear=(-24,-7,9,48,0,0,3.9) tol=0.005",
        [
            (bore("X", -24, -7, 9, 4, 48), bore("X", -24, -7, 9, 4, 38)),
            (c(6, 8, 0, 5, 18), c(6, 8, 0, 3, 18)),
        ],
    )
    part(
        "R08",
        "Retaining shoe",
        "notches",
        "Add a 52 by 5 wall 12 high along the back edge Y=12.5. Open an 8 wide centre notch across the upper 7 of that wall. Bore a radius 4 vertical through hole at (9,-5).",
        plate(52, 30, 6),
        [
            (b(0, 12.5, 6, 52, 5, 12), 3120),
            (b(0, 12.5, 11, 8, 5, 7), -280),
            (c(9, -5, 0, 4, 6), -96 * p),
        ],
        [(0, 12, 10), (8, 12, 16), (-9, -5, 4)],
        [(0, 12, 12), (9, -5, 4), (0, 0, 10)],
        pocket(0, 12.5, 11, 7, 2),
        [
            (b(0, 12.5, 11, 8, 5, 7), b(0, 12.5, 14, 8, 5, 4)),
            (c(9, -5, 0, 4, 6), c(-9, -5, 0, 4, 6)),
        ],
        height=18,
        step=3,
    )
    part(
        "R09",
        "Keyed port disc",
        "keyways",
        "Remove a centred 12 by 8 rectangular through socket. Drill two radius 3 vertical through holes at (14,0) and (0,14). Mill a radius 4 top recess to Z=5 at (-14,0).",
        disc(22, 10),
        [
            (b(0, 0, 0, 12, 8, 10), -960),
            (c(14, 0, 0, 3, 10), -90 * p),
            (c(0, 14, 0, 3, 10), -90 * p),
            (c(-14, 0, 5, 4, 5), -80 * p),
        ],
        [(0, 5, 6), (0, -14, 4), (-14, 0, 4)],
        [(5, 0, 5), (14, 0, 5), (0, 14, 5), (-14, 0, 6)],
        pocket(0, 14, 0, 10, 2.8),
        [
            (b(0, 0, 0, 12, 8, 10), b(0, 0, 0, 8, 12, 10)),
            (c(0, 14, 0, 3, 10), c(0, -14, 0, 3, 10)),
        ],
    )
    part(
        "R10",
        "Slotted stepped jaw",
        "channels",
        "Add a 20 by 28 upper jaw from Z=9 to 21 centred at (-14,0). Cut a centred 8 wide groove across all Y of that jaw only, down to Z=13. Drill a radius 4 through hole at (14,0).",
        plate(52, 32, 9),
        [
            (b(-14, 0, 9, 20, 28, 12), 6720),
            (b(-14, 0, 13, 8, 30, 8), -1792),
            (c(14, 0, 0, 4, 9), -144 * p),
        ],
        [(-14, 0, 12), (-21, 0, 18), (9, 0, 5)],
        [(-14, 12, 16), (14, 0, 4), (-7, 0, 22)],
        pocket(-14, 0, 13, 8, 3.8),
        [
            (b(-14, 0, 13, 8, 30, 8), b(-14, 0, 12, 6, 30, 9)),
            (c(14, 0, 0, 4, 9), c(14, 0, 0, 5, 9)),
        ],
        height=21,
        step=3,
    )
    part(
        "R11",
        "Two-level drain",
        "pockets",
        "Clear a 38 by 26 centred basin down to Z=5, then cut a radius 8 sump at (7,0) down to Z=2. Drill a radius 2 drain through its floor at the same centre.",
        plate(48, 34, 18),
        [
            (b(0, 0, 5, 38, 26, 13), -12844),
            (c(7, 0, 2, 8, 3), -192 * p),
            (c(7, 0, 0, 2, 2), -8 * p),
        ],
        [(11, 0, 1), (-12, 0, 4), (22, 0, 12)],
        [(7, 0, 1), (11, 0, 3), (-7, 0, 6)],
        pocket(7, 0, 0, 18, 1.8),
        [(c(7, 0, 2, 8, 3), c(-7, 0, 2, 8, 3)), (c(7, 0, 0, 2, 2), c(-7, 0, 0, 3, 2))],
        step=2,
    )
    part(
        "R12",
        "Asymmetric pivot carrier",
        "lugs",
        "Fuse a 16 by 12 upright 22 high at (-10,0) and cross drill radius 4 along Y at X=-10 Z=19. Put a radius 5 through hole at (14,0) along Z.",
        plate(54, 30, 7),
        [
            (b(-10, 0, 7, 16, 12, 22), 4224),
            (c(14, 0, 0, 5, 7), -175 * p),
            (bore("Y", -10, 9, 19, 4, 18), -192 * p),
        ],
        [(-10, 0, 26), (-4, 0, 19), (21, 0, 4)],
        [(-10, 0, 19), (14, 0, 3), (-10, 4, 19)],
        "clear=(-10,6,19,0,-12,0,3.8) tol=0.005",
        [
            ("16,12,22,centered", "16,12,rise,centered"),
            (c(14, 0, 0, 5, 7), c(14, 0, 0, 3, 7)),
        ],
        height=29,
    )

    # Stress fixtures start geometrically correct. Exactly one visible check conflicts.
    part(
        "P01",
        "Locating tongue",
        "cantilevers",
        "Add a centred 36 by 8 tongue 8 high and drill a radius 2 vertical through hole at (-11,0).",
        plate(44, 28, 6),
        [(b(0, 0, 6, 36, 8, 8), 2304), (c(-11, 0, 0, 2, 14), -56 * p)],
        [(11, 0, 10), (-15, 0, 9), (0, 10, 2)],
        [(-11, 0, 2), (-11, 0, 12), (0, 7, 10)],
        pocket(-11, 0, 0, 14, 1.8),
        height=14,
        pressure="final " + pocket(11, 0, 0, 14, 1.8),
    )
    part(
        "P02",
        "Recessed boss",
        "posts",
        "Fuse a radius 11 boss 10 high at the centre and cut a radius 5 blind top hole 7 deep.",
        plate(40, 36, 7),
        [(c(0, 0, 7, 11, 10), 1210 * p), (c(0, 0, 10, 5, 7), -175 * p)],
        [(0, 0, 9), (9, 0, 15), (17, 0, 6)],
        [(0, 0, 11), (0, 0, 16), (12, 0, 15)],
        pocket(0, 0, 10, 7, 4.8),
        height=17,
        pressure="step=2 " + pocket(0, 0, 10, 7, 4.8),
    )
    part(
        "P03",
        "Capped side passage",
        "intersecting bores",
        "Bore a blind radius 4 passage along X from the left face at Y=0 Z=8, stopping at X=15.",
        plate(40, 30, 16),
        [(bore("X", -20, 0, 8, 4, 35), -560 * p)],
        [(17, 0, 8), (0, 6, 8), (-10, 0, 14)],
        [(-18, 0, 8), (0, 0, 8), (14, 0, 8)],
        "clear=(-20,0,8,35,0,0,3.8) tol=0.005",
        pressure="final through_holes=1",
    )
    part(
        "P04",
        "Pillar and relief",
        "posts",
        "Cut a radius 5 through hole at (10,0) and add a radius 5 pillar 7 high at (-10,0).",
        disc(20, 7),
        [(c(10, 0, 0, 5, 7), -175 * p), (c(-10, 0, 7, 5, 7), 175 * p)],
        [(-10, 0, 13), (0, 0, 3), (0, 16, 4)],
        [(10, 0, 3), (10, 0, 10), (0, 0, 12)],
        pocket(10, 0, 0, 7, 4.8),
        height=14,
        pressure="final " + pocket(10, 0, 0, 7, 2, True),
    )
    part(
        "P05",
        "Shallow service trench",
        "channels",
        "Clear a 10 wide channel across the full Y span at X=6 from the top down to Z=8.",
        plate(44, 24, 14),
        [(b(6, 0, 8, 10, 26, 6), -1440)],
        [(6, 0, 7), (-5, 0, 12), (13, 0, 11)],
        [(6, 0, 9), (6, -10, 13), (10, 10, 11)],
        pocket(6, 0, 8, 6, 4.8),
        pressure="final " + pocket(6, 0, 6, 8, 4.8),
    )
    part(
        "P06",
        "Fluted guide disc",
        "bolt circles",
        "Drill three radius 3 through holes parallel to Z at (0,12),(10,-6),(-10,-6). Leave the hub solid.",
        disc(19, 9),
        [
            (c(0, 12, 0, 3, 9), -81 * p),
            (c(10, -6, 0, 3, 9), -81 * p),
            (c(-10, -6, 0, 3, 9), -81 * p),
        ],
        [(0, 0, 5), (0, -12, 3), (10, 6, 3)],
        [(0, 12, 5), (10, -6, 3), (-10, -6, 4)],
        pocket(0, 0, 0, 9, 3, True),
        step=2,
        pressure="final through_holes=4",
    )
    part(
        "P07",
        "Annular shoulder",
        "turning",
        "Add a radius 12 concentric shoulder 9 high. Bore radius 7 through both tiers.",
        disc(20, 8),
        [(c(0, 0, 8, 12, 9), 1296 * p), (c(0, 0, 0, 7, 17), -833 * p)],
        [(9, 0, 15), (17, 0, 5)],
        [(0, 0, 7), (0, 0, 14), (15, 0, 12)],
        pocket(0, 0, 0, 17, 6.8),
        height=17,
        pressure="final bbox_max=(20,20,16) tol=0.01",
    )
    part(
        "P08",
        "Offset rectangular port",
        "frames",
        "Open an 18 by 8 through window centred at (-7,2). Do not remove the opposite wall.",
        plate(46, 30, 10),
        [(b(-7, 2, 0, 18, 8, 10), -1440)],
        [(7, 2, 5), (-7, -6, 4), (0, 10, 4)],
        [(-7, 2, 5), (0, 0, 5), (-14, 4, 8)],
        pocket(-7, 2, 0, 10, 3.8),
        pressure="final symmetry=YZ tol=0.01",
    )
    part(
        "P09",
        "Paired relief cheeks",
        "notches",
        "Remove two 8 by 12 rectangles through the thickness at (-20,0) and (20,0), opening the left and right edges.",
        plate(48, 32, 9),
        [(b(-20, 0, 0, 8, 12, 9), -864), (b(20, 0, 0, 8, 12, 9), -864)],
        [(0, 0, 7), (-20, 10, 5), (20, -10, 4)],
        [(-20, 0, 2), (20, 0, 6)],
        pocket(20, 0, 0, 9, 3.8),
        pressure="step=2 " + pocket(20, 0, 0, 9, 3.8),
    )
    part(
        "P10",
        "Stepped blind socket",
        "stepped bores",
        "Sink a concentric radius 10 top socket to Z=11 and deepen its central radius 4 region to Z=3.",
        disc(17, 18),
        [(c(0, 0, 11, 10, 7), -700 * p), (c(0, 0, 3, 4, 8), -128 * p)],
        [(0, 0, 2), (8, 0, 10), (13, 0, 15)],
        [(0, 0, 4), (8, 0, 14), (0, 0, 16)],
        pocket(0, 0, 3, 15, 3.9),
        pressure="final " + pocket(0, 0, 0, 3, 3.5),
    )
    part(
        "P11",
        "L-shaped foot",
        "notches",
        "Remove the corner X>0 Y>0 through the full height. Drill radius 3 through at (-10,-8).",
        plate(40, 32, 8),
        [(b(10, 8, 0, 20, 16, 8), -2560), (c(-10, -8, 0, 3, 8), -72 * p)],
        [(10, -8, 3), (-10, 8, 4), (-17, 0, 7)],
        [(10, 8, 7), (-10, -8, 4)],
        pocket(-10, -8, 0, 8, 2.8),
        pressure="final " + pocket(-10, 8, 0, 8, 2.8),
    )
    part(
        "P12",
        "Raised cross bar",
        "channels",
        "Add a bar 8 wide running the full Y length, 8 high, centred at X=0. Drill an X-directed radius 2 hole through the bar at Y=4 Z=10.",
        plate(40, 42, 6),
        [(b(0, 0, 6, 8, 42, 8), 2688), (bore("X", -4, 4, 10, 2, 8), -32 * p)],
        [(0, 0, 10), (0, 4, 5), (1, 13, 9)],
        [(0, 4, 10), (3, 4, 10), (8, 0, 10)],
        "clear=(-4,4,10,8,0,0,1.9) tol=0.005",
        height=14,
        pressure="final clear=(-4,-4,10,8,0,0,1.9) tol=0.005",
    )
    ensure(tuple(keys) == TASKS[24:], "new fixture order")
    return rows, keys


def arc(radius, half_width):
    from math import sqrt, asin

    return half_width * sqrt(radius**2 - half_width**2) + radius**2 * asin(
        half_width / radius
    )


def materialize():
    ensure(not (HERE / "protocol.json").exists(), "already frozen")
    rows, keys = build()
    (HERE / "tasks.jsonl").write_bytes(b"".join(wire(row) + b"\n" for row in rows))
    (HERE / "rubrics.json").write_bytes(wire(keys) + b"\n")


if __name__ == "__main__":
    materialize()
