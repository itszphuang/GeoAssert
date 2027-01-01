"""Original engineering examples. Defects and edits are authored, never model output."""
from dataclasses import dataclass, replace

import cadquery as cq

from geoassert import parse_assertions
from geoassert.llm import Proposal,ReplayProvider


@dataclass
class Case:
    id: str
    title: str
    category: str
    prompt: str
    finding: str
    code: str
    checks: str
    patches: list
    tools: dict|None=None

    def kwargs(self):
        assertions=[]
        for line in self.checks.strip().splitlines():
            label,body=line.split(" | ")
            a,=parse_assertions("@assert "+body)
            assertions.append(replace(a,requirement=label,id=f"C{len(assertions)+1:02}"))
        return dict(prompt=self.prompt,code=self.code,checks=assertions,provider=ReplayProvider(self.patches),
            case_id=self.id,title=self.title,category=self.category,initial_source="scripted",defect_origin="seeded",
            run_id="showcase_"+self.id,tools=self.tools,
            difficulty="multi-round" if len(self.patches)>1 else "challenging" if self.tools else "standard")


manifold='''import cadquery as cq
result = cq.Workplane("XY").box(94, 54, 18)
result = result.edges("|Z").fillet(6)
result = result.faces(">Z").workplane().rect(70, 34).extrude(12)
result = result.edges("|Z").fillet(3)
bolts = [(-39,-19), (-39,19), (39,-19), (39,19)]
result = result.faces(">Z").workplane().pushPoints(bolts).hole(6)
result = result.faces(">Z").workplane().pushPoints([(-21,0)]).cboreHole(14, 20, 3)
result = result.faces(">Z").workplane().pushPoints([(21,0)]).cboreHole(14, 20, 3, depth=10)
port = cq.Workplane("YZ", origin=(-48,0,2)).circle(4).extrude(96)
result = result.cut(port)
'''
flange='''import cadquery as cq
result = cq.Workplane("XY").circle(40).extrude(9)
result = result.faces(">Z").workplane().circle(19).extrude(8)
result = result.faces(">Z").workplane().hole(22)
pattern = result.faces(">Z").workplane().polarArray(30,0,360,4)
result = pattern.circle(4).cutBlind(12)
'''
bracket='''import cadquery as cq
result = cq.Workplane("XY").box(72, 44, 8)
upright = cq.Workplane("XY", origin=(0,17,26)).box(72, 10, 44)
result = result.union(upright)
for x in (-34, 30):
    rib = cq.Workplane("YZ",origin=(x,0,4)).polyline([(-15,0),(12,0),(12,33)]).close().extrude(4)
    result = result.union(rib)
holes = cq.Workplane("XZ", origin=(0,22,29)).pushPoints([(-16,0),(16,0)])
result = result.cut(holes.circle(5).extrude(4))
'''
sink='''import cadquery as cq
result = cq.Workplane("XY").box(88,44,8)
fins = result.faces(">Z").workplane().rarray(8,1,9,1)
result = fins.rect(3,44).extrude(18)
'''
housing='''import cadquery as cq
result = cq.Workplane("XY").box(84,60,10)
result = result.edges("|Z").fillet(6)
points = [(-32,-20),(32,-20),(-32,20),(32,20)]
result = result.faces(">Z").workplane().pushPoints(points).hole(8)
result = result.faces(">Z").workplane().circle(24).extrude(22)
result = result.faces(">Z").workplane().cboreHole(26,36,9)
result = result.faces(">Z").edges().fillet(8)
'''
link='''import cadquery as cq
result = cq.Workplane("XY").slot2D(100,32).extrude(10)
ends = result.faces(">Z").workplane().pushPoints([(-34,0),(34,0)])
result = ends.hole(13)
result = result.faces(">Z").workplane().center(0,6).slot2D(42,10).cutThruAll()
'''


