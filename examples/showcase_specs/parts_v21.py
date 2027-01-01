"""Reviewed v2.1 fixtures. Only these local programs may use the trusted runner."""

import cadquery as cq
from parts import Case

from geoassert.llm import Proposal

MANIFOLD = """import cadquery as cq
result = cq.Workplane("XY").box(112, 68, 14, centered=(True, True, False))
result = result.edges("|Z").chamfer(6)
result = result.faces(">Z").edges().chamfer(1)
result = result.faces(">Z").workplane().rect(88, 46).extrude(26)
result = result.faces(">Z").edges().chamfer(2)
mounts = [(-47,-26), (-47,26), (47,-26), (47,26)]
result = result.faces(">Z").workplane().pushPoints(mounts).hole(8)
for x in (-24, 24):
    seat = cq.Workplane("XY", origin=(x, 0, 40))
    result = result.cut(seat.circle(17).circle(15).extrude(-1.6))
result = result.faces(">Z").workplane().pushPoints([(-24,0)]).cboreHole(18, 26, 4)
right = result.faces(">Z").workplane().pushPoints([(24,0)])
result = right.cboreHole(18, 26, 4, depth=12)
gallery = cq.Workplane("YZ", origin=(-60, 0, 19))
result = result.cut(gallery.circle(4.5).extrude(120))
"""

IMPELLER = """import cadquery as cq
result = cq.Workplane("XY").circle(58).extrude(6)
result = result.faces(">Z").edges().chamfer(0.8)
result = result.faces(">Z").workplane().circle(57).circle(47).extrude(2)
hub = cq.Workplane("XZ").moveTo(0,5).lineTo(21,5)
hub = hub.threePointArc((14,13), (11,25)).lineTo(11,29).lineTo(10,30).lineTo(0,30)
result = result.union(hub.close().revolve())
for angle in range(0, 360, 45):
    root = cq.Workplane("XY", origin=(0,0,5.6)).moveTo(12,-2)
    root = root.threePointArc((27,3), (39,22)).lineTo(36,23)
    root = root.threePointArc((25,6), (12,1)).close()
    tip = root.workplane(offset=14).moveTo(11,0)
    tip = tip.threePointArc((25,8), (34,27)).lineTo(31.5,28)
    tip = tip.threePointArc((23,10), (11,2.6)).close()
    vane = tip.loft(ruled=True).rotate((0,0,0), (0,0,1), angle)
    result = result.union(vane)
result = result.faces(">Z").workplane().hole(12)
result = result.faces(">Z").workplane().center(0,6).rect(4,4).cutThruAll()
rim = result.faces(">Z").workplane(offset=-22, origin=(0,0,30))
bolt_circle = rim.polarArray(52, 0, 360, 6)
result = bolt_circle.circle(3).cutBlind(12)
"""

PLATE = """import cadquery as cq
result = cq.Workplane("XY").box(120, 86, 7, centered=(True, True, False))
result = result.edges("|Z").fillet(5)
mounts = [(x,y) for x in (-54,0,54) for y in (-38,38)]
result = result.faces(">Z").workplane().pushPoints(mounts).hole(5)
seal = result.faces(">Z").workplane()
result = seal.rect(102,68).rect(98,64).cutBlind(-1.5)
ports = [(-43,-19), (43,19)]
result = result.faces(">Z").workplane().pushPoints(ports).cboreHole(7,11,3)
rails = result.faces(">Z").workplane().pushPoints([(0,-28),(0,28)])
result = rails.rect(92,2).extrude(9)
pitch = 8
height = 14
centers = [(i*pitch, 4*(-1)**i) for i in range(-4,5)]
fins = result.faces("<Z").workplane(offset=-7).pushPoints(centers)
result = fins.rect(2.6,46).extrude(-height)
"""


