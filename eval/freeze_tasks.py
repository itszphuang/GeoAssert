"""Prepare controlled R0 inputs. Run explicitly BEFORE generating any response."""
import hashlib
import json
import math
from pathlib import Path

ROOT=Path(__file__).parent
GROUPS={
    "stock":[(37,21,6),(57,23,11),(46,36,5),(28,17,9)],
    "washers":[(13,4,5),(24,9,12),(16,7,8),(32,13,7)],
    "recesses":[(50,30,12),(32,25,8),(44,28,14),(64,33,16)],
    "shafts":[(6,38,9),(9,21,14),(13,48,17),(8,24,10)],
    "blocks":[(48,22,7),(52,34,13),(35,17,6),(70,25,9)],
    "bosses":[(31,24,7),(43,35,10),(36,26,6),(54,36,8)]}
# Task-level grouping is fixed before any candidate is constructed.
DESIGNS=[(f"T{i*4+j+1:02}",family,p,(j+i)%4) for i,(family,group) in enumerate(GROUPS.items())
         for j,p in enumerate(group)]


def design(family,params,kind):
    a,b,h=params
    x=y=z=0
    material=[]
    void=[]
    if family=="stock":
        prompt=f"Make a {a} × {b} × {h} mm rectangular blank centered at the origin."
        dims=[a,b,h]
        volume=a*b*h
        expr=f"cq.Workplane().box({a+(kind==1)*2},{b},{h-(kind==2)})"
    elif family=="washers":
        prompt=f"Turn an annulus from Z=0 to {h}, outer radius {a}, inner radius {b} mm."
        dims=[2*a,2*a,h]
        z=h/2
        volume=math.pi*h*(a*a-b*b)
        expr=f"cq.Workplane().circle({a}).circle({b+(kind==1)}).extrude({h+(kind==2)*2})"
        void=[[0,0,h/2],[b-.05,0,h/2]]
        material=[[b+.05,0,h/2]]
    elif family=="recesses":
        d=h//2
        prompt=f"Center a {a} × {b} × {h} mm block. Mill a centered {a//2} × 10 pocket {d} mm down from the top."
        dims=[a,b,h]
        volume=a*b*h-(a//2)*10*d
        expr=f'cq.Workplane().box({a},{b},{h}).faces(">Z").workplane().rect({a//2},10).cutBlind({[ -d, -d+1,d,-d][kind]})'
        material=[[0,0,h/2-d-.1]]
        void=[[0,0,h/2-d+.1]]
    elif family=="shafts":
        prompt=f"Make a vertical shaft of radius {a}, length {b} mm. Add a concentric radius {h}, 4 mm tall collar above it. Start at Z=0."
        dims=[2*h,2*h,b+4]
        z=(b+4)/2
        volume=math.pi*(b*a*a+4*h*h)
        expr=f'cq.Workplane().circle({a+(kind==1)}).extrude({b}).faces(">Z").workplane().circle({h}).extrude({4+(kind==2)})'
        material=[[h-.1,0,b+1]]
        void=[[a+.1,0,b-1]]
    elif family=="blocks":
        x,y,z=h,-b,2*h
        prompt=f"Translate a centered {a} × {b} × {h} mm spacer so its center is ({x},{y},{z})."
        dims=[a,b,h]
        volume=a*b*h
        expr=f"cq.Workplane().box({a},{b},{h}).translate(({x*(-1 if kind==1 else 1)},{y},{z+(kind==2)*2}))"
    else:
        prompt=f"Center a {a} × {b} × {h} mm pad and extrude a radius 5 mm boss 6 mm above it at X=6,Y=0."
        dims=[a,b,h+6]
        z=3
        volume=a*b*h+150*math.pi
        expr=f'cq.Workplane().box({a},{b},{h}).faces(">Z").workplane().center({-6 if kind==1 else 6},0).circle(5).extrude({6-(kind==2)})'
        material=[[6,0,h/2+5.9]]
        void=[[-6,0,h/2+2]]
    code="import cadquery as cq\nresult = "+expr+"\n"
    if kind==3:
        code+="result = result.faces('>Z').workplane().circle(-1).extrude(2)\n"
    low=[c-l/2 for c,l in zip((x,y,z),dims)]
    checks=(f"@assert final bbox={tuple(dims)} tol=0.01\n@assert final volume={volume:.8f} tol=0.05\n"
            f"@assert final bbox_min={tuple(low)} tol=0.01\n@assert final solid_count=1")
    if family=="bosses":
        checks+=f"\n@assert final material=(6,0,{h/2},0,0,6,4.9)"
    return prompt,code,checks,dict(dims=dims,low=low,volume=volume,inside=material,outside=void)


def freeze():
    rows=[]
    rubrics={}
    for tid,family,params,kind in DESIGNS:
        prompt,code,checks,rubric=design(family,params,kind)
        row=dict(task_id=tid,design_id="design-"+tid,family=family,prompt=prompt,code=code,checks=checks,origin="constructed")
        row["r0_sha256"]=hashlib.sha256(code.encode()).hexdigest()
        rows.append(row)
        rubrics[tid]=rubric
    text="".join(json.dumps(row,ensure_ascii=False,sort_keys=True)+"\n" for row in rows)
    (ROOT/"tasks.jsonl").write_bytes(text.encode())
    (ROOT/"scoring/requirements.json").write_bytes((json.dumps(rubrics,indent=2,sort_keys=True)+"\n").encode())
    files=["tasks.jsonl","scoring/requirements.json","scoring/score.py","../uv.lock"]
    record=dict(protocol="paired-2.0",model_version=None,temperature=0,max_tokens=2048,max_repairs=3,
                prompt_version="cad-v2.0",sha256={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in files})
    (ROOT/"freeze.json").write_bytes((json.dumps(record,indent=2)+"\n").encode())


if __name__=="__main__":
    freeze()