def cases():
    tool=cq.Compound.makeCompound([cq.Solid.makeCylinder(4,12,(x,y,17)) for x,y in [(30,0),(0,30),(-30,0),(0,-30)]])
    return [
        Case("stepped_manifold","Stepped manifold","compound_multi_round",
             "Connect both Ø14 counterbored ports to a Ø8 cross-channel. Keep both exits open, the side walls intact and the part symmetric about XZ.",
             "The right port stops inside the block. A narrower cross-channel also loses clearance.",
             manifold,"""
Footprint and total height | final bbox=(94,54,30) tol=0.01
Four mounting bores | step=5 through_holes=4
Left port opens through the base | final clear=(-21,0,-9,0,0,30,6.95)
Right port opens through the base | step=7 clear=(21,0,-9,0,0,30,6.95)
Cross-channel is continuous | final clear=(-47,0,2,94,0,0,3.95)
Front wall remains solid | final material=(-31,-12,2,62,0,0,1.9)
Back wall remains solid | final material=(-31,12,2,62,0,0,1.9)
Mirror plane XZ | final symmetry=XZ tol=1%
Single connected body | final connected_components=1
Right exit stays open after the cross-cut | final clear=(21,0,-9,0,0,3,6.95)
""",[Proposal(manifold.replace("depth=10","depth=6").replace("circle(4)","circle(2)"),
                "Try shallower drilling and a smaller cross-channel to leave more stock."),
              Proposal(manifold.replace(", depth=10",""),
                "Remove the right port depth limit. Keep the original cross-channel diameter.")]),
        Case("mounting_flange","Four-bolt flange","direction_error",
             "Cut four Ø8 through-holes on a 60 mm bolt circle around a Ø22 central bore.",
             "The positive blind depth sends the cutters away from the top workplane.",
             flange,"""
Cut removes material | step=4 delta_volume=decrease
Five handles in the solid | final through_holes=5
East bore | final clear=(30,0,0,0,0,9,3.95)
West bore | final clear=(-30,0,0,0,0,9,3.95)
North bore | final clear=(0,30,0,0,0,9,3.95)
South bore | final clear=(0,-30,0,0,0,9,3.95)
Outer envelope | final bbox=(80,80,17) tol=0.01
""",[Proposal(flange.replace("cutBlind(12)","cutThruAll()"),"Use a through cut at the four polar positions.")],{(0,4):tool}),
        Case("l_bracket","Gusseted L-bracket","topology_hole",
             "Drill two Ø10 through-holes 32 mm apart in the 10 mm upright wall.",
             "Two blind holes leave material at both exits of the upright.",
             bracket,"""
Left full-depth bore | final clear=(-16,12,29,0,10,0,4.95)
Right full-depth bore | final clear=(16,12,29,0,10,0,4.95)
Right exit is open | final clear=(16,12,29,0,1,0,4.95)
Left exit is open | final clear=(-16,12,29,0,1,0,4.95)
Two handles | final through_holes=2
Upright and ribs joined | final solid_count=1
""",[Proposal(bracket.replace("circle(5).extrude(4)","circle(5).extrude(10)"),
              "Extend both cylinders through the full thickness of the upright.")]),
        Case("finned_heatsink","Extruded heat sink","dimension_drift",
             "Extrude nine 3 mm fins at 9 mm pitch, 24 mm above an 88 × 44 × 8 mm base.",
             "The fins are too close and too short, reducing the exposed area.",
             sink,"""
Pitch between adjacent fin tops | final pitch_x=9 tol=0.01
Top of fins above origin | final bbox_max=(44,22,28) tol=0.01
Overall dimensions | final bbox=(88,44,32) tol=0.01
Total exposed area | final area=30160 tol=0.1
""",[Proposal(sink.replace("rarray(8","rarray(9").replace("extrude(18)","extrude(24)"),
              "Set a 9 mm pitch and restore the 24 mm fin height.")]),
        Case("gear_housing","Bearing housing","fillet_crash",
             "Round both top edges of the bearing seat with a 2 mm radius. Keep the counterbore open.",
             "The requested blend exceeds the width of the annular seat.",
             housing,"""
Blend removes stock | step=6 delta_volume=decrease
Bearing bore | final clear=(0,0,-5,0,0,32,12.95)
Counterbore clearance | final clear=(0,0,18,0,0,9,17.95)
Five handles | final through_holes=5
Valid final solid | final is_valid=true
""",[Proposal(housing.replace("fillet(8)","fillet(2)"),"Use the specified 2 mm blend on both rims.")]),
        Case("slotted_link","Slotted connector","symmetry_violation",
             "Center the 42 × 10 mm slot between the two Ø13 pin holes. Preserve mirror symmetry about XZ.",
             "The slot center lies 6 mm off the required mirror plane.",
             link,"""
Mirror plane XZ | final symmetry=XZ tol=1%
Centered slot clearance | final clear=(0,0,0,0,0,10,4.95)
Both pins and slot | final through_holes=3
Outer envelope | final bbox=(100,32,10) tol=0.01
""",[Proposal(link.replace("center(0,6)","center(0,0)"),"Remove the 6 mm lateral offset.")])
    ]
