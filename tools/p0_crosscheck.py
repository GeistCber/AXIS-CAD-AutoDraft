"""Cross-check the native drawings by stable ID, not by sorted values.

Run after tools.regress and tools.cad_verify. Leave original failures in
place. A retry must have identical source hash and engineering data.
"""
import argparse
from collections import Counter
from itertools import combinations
import json
from pathlib import Path
import re
import shutil

import ezdxf
from engine.cadlinks import members, proof
from engine.quality import overlap
from tools.compact_review import read, sha
from tools.regress import ROOT, TRUTH, cases

OUT=ROOT/"out"
TYPES={0:("linear","RotatedDimension",(2,3)),1:("aligned","AlignedDimension",(2,3)),
       3:("diameter","DiametricDimension",(0,4)),4:("radius","RadialDimension",(0,4)),
       5:("angle","Point3AngularDimension",(2,3,4)),6:("ordinate","OrdinateDimension",(0,2))}
BUCKETS=("dimensions","tabulated","covered","deferred","hidden")


def unique(items):
    lookup={d["id"]:d for d in items}
    assert len(lookup)==len(items),"Duplicate IDs"
    return lookup


def lines(path):
    return path.read_text(encoding="utf-8-sig").splitlines()


def parse_dxf(file,e):
    model=ezdxf.readfile(file).modelspace()
    native=unique(e["native"])
    records=unique([d for d in e["overview"]+e["dimensions"] if not d.get("hidden")])
    assert set(native)==set(records)
    result={}
    for ent in model.query("DIMENSION"):
        key,fid,val,*extra=[t.value for t in ent.get_xdata("AXIS")]
        d=native[key]
        assert key not in result and members(d)==[fid,*extra] and members(records[key])==members(d),key
        assert d["witness"]==records[key]["witness"] and d["witness"]["faces"] and not d["witness"]["issues"],key
        kind,host,pts=TYPES[ent.dimtype]
        assert kind==d["kind"] and abs(val-d["value"])<.0002
        evidence="".join(t.value for t in ent.get_xdata("AXIS_BREP"))
        assert evidence==proof(d) and json.loads(evidence.split("|",7)[7])==d["witness"],key
        points=[c for n in pts for c in tuple(ent.dxf.get("defpoint"+(str(n) if n else "")))[:2]]
        text=ent.dxf.text
        assert "<>" in text and text.startswith("(")==bool(d.get("reference")),key
        result[key]=(host,points,text)
    assert result.keys()==native.keys()
    register={}
    cells={}
    for entity in model.query("TEXT"):
        if entity.has_xdata("AXIS_REGISTER"):
            key,fid,value,waiting=[t.value for t in entity.get_xdata("AXIS_REGISTER")]
            assert key not in register
            register[key]=(fid,value,waiting,entity.dxf.text,"".join(t.value for t in entity.get_xdata("AXIS_BREP")))
        if entity.has_xdata("AXIS_CELL"):
            page,r,c,_=[t.value for t in entity.get_xdata("AXIS_CELL")]
            assert (page,r,c) not in cells
            wall=[t.value for t in entity.get_xdata("AXIS_HOLE")] if entity.has_xdata("AXIS_HOLE") else []
            cells[page,r,c]=entity.dxf.text,wall
    for d in e["tabulated"]+e["deferred"]:
        if d["id"] not in register:
            assert not d.get("tabulated") and not register
            continue
        fid,value,waiting,_,payload=register[d["id"]]
        assert (fid,waiting,payload)==(d["fid"],int(not d.get("tabulated",False)),proof(d))
        assert abs(value-d["value"])<.0002
    assert not register or len(register)==len(e["tabulated"])+len(e["deferred"])
    count=Counter()
    for row in e["coordinates"]:
        p=row["page"]
        count[p]+=1
        r=count[p]
        assert cells[p,r,1]==(row["source"],[r,row["source"],row["axis"],row["dia"],row["low"],row["high"],*row["faces"]])
    assert len(cells)==9*(sum(count.values())+len(count))
    return result,register,cells