def prototypes():
    from math import cos, radians, sin

    positions = [
        (round(52 * cos(radians(a)), 9), round(52 * sin(radians(a)), 9))
        for a in range(0, 360, 60)
    ]
    cutters = cq.Compound.makeCompound(
        [cq.Solid.makeCylinder(3, 12, (x, y, 8)) for x, y in positions]
    )
    return [
        Case(
            "hydraulic_manifold",
            "Hydraulic manifold",
            "compound_multi_round",
            "Connect two Ø18 ports to the Ø9 cross-gallery. Counterbore each seat to Ø26, cut two seal grooves and keep both exits and the four flange holes open.",
            "The right bore stops above the cross-gallery. The first retry also narrows the gallery.",
            MANIFOLD,
            """
Right port · full-length clearance | final clear=(24,0,0,0,0,40,8.95)
Right exit at the base | final clear=(24,0,0,0,0,3,8.95)
Cross-gallery clearance | final clear=(-44,0,19,88,0,0,4.45)
Left port · full-length clearance | final clear=(-24,0,0,0,0,40,8.95)
Front wall retained | final material=(-39,-16,19,78,0,0,2)
Rear wall retained | final material=(-39,16,19,78,0,0,2)
Four flange holes before drilling | step=6 through_holes=4
Right port before cross-drilling | step=9 clear=(24,0,0,0,0,40,8.95)
Right counterbore clearance | final clear=(24,0,36,0,0,4,12.95)
Machined envelope | final bbox=(112,68,40) tol=0.01
One connected body | final solid_count=1
""",
            [
                Proposal(
                    MANIFOLD.replace("circle(4.5)", "circle(2.5)"),
                    "Reduce the gallery radius to leave a thicker wall.",
                ),
                Proposal(
                    MANIFOLD.replace(", depth=12", ""),
                    "Remove the depth limit on the right counterbore. Keep the Ø9 gallery from R0.",
                ),
            ],
        ),
        Case(
            "centrifugal_impeller",
            "Centrifugal impeller",
            "direction_error",
            "Machine six Ø6 holes on the Ø104 mounting circle. Preserve the keyed Ø12 bore, contoured hub and eight swept vanes.",
            "The cutters travel above the mounting ring. All six bolt positions stay solid.",
            IMPELLER,
            """
Bolt-circle cut removes stock | step=8 delta_volume=decrease
Shaft clearance | final clear=(0,0,0,0,0,30,5.95)
Keyway clearance | final clear=(0,7,0,0,0,30,0.95)
Single impeller body | final solid_count=1
"""
            + "".join(
                f"Bolt {i + 1} · {60 * i}° | final clear=({x},{y},0,0,0,8,2.95)\n"
                for i, (x, y) in enumerate(positions)
            ),
            [
                Proposal(
                    IMPELLER.replace("cutBlind(12)", "cutThruAll()"),
                    "Cut through the ring at the same six polar positions.",
                )
            ],
            {(0, 8): cutters},
        ),
        Case(
            "cold_plate",
            "Cold plate",
            "dimension_drift",
            "Space nine alternating fins at 9 mm across the sealing land. Raise them 22 mm above the 7 mm base. Preserve the inlet, outlet and return channels.",
            "Fin pitch is 8 mm and height is 14 mm. Both fall short of the drawing.",
            PLATE,
            """
Pitch of the nine fin tops | final pitch_x=9 tol=0.01
Fin tips · 22 mm above the base | final bbox_max=(60,43,29) tol=0.01
Seven-millimetre base before features | step=2 bbox=(120,86,7) tol=0.01
Total surface area | final area=47278.8424 tol=0.1
Inlet plenum | final clear=(-43,-19,0,0,0,7,3.45)
Outlet plenum | final clear=(43,19,0,0,0,7,3.45)
Outer channel | final clear=(31.5,-20,11,0,40,0,2.8)
Inner channel | final clear=(-13.5,-20,11,0,40,0,2.8)
One continuous plate | final solid_count=1
""",
            [
                Proposal(
                    PLATE.replace("pitch = 8", "pitch = 9").replace(
                        "height = 14", "height = 22"
                    ),
                    "Set the center spacing to 9 mm and raise each fin to 22 mm above the base.",
                )
            ],
        ),
    ]


HOUSING = """import cadquery as cq
result = cq.Workplane("XY").circle(44).extrude(9)
ears = [(x,y) for x in (-32,32) for y in (-32,32)]
result = result.union(cq.Workplane("XY").pushPoints(ears).circle(11).extrude(9))
result = result.edges("|Z").fillet(3)
result = result.faces(">Z").workplane().pushPoints(ears).cboreHole(8,13,3)
result = result.faces(">Z").workplane().circle(32).extrude(27)
for angle in range(0, 360, 60):
    rib = cq.Workplane("XZ", origin=(0,2.5,0))
    rib = rib.polyline([(30,8),(43,8),(43,12),(30,29)]).close().extrude(5)
    result = result.union(rib.rotate((0,0,0), (0,0,1), angle))
result = result.faces(">Z").workplane().cboreHole(36,52,14)
result = result.faces("<Z").workplane().circle(22).cutBlind(-5)
result = result.faces(">Z").edges().fillet(8)
"""

BRACKET = """import cadquery as cq
result = cq.Workplane("XY").box(100,66,8,centered=(True,True,False))
result = result.edges("|Z").chamfer(5)
wall = cq.Workplane("XY",origin=(0,27,8))
result = result.union(wall.rect(90,10).extrude(56))
for side in (-1,1):
    pocket = cq.Workplane("XZ", origin=(0,33,0))
    corners = [(side*6,17),(side*38,55),(side*6,55)]
    result = result.cut(pocket.polyline(corners).close().extrude(12))
for x in (-30,18):
    lug = cq.Workplane("YZ",origin=(x,-12,8))
    crown = lug.moveTo(-14,0).lineTo(-14,28).threePointArc((0,42),(14,28))
    result = result.union(crown.lineTo(14,0).close().extrude(12))
for x in (-28,20):
    web = cq.Workplane("YZ",origin=(x,0,0))
    web = web.polyline([(-2,8),(22,8),(22,53),(-2,26)]).close().extrude(8)
    result = result.union(web)
mounts = [(x,y) for x in (-40,40) for y in (-14,16)]
result = result.faces("<Z").workplane().pushPoints(mounts).hole(7)
pin = cq.Workplane("YZ", origin=(-31,-12,36))
result = result.cut(pin.circle(8).extrude(10))
"""

