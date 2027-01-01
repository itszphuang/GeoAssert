"""Reviewed local sample. Run with geoassert check examples/plate.py --trusted."""
import cadquery as cq

result = cq.Workplane("XY").box(48, 32, 8)
result = result.faces(">Z").workplane().circle(5).cutThruAll()
# @assert step=2 delta_volume=decrease
# @assert final through_holes=1
# @assert final clear=(0,0,-4,0,0,8,4.95)