def verify_native(rows,e,points):
    native=unique(e["native"])
    handles=set()
    deviation=0.
    for row in rows:
        key,fid,other,typ,val,xyz,handle,text,raw=row.split("\t")
        assert handle not in handles
        handles.add(handle)
        d=native.pop(key)
        assert members(d)==[fid,*([*other.split(",")] if other else [])] and raw==proof(d),key
        host,expected,display=points[key]
        actual=list(map(float,xyz.split(",")))
        assert typ==host and (text or "<>")==display,(key,typ,text,display)
        delta=max(abs(float(val)-d["value"]),*(abs(a-b) for a,b in zip(actual,expected,strict=True)))
        assert delta<.0002,(key,delta,actual,expected)
        deviation=max(delta,deviation)
    assert not native
    return deviation


def check(folder,web=None,desktop=None):
    name=folder.name
    t,e,c,r=[read(folder/f) for f in ("test.json","engineering.json","core.json","reopened.json")]
    assert t["parsed"] and not t["cache"] and c["state"]=="passed"
    assert sha(folder/"sheet.dwg")==r["dwg_sha256"]
    assert t["sha256"]==sha(next(path for key,path,*_ in cases() if key==name))
    assert t["quality"]==e["quality"]["summary"]
    q=t["quality"]
    assert q["manufacturingCoverage"] is None and not q["linkErrors"] and not q["inventoryErrors"]
    assert len(unique([d for typ in BUCKETS for d in e[typ]]))==q["candidateTotal"]==sum(e["quality"]["inventory"].values())
    assert len(e["native"])==q["nativeTotal"]==t["dimensions"]
    assert len(t["checks"])==len(TRUTH.get(name.removeprefix("REF-"),[])) and all(v["status"]=="ok" for v in t["checks"])
    source=folder
    if web:
        assert read(web/"web.json")["sha256"]==t["sha256"] and read(web/"inspected.json")
        frontend=read(web/"engineering.json")
        for field in ("native","features","overview","quality","coordinates","datum","views",*BUCKETS):
            assert e[field]==frontend[field],(name,field)
        source=web
    points,register,cells=parse_dxf(folder/"sheet.dxf",e)
    if web:
        assert parse_dxf(web/"sheet.dxf",e)==(points,register,cells)
    delta=[verify_native(rows,e,points) for rows in (lines(folder/"import-native.tsv"),r["nativeRows"])]
    conflicts=[]
    bounds=c["labelBounds"]
    assert {b[0] for b in bounds}==set(points)
    for (a,*u),(b,*v) in combinations(bounds,2):
        if a!=b and overlap(u,v):
            conflicts.append([a,b])
    summary=dict(sha256=t["sha256"],pages=t["pages"],dimensions=len(points),checks=len(t["checks"]),
                 inventory=e["quality"]["inventory"],roles=e["quality"]["disposition"],quality=q,
                 coordinates=len(e["coordinates"]),registered=len(register),dwg=r["dwg_sha256"],
                 nativeDelta=max(delta),labelConflicts=conflicts,crossings=[c["host_cross"],r["crossings"]])
    if desktop:
        assert sha(source/"sheet.dxf")==sha(desktop/"sheet.dxf")
        assert (desktop/"sheet.dwg").exists()
        if (desktop/"keep").exists():
            assert sha(desktop/"sheet.dwg")==sha(desktop/("AXIS-"+name+".dwg"))
        for phase in ("import","reopen"):
            delta.append(verify_native(lines(desktop/(phase+"-native.tsv")),e,points))
            remaining=register.copy()
            for row in lines(desktop/(phase+"-register.tsv")):
                key,fid,value,wait,printed,raw=row.split("\t")
                a,b,c0,d,payload=remaining.pop(key)
                assert (a,c0,d,payload)==(fid,int(wait),printed,raw) and abs(b-float(value))<.0002,key
            assert not remaining
            remaining=cells.copy()
            for row in lines(desktop/(phase+"-cells.tsv")):
                pg,rr,col,printed,raw=row.split("\t")
                label,wall=remaining.pop((int(pg),int(rr),int(col)))
                assert printed==label
                if wall:
                    assert all(a==b if isinstance(a,str) else abs(a-float(b))<.0002
                               for a,b in zip(wall,raw.split(","),strict=True))
                else:
                    assert not raw
            assert not remaining
            assert (desktop/(phase+"-detail.png")).stat().st_size>1000
        summary.update(desktopDelta=max(delta[2:]),desktopDWG=sha(desktop/"sheet.dwg"))
    return summary


