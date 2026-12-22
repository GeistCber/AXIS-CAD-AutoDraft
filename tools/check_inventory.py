"""Exercise the P0 inventory with destructive mutations in memory only.

Usage: python -m tools.check_inventory .cache/eval/<version>
The input folder must contain the two fresh GT part caches. No models,
exports, desktop settings or existing reports are written.
"""
from pathlib import Path
from collections import Counter
import argparse
import json
from engine.sheet import Sheet
from engine.quality import inspect,located


def check_baseline():
    from engine.quality import projection_matches
    a=dict(id="a",view="front",kind="angle",value=45,a=(1,0,0),b=(1,0,1),center=(0,0,0))
    b=dict(a,id="b",a=(1,3,0),b=(1,3,1),center=(0,3,0))
    assert list(projection_matches([a,b]))==[(a,b)]
    for c in (dict(b,hidden=True),dict(b,view="top"),dict(b,center=(0,3,1)),dict(b,value=46)):
        assert not list(projection_matches([a,c]))
    pitch=dict(label="孔距 X",a=(12,0),b=(37,0),axis=0)
    anchor=dict(label="孔位 X",a=(0,0),b=(12,0),axis=0)
    assert not located(0,37,[pitch],0)
    assert located(0,37,[pitch,anchor],0)
    assert not located(0,37,[pitch,anchor],1)
    repeated=dict(label="等距 X",a=(12,0),b=(87,0),count=3,pitch=25,axis=0)
    assert located(0,62,[repeated,anchor],0)
    assert not located(0,53,[repeated,anchor],0)


def check(path):
    raw=path.read_bytes()
    def build(edits=None):
        return Sheet(json.loads(raw),"QA","AX-TEST",options={"mode":"standard","edits":edits or {}})
    b=build()
    quality=b.quality
    s=quality["summary"]
    assert not s["inventoryErrors"] and not s["linkErrors"],quality["codes"]
    assert s["manufacturingCoverage"] is None
    assert quality["ledger"]["raw"]==s["candidateTotal"]+len(b.merged)
    assert quality["inventory"]=={k:sum(v.values()) for k,v in quality["disposition"].items()}
    assert sum(quality["inventory"].values())==s["candidateTotal"]
    assert s["nativeTotal"]==len([d for d in b.overview if not d.get("hidden")])+len(b.plan)
    assert s["pending"]==s["unconfirmed"]+s["optional"]+s["unplacedRequired"]
    assert s["verificationNeeded"]==sum(x.get("verify",0) for x in quality["disposition"].values())
    counts=Counter()

    def detect(code):
        q=inspect(b)
        assert q["codes"].get(code,0)>quality["codes"].get(code,0),q["codes"]
        if code in ("inventory","native","proof"):
            assert q["summary"]["candidatePlacementRate"] is None
        counts[code]+=1

    # Losing both the candidate and its expected ID cannot evade raw-ID reconciliation.
    item=b.deferred.pop()
    b.expectedIds.remove(item["id"])
    detect("inventory")
    b.expectedIds.append(item["id"])
    b.deferred.append(item)
    b.deferred.append(b.plan[0])
    detect("inventory")
    b.deferred.pop()
    pair=b.merged[0]
    saved=pair["target"]
    pair["target"]=pair["source"]
    detect("inventory")
    pair["target"]=saved

    # A name or count is not evidence that the corresponding glyph actually exists.
    reg=next(p for p in b.pages if getattr(p,"register",{}))
    idx=next(i for i,(d,pending) in reg.register.items() if not pending)
    original=reg.objects[idx]
    reg.objects[idx]=("path","FRAME",[],0)
    detect("proof")
    reg.objects[idx]=original
    row=next(p for p in b.pages if getattr(p,"cells",None))
    idx=next(i for i,j,k in row.cells if j==1 and k==5)
    original=row.objects[idx]
    row.objects[idx]=("path","FRAME",[],0)
    detect("proof")
    row.objects[idx]=original

    sample=next(d for d in b.covered if d["label"]=="孔段跨度")
    sample["label"]="盲孔深"
    detect("proof")
    sample["label"]="孔段跨度"
    proof=sample["evidence"].pop()
    detect("proof")
    sample["evidence"].append(proof)
    mark=next(d for d in b.dims if d.get("group"))
    witness=mark["witness"]
    faces=witness["faces"]
    witness["faces"]=[]
    detect("link")
    witness["faces"]=faces
    saved=b.dims.pop()
    detect("native")
    b.dims.append(saved)
    original=mark["value"]
    mark["value"]+=1
    detect("measurement")
    mark["value"]=original
    assert inspect(b)["summary"]==s
    edited=build({d["id"]:{"hide":True} for d in (mark,b.plan[0])})
    new=edited.quality["summary"]
    assert new["hiddenNative"]==1 and new["hiddenCandidates"]==1 and new["hidden"]==2
    assert not {mark["id"],b.plan[0]["id"]}&{d["id"] for d in edited.dims}
    assert not new["inventoryErrors"]
    for d in b.plan+b.overview:
        if d.get("derivedFrom"):
            before=d["derivedFrom"]
            d["derivedFrom"]=[d["id"]]
            detect("dependency")
            d["derivedFrom"]=before
            break
    return dict(faults=dict(counts),hidden=new["hidden"],inventory=quality["inventory"])


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("Run without -O")
    check_baseline()
    args=argparse.ArgumentParser()
    args.add_argument("cache",type=Path)
    folder=args.parse_args().cache
    files=sorted(folder.glob("*/part.json"))
    if len(files)>2:
        reports=Path(__file__).resolve().parents[1]/"out"/("public-step-"+folder.name)/"cases"
        prefixes=[json.loads((reports/name/"test.json").read_bytes())["sha256"][:16]
                  for name in ("gt","gt-small")]
        files=[f for f in files if any(f.parent.name.endswith(s+"auto") for s in prefixes)]
    if len(files)!=2:
        raise SystemExit("Expected the directory with both GT caches")
    for source in files:
        print(source.parent.name,check(source),flush=True)
