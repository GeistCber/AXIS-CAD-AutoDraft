"""P0 engineering checks independent of page counts and specific STEP names.

Run with python -m tools.check_necessity [.cache/eval/<fresh run>].
The first checks use analytical dimensions; optional STEP caches exercise the
same domain invariants on the native plan, before any DXF recalculation.
"""
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
import json
import math
import sys

from engine.planning import candidates
from engine.schedule import choose,mark_dependencies
from engine.sheet import Sheet
from engine.register import measured
from engine.necessity import classify


def analytical():
    # 3-4-5 direction on a land narrower than a micron. A normal alone
    # or an unrelated straight boundary is not a second measurement.
    face=dict(type="plane",lo=[0,0,0],hi=[.0003,.0004,1],normal=[-.8,.6,0],
              exactNormal=[-.8,.6,0],straightDirections=[])
    f=dict(id="M",type="斜面",axis=2,review="",faces=[0],params=dict(leg=.0003,rise=.0004))
    q=SimpleNamespace(plan=[],suppressed=[],data=dict(features=[f],size=[1,1,1],topology=dict(faces=[face])))
    for direction,valid in ((None,False),([0,0,1],False),([.8,.6,0],False),([.6,.8,0],True)):
        face["straightDirections"]=[dict(unit=direction,edge=4)] if direction else []
        d=dict(fid="M",refs=["M"],id="m1",value=53.13010,label="斜面角",manual=False)
        q.plan=[d]
        classify(q)
        assert measured(d,{"M":f},[face])==valid
        assert d["need"]==("verify" if valid else "form")

    # Two matching cones and one unrelated 90 degree taper. The latter
    # has the same axial length but a different starting radius.
    cones=[]
    for i,(origin,r0) in enumerate(((0,4),(20,4),(40,12))):
        cones.append(dict(id=f"C{i}",type="锥孔",axis=2,faces=[i],view="top",
                          position=[origin,0,3],review="",
                          params=dict(lo=2,hi=4,r0=r0,r1=r0+2,angle=90,length=2)))
    data=dict(features=cones)
    book=SimpleNamespace(data=data,factor=1)
    proposed,_=candidates(data,[],[0,0,0])
    plan=choose(book,proposed,{})
    assert len(proposed)==12 and len(plan)==8 and len(book.merged)==4
    assert all(d["refs"]==(["C0","C1"] if d["fid"]=="C0" else ["C2"]) for d in plan)
    for d in plan:
        d["checkGeometry"]=False
    # A possible diameter in the candidate pool is not a printed dimension.
    partial=[d for d in plan if d["label"]!="锥孔末端"]
    mark_dependencies(book,[(None,partial)])
    assert not book.chain
    mark_dependencies(book,[(None,plan)])
    assert len(book.chain)==2
    for d in plan:
        if d.get("reference"):
            assert d["label"]=="锥面夹角"
            assert {x["label"] for x in plan if x["id"] in d["derivedFrom"] and x["fid"]==d["fid"]}=={
                "锥孔始端","锥孔末端","锥段长度"}

    # A nominal feature label and a 12 mm wall are insufficient to infer depth.
    for feature,label in (("盲孔","盲孔深"),("圆柱沉孔","沉孔深")):
        hole=dict(id="H1",type=feature,axis=2,faces=[1],view="top",position=[5,7,6],
                  review="",hole=True,params=dict(lo=0,hi=12,dia=8))
        for verified in (False,True):
            hole["depthVerified"]=verified
            items,_=candidates(dict(features=[hole]),[],[0,0,0])
            assert [(d["label"],d["value"]) for d in items if d["category"]=="孔系"]==[
                (label if verified else "孔段跨度",12)]


def cached(path):
    book=Sheet(json.loads(path.read_bytes()),"P0","AUDIT",options={"mode":"standard"})
    all_dims=book.plan+book.covered+book.tabulated+book.deferred+book.suppressed
    ids=Counter(d["id"] for d in all_dims)
    assert ids+Counter(m["source"] for m in book.merged)==Counter(book.rawIds)
    assert len(ids)==len(all_dims)
    fs={f["id"]:f for f in book.data["features"]}
    for d in all_dims:
        if d["label"] in ("沉孔深","盲孔深"):
            assert all(fs[f].get("depthVerified") and fs[f].get("depthFaces") for f in d["refs"])
        members=[fs[f] for f in d["refs"]]
        if "r0" in members[0]["params"]:
            shapes={(f["type"],f["axis"],*(f["params"][k] for k in ("lo","hi","r0","r1"))) for f in members}
            assert len(shapes)==1,(d["id"],shapes)
    for d in book.covered:
        assert d["label"] not in ("沉孔深","盲孔深")
        if d.get("indexColumn"):
            assert all(p["column"]==d["indexColumn"] for p in d["evidence"])
    native={d["id"]:d for d in book.plan}
    for d in book.plan:
        if not d.get("reference"):
            continue
        deps=[native[key] for key in d["derivedFrom"]]
        assert all(not x.get("reference") and x["id"]!=d["id"] for x in deps)
        values=[x["value"] for x in deps]
        if d["label"]=="孔中心真距":
            assert abs(math.hypot(*values)-d["value"])<.0002
        if d["label"]=="锥面夹角":
            x,y,h=values
            assert abs(2*math.degrees(math.atan2(abs(x-y),2*h))-d["value"])<.001
        if d["label"]=="轴肩" and all(x["kind"]=="diameter" for x in deps):
            assert abs(abs(values[0]-values[1])/2-d["value"])<.0002
    return len(all_dims),len(book.merged),sum(bool(d.get("reference")) for d in book.plan)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Run without -O")
    analytical()
    print("Micro-plane, analytical cone, missing dependency and depth checks passed.")
    for folder in sys.argv[1:]:
        files=sorted(Path(folder).glob("*/part.json"))
        assert files,"No cached STEP results"
        print(Path(folder).name,len(files),"models, candidate / merged / reference counts",
              [sum(values) for values in zip(*(cached(f) for f in files))])