FLEXURE = """import cadquery as cq
result = cq.Workplane("XY").box(108,96,14,centered=(True,True,False))
result = result.edges("|Z").chamfer(6)
result = result.faces(">Z").edges().chamfer(1)
datums = [(x,y) for x in (-44,44) for y in (-38,38)]
result = result.faces(">Z").workplane().pushPoints(datums).cboreHole(7,12,3)
for side in (-1,1):
    relief = cq.Workplane("XY",origin=(0,0,14))
    paths = [(side*x,y) for x,y in [(43,-27),(43,27),(40,27),(40,1.5),(37,1.5),(37,27),(34,27),(34,-27),(37,-27),(37,-1.5),(40,-1.5),(40,-27)]]
    result = result.cut(relief.polyline(paths).close().extrude(-14))
for side in (-1,1):
    relief = cq.Workplane("XY",origin=(0,0,14))
    paths = [(x,side*y) for x,y in [(-28,37),(28,37),(28,34),(-24,34),(-24,29),(28,29),(28,26),(-28,26)]]
    result = result.cut(relief.polyline(paths).close().extrude(-14))
windows = [(x,y) for x in (-27,27) for y in (-13,13)]
result = result.faces(">Z").workplane().pushPoints(windows).slot2D(18,5,90).cutThruAll()
aperture = result.faces(">Z").workplane().center(0,6)
result = aperture.cboreHole(24,34,5)
"""


def cases():
    manifold, impeller, plate = prototypes()
    return [
        manifold,
        impeller,
        Case(
            "planetary_housing",
            "Planetary housing",
            "fillet_crash",
            "Blend the two top rims at 2 mm. Preserve concentric bearing seats, six radial ribs and four scalloped mounting ears.",
            "An 8 mm blend cannot fit the 6 mm rim. Execution stops at the fillet.",
            HOUSING,
            """
Rim blend removes stock | step=9 delta_volume=decrease
Bearing bore | final clear=(0,0,0,0,0,36,17.95)
Upper Ø52 seat | final clear=(0,0,22,0,0,14,25.95)
Lower Ø44 seat | final clear=(0,0,0,0,0,5,21.95)
Four mounting ears and one bore | final through_holes=5
Connected housing | final solid_count=1
Valid finished body | final is_valid=true
""",
            [
                Proposal(
                    HOUSING.replace("fillet(8)", "fillet(2)"),
                    "Use the specified 2 mm radius on the two edges of the 6 mm rim.",
                )
            ],
        ),
        Case(
            "aerospace_bracket",
            "Aerospace bracket",
            "topology_hole",
            "Bore a common Ø16 pin axis through both clevis lugs. Keep both 12 mm lug walls joined to the pocketed frame and preserve the mounting pattern.",
            "The pin bore stops inside the first lug. Both exits remain blocked.",
            BRACKET,
            """
Common pin axis through both lugs | final clear=(-30,-12,36,60,0,0,7.95)
First lug exit | final clear=(-19,-12,36,1,0,0,7.95)
Second lug exit | final clear=(29,-12,36,1,0,0,7.95)
First crown remains solid | final material=(-30,-12,47,12,0,0,1.5)
Second crown remains solid | final material=(18,-12,47,12,0,0,1.5)
Single frame | final connected_components=1
Envelope | final bbox=(100,66,64) tol=0.01
""",
            [
                Proposal(
                    BRACKET.replace("circle(8).extrude(10)", "circle(8).extrude(62)"),
                    "Extend the pin tool along the common axis past the outer face of the second lug.",
                )
            ],
        ),
        plate,
        Case(
            "flexure_stage",
            "Flexure stage",
            "symmetry_violation",
            "Center the Ø24 aperture and Ø34 counterbore on the XZ mirror plane. Preserve the orthogonal leaf reliefs and all four mounting datums.",
            "The central relief sits 6 mm off the XZ plane. The centered clearance probe meets stock.",
            FLEXURE,
            """
Sampled XZ symmetry | final symmetry=XZ tol=1%
Centered aperture | final clear=(0,0,0,0,0,14,11.95)
Centered counterbore | final clear=(0,0,9,0,0,5,16.95)
Left datum | final clear=(-44,-38,0,0,0,14,3.45)
Right datum | final clear=(44,38,0,0,0,14,3.45)
Stage envelope | final bbox=(108,96,14) tol=0.01
Monolithic body | final solid_count=1
""",
            [
                Proposal(
                    FLEXURE.replace("center(0,6)", "center(0,0)"),
                    "Return the counterbored aperture to the stage center. Leave the flexures in place.",
                )
            ],
        ),
    ]