def run(args):
    assert __debug__
    for field in [v for k,v in vars(args).items() if k!="retry"]+args.retry:
        assert not field or re.fullmatch("[A-Za-z0-9][A-Za-z0-9.-]*",field)
    result=OUT/args.name
    folders=OUT/("public-step-"+args.version)/"cases"
    full=list(sorted(folders.glob("*/test.json")))
    assert {p.parent.name for p in full}=={"gt","gt-small",*("REF-"+k for k in TRUTH)}
    stage={"gt-small":("PH004D",1),"gt":("P1N4",6),"REF-blind":("盲孔深",2),
           "REF-counter":("沉孔深",2),"REF-shaft":("轴段直径",2),"REF-dense":("外形 X",1)}
    if args.live:
        records=lines(OUT/args.live/"live.tsv")
        assert records[-1]=="DONE" and len(records)==2+len(stage)*2
        for name in stage:
            hits=[row.split("\t") for row in records if row.startswith(name+"\t")]
            assert [r[1] for r in hits]==["import","reopen"] and all(r[8]=="True" for r in hits)
        dest=result/"desktop.json"
    else:
        (result/"cases").mkdir(exist_ok=False,parents=True)
        dest=result/"verified.json"
    assert not dest.exists()
    summary={}
    for log in full:
        case=log.parent
        name=case.name
        first=read(case/"core.json")
        for rerun in args.retry:
            retry=OUT/("public-step-"+rerun)/"cases"/name
            if not (retry/"test.json").exists():
                continue
            assert read(case/"engineering.json")==read(retry/"engineering.json")
            assert first["sha256"]==read(retry/"test.json")["sha256"]
            case=retry
        web=OUT/args.web/"cases"/name if name in ("gt","gt-small") else None
        if args.live and name not in stage:
            summary[name]=read(result/"verified.json")[name]
            continue
        desktop=OUT/args.live/"out"/name if args.live else None
        item=summary[name]=check(case,web,desktop)
        item["run"]=case.parents[1].name
        if first["state"]!="passed":
            item["initialFailure"]=first.get("message",first["state"])
        print(name,item["dimensions"],item["labelConflicts"],item["crossings"],flush=True)
        if args.live or name not in stage:
            continue
        focus,page=stage[name]
        e=read(case/"engineering.json")
        target=next(d["id"] for d in e["overview"]+e["dimensions"] if focus in (d["id"],d["label"]))
        layout=result/"cases"/name
        layout.mkdir()
        src=(web or case)/"sheet.dxf"
        shutil.copyfile(src,layout/"sheet.dxf")
        data=dict(dxf=sha(src),focus=page,dimensions=item["dimensions"],pages=item["pages"],register=item["registered"],
                  target=target,keep=bool(web),links={d["id"]:d["fid"] for d in e["native"]})
        (layout/"layout.json").write_text(json.dumps(data,indent=2),encoding="utf-8")
    dest.write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("version")
    p.add_argument("name")
    p.add_argument("--web",required=True)
    p.add_argument("--retry",nargs="+",default=[])
    p.add_argument("--live")
    run(p.parse_args())
