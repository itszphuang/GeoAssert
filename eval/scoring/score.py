"""Offline scoring entry point. Never imported by generation or selection."""
import json
import sys
from hashlib import sha256
from pathlib import Path

from geoassert.sandbox import supervise
from geoassert.types import Step


def score(code,rubric):
    final=Step(1,"terminal","result",code,code)
    snap=supervise([final],timeout=45,terminal=True)[0]
    if snap.failure_kind in {"infrastructure","cancelled"}:
        return "unresolved",snap.failure_kind
    if not snap.ok:
        return "incorrect",snap.failure_kind
    shape=snap.shape
    try:
        bounds=shape.BoundingBox()
        tests={
          "body":len(shape.Solids())==1 and shape.isValid(),
          "minima":all(abs(v-t)<=.01 for v,t in zip((bounds.xmin,bounds.ymin,bounds.zmin),rubric["low"])),
          "dimensions":all(abs(v-t)<=.01 for v,t in zip((bounds.xlen,bounds.ylen,bounds.zlen),rubric["dims"])),
          "volume":abs(shape.Volume()-rubric["volume"])<=.05,
          "stock":all(shape.isInside(tuple(p),1e-6) for p in rubric["inside"]),
          "void":not any(shape.isInside(tuple(p),1e-6) for p in rubric["outside"])}
        return ("correct","all tests") if all(tests.values()) else ("incorrect",",".join(k for k,v in tests.items() if not v))
    except Exception as exc:
        return "unresolved",type(exc).__name__


def main():
    rows=json.load(sys.stdin)
    rubrics=json.loads(Path(__file__).with_name("requirements.json").read_text())
    cache={}
    for row in rows:
        code=row["code"]
        if sha256(code.encode()).hexdigest()!=row["hash"]:
            raise ValueError("candidate changed after selection")
        key=(row["task_id"],row["hash"])
        if key not in cache:
            cache[key]=score(code,rubrics[row["task_id"]])
        print(json.dumps([*key,*cache[key]]),flush=True)


if __name__=="__main__":
    main()
