"""Exercise manual overrides, paper scales, projection variants and negative QA fixtures."""
from pathlib import Path
import json
import math
import sys
import re
from tools.regress import CACHE,DIGEST,ROOT,cases,Sheet,export,ezdxf,hashlib
from engine.quality import cross, hits, overlap
from engine.presentation import PAPERS


def source(ref):
    _,src,axis,_=next(t for t in cases() if t[0]=="REF-"+ref)
    cached=CACHE/(DIGEST+hashlib.sha256(src.read_bytes()).hexdigest()[:16]+axis)
    if not (cached/"part.json").exists():
        from engine.geometry import process
        process(str(src),cached,axis)
    return (cached/"part.json").read_bytes()


def run(directory):
    directory.mkdir(exist_ok=False,parents=True)
    assert cross((0,1),(2,1),(1,0),(1,2))
    assert hits((1,0),(1,2),(0,.8,2,1.1))
    assert not overlap((0,0,1,1),(1.2,0,2,1))
    results=[]
    for i,method in enumerate(("baseline","chain","ordinate","symmetric","mixed")):
        paper=list(PAPERS)[i%4]
        opts=dict(mode=("standard","detail","standard","compact","detail")[i],method=method,paper=paper,
                  notes=dict(material="演示材料待核对",heat="人工填写"),projection=("first","third")[i%2])
        data=json.loads(source("plate"))
        drawing=Sheet(data,"定位练习","POSITION",options=opts)
        out=directory/method
        export(drawing,out)
        dims=list(ezdxf.readfile(out/"sheet.dxf").modelspace().query("DIMENSION"))
        assert len(dims)==len(drawing.dims)
        if method=="ordinate":
            assert any(d.dimtype==6 for d in dims)
        assert all(d.has_xdata("AXIS") for d in dims)
        assert "aligned" in drawing.views
        results.append(dict(method=method,paper=paper,views=drawing.views,dims=len(dims),qa=drawing.quality["summary"]))
    original=source("slot")
    def make(**overrides):
        return Sheet(json.loads(original),"测试","TEST",options=dict(mode="standard",**overrides))
    first=make()
    dim=next(d for d in first.plan if d["label"]=="腰形槽长")
    uid=dim["id"]
    hidden=make(edits={uid:dict(hide=True)})
    assert len(hidden.dims)==len(first.dims)-1 and hidden.quality["codes"]["hidden"]==1
    assert all(d["id"]!=uid for d in hidden.dims)
    other=next(x for x in dim["views"] if x!=dim["view"])
    changed=make(edits={uid:dict(view=other,offset=2)})
    target=next(d for d in changed.plan if d["id"]==uid)
    assert target["view"]==other and target["offset"]==2 and target["value"]==dim["value"]
    for prefix in ("E","P"):
        key=next(c["key"] for c in first.datum["choices"] if c["key"].startswith(prefix))
        assert make(datum=key).datum["key"]==key
    assert make(datum="custom",origin=[1,2,3]).datum["origin"]==[1,2,3]
    assert make(edits={"P1N3":{"offset":70}}).quality["codes"]["outside"]>=1
    assert make(edits={"P1N1":{"hide":True}}).quality["summary"]["missing"]
    for section in ("local","half","main","auto"):
        d=make(section=section)
        export(d,directory/section)
        if section=="main":
            assert "B-B" not in d.views
    (directory/"matrix.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf-8")
    print("Validated paper, projections, sections, native dimensions, datum, editing and out-of-frame detection.")


if __name__=="__main__":
    assert __debug__ and re.fullmatch("[a-z0-9.-]+",sys.argv[1])
    run(ROOT/"out"/("matrix-"+sys.argv[1]))
