"""Versioned, append-only evaluation. Run as python -m tools.regress VERSION."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor,as_completed

from tools import public_step
from tools.public_step import ROOT,SRC
from engine.sheet import Sheet
from engine.export import export
import ezdxf

TRUTH=json.loads((ROOT/"tools/truth.json").read_bytes())
ORIGINAL=ROOT/".cache"/"originals"
CACHE=ROOT/".cache"/"eval"
DIGEST=hashlib.sha256(b"".join((ROOT/"engine"/f).read_bytes() for f in
        ("geometry.py","features.py","recognition.py","topology.py","views.py","structure.py")
        if (ROOT/"engine"/f).is_file())).hexdigest()[:12]


def cases():
    for name,path in [("gt",ROOT/"samples/gt.step"),("gt-small",ROOT/"samples/gt (1).step"),
                      ("AX-160",ROOT/"samples/AX-160.step"),("TEN",ROOT/"练习样件/TEN.step")]:
        if path.exists():
            yield name,path,"auto",None
    for name in TRUTH:
        yield "REF-"+name,ORIGINAL/(name+".step"),"auto",None
    for report in sorted((ROOT/"out/public-step-r3/cases").glob("*/test.json")):
        r=json.loads(report.read_bytes())
        yield r["id"],SRC/(r["source"]+".step"),r["request"],r["sha256"]


def compare(name,data,sheet,vals):
    checks=[]
    for target in TRUTH.get(name.removeprefix("REF-"),[]) if name.startswith("REF-") else []:
        label,value=target[0],target[-1]
        if len(target)==3:
            found=[f["params"].get(target[1]) for f in data["features"] if f["type"]==label]
        elif label=="分度圆":
            found=[v for v,d in zip(vals,sheet.dims) if "PCD" in d.get("prefix","")]
        else:
            ids={d["id"] for d in sheet.plan if label in d["label"]}
            found=[v for v,d in zip(vals,sheet.dims) if d["id"] in ids]
        ok=any(v is not None and abs(v-value)<.001 for v in found)
        checks.append(dict(target=target,found=found[:12],status="ok" if ok else "wrong" if found else "miss"))
    return checks


def evaluate(task,args):
    name,path,axis,sha=task
    dst=args.base/"cases"/name
    dst.mkdir(parents=True,exist_ok=False)
    start=time.perf_counter()
    row=dict(id=name,request=axis,source=path.name,state="error",type="unclassified",parsed=False)
    try:
        h=hashlib.sha256(path.read_bytes()).hexdigest()
        assert not sha or sha==h,"输入摘要与 R3 不一致"
        row["sha256"]=h
        tmp=(CACHE/args.version if args.fresh else CACHE)/(DIGEST+h[:16]+axis)
        report=tmp/"part.json"
        row["cache"]=report.exists() and not args.fresh
        if not row["cache"]:
            from engine.supervisor import compute
            p=compute(path,tmp,axis,ROOT)
            if p.returncode:
                reason=(p.stderr or p.stdout).decode("utf-8","replace").strip()[-350:]
                if "可量测的实体边界" in reason or "0 个" in reason:
                    row["state"]="no_brep"
                raise ValueError(reason or str(p.returncode))
        data=json.loads(report.read_bytes())
        row.update(parsed=True,axis=data["axis"],size=data["size"],type=data.get("partType","单实体"),
                   features=dict(Counter(f["type"] for f in data["features"])),choices=data["choices"])
        s=Sheet(data,name,"AX-TEST",options={"mode":args.mode})
        export(s,dst)
        if args.version.startswith("eng-"):
            from engine.admission import receipt
            receipt(s,dst,hashlib.sha256(json.dumps(s.options,sort_keys=True).encode()).hexdigest())
        doc=ezdxf.readfile(dst/"sheet.dxf")
        m=doc.modelspace()
        dims=list(m.query("DIMENSION"))
        assert len(dims)==len(s.dims) and len(dims)>=3
        if args.version.startswith("eng-"):
            from tools.drawing_audit import native
            _,audit=native(dst,doc)
            (dst/"dxf-audit.json").write_text(json.dumps(audit,ensure_ascii=False),encoding="utf8")
        vals=[]
        for ent,d in zip(dims,s.dims):
            assert ent.get_geometry_block() is not None
            assert ent.get_xdata("AXIS")[0].value==d["id"]
            value=ent.get_measurement()
            if ent.dimtype==6:
                value=abs(value[int(d["vertical"])])
            assert abs(value-d["value"])<.0002,(d["id"],value,d["value"])
            vals.append(round(value,6))
        assert (dst/"sheet.pdf").read_bytes().startswith(b"%PDF")
        assert (dst/"sheet.svg").stat().st_size>500
        checks=compare(name,data,s,vals)
        row.update(tableRows=len(s.rows),views=s.views,projectionFallback=data.get("fallback",[]),
                   state="exported",dimensions=len(dims),entities=len(m),leaders=sum(d.dimtype==3 for d in dims),
                   pages=len(s.pages),values=vals,checks=checks,nativeKinds=dict(Counter(d["kind"] for d in s.dims)),
                   quality=getattr(s,"quality",{}).get("summary",{}),deferred=len(s.deferred),
                   sections=len(data.get("cuts",[]))+int(bool(data["section"])))
    except Exception as ex:
        if isinstance(ex,TimeoutError):row["state"]="timeout"
        if "需要 1 个实体" in str(ex) and row["state"]=="error":row["state"]="multiple"
        import traceback
        row.update(message=f"{type(ex).__name__} {ex} @{traceback.extract_tb(ex.__traceback__)[-1].lineno}")
    row["seconds"]=round(time.perf_counter()-start,3)
    (dst/"test.json").write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding="utf-8")
    return row


def host(task,args):
    dst=args.base/"cases"/task[0]
    row=json.loads((dst/"test.json").read_bytes())
    if row["state"]=="exported":
        if (dst/"sheet.dwg").exists():
            raise FileExistsError(dst)
        row=public_step.host(row,args)
        (dst/"core.json").write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding="utf-8")
    return row


def run():
    p=argparse.ArgumentParser()
    p.add_argument("version",type=str)
    p.add_argument("--only",nargs="+")
    p.add_argument("--workers",type=int,default=1)
    p.add_argument("--fresh",action="store_true")
    p.add_argument("--mode",choices=["standard","detail","compact"],default="standard")
    p.add_argument("--host",action="store_true")
    p.add_argument("--plugin",type=Path,default=ROOT/"bin/Release/Axis.AutoCAD.dll")
    p.add_argument("--template",type=Path,default=Path.home()/"AppData/Local/Autodesk/AutoCAD 2023/R24.2/chs/Template/acadiso.dwt")
    p.add_argument("--acad",type=Path,default=Path(os.environ.get("AutoCADDir","."))/"accoreconsole.exe")
    args=p.parse_args()
    assert __debug__ and re.fullmatch("v[0-9][a-z0-9.-]+",args.version)
    args.base=ROOT/"out"/("public-step-"+args.version)
    public_step.BASE=args.base
    public_step.CACHE.mkdir(exist_ok=True,parents=True)
    work=[t for t in cases() if not args.only or t[0] in args.only]
    assert work and (not args.only or set(args.only)=={w[0] for w in work})
    assert len(work)==len(set(w[0] for w in work))
    filename="core.json" if args.host else "test.json"
    work=[t for t in work if not (args.base/"cases"/t[0]/filename).exists()]
    print(len(work),"remaining",args.base.name,flush=True)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        pending=[pool.submit(host if args.host else evaluate,t,args) for t in work]
        for done in as_completed(pending):
            r=done.result()
            bad=[c["target"] for c in r.get("checks",[]) if c["status"]!="ok"]
            print(r["id"],r["state"],r.get("pages"),r.get("dimensions"),bad,r.get("message","")[-180:],flush=True)


if __name__=="__main__":
    run()
