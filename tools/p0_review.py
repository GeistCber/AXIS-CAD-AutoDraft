"""Stage two real, same-scale comparison sheets. Never execute an untrusted checkout."""
from pathlib import Path
from types import SimpleNamespace
from itertools import combinations
import argparse
import json
import subprocess
import sys

from tools.compact_review import read, sha, package, native, overlap, dxf, pdf, ROOT
from tools.regress import DIGEST, CACHE, Sheet


# Use the baseline's own renderer in a separate interpreter, without loading
# two versions of the engine in one process. Only paper primitives cross over.
BASELINE = """
from tools.regress import Sheet, CACHE, DIGEST
import json,sys
p=CACHE/sys.argv[1]/(DIGEST+sys.argv[2][:16]+'auto')/'part.json'
book=Sheet(json.loads(p.read_bytes()),sys.argv[3],'AX-TEST',options={'mode':'standard'})
page=book.pages[int(sys.argv[4])-1]
print(json.dumps(dict(scale=page.scale,factor=page.factor,objects=page.objects,dims=page.dims,
                      cells=getattr(page,'cells',[]),native=book.dims)))
"""


def stage(out,key,path,dims,n,register,focus):
    package(out,key,path,dims,n,register,focus=focus)
    p=out/key/"layout.json"
    info=read(p)
    info["links"]={d["id"]:d["fid"] for d in dims}
    assert len(info["links"])==len(dims)
    p.write_text(json.dumps(info,indent=2),encoding="utf-8")


def audit(folder,old,web):
    a,b=[read(p/"test.json") for p in (old,folder)]
    assert a["sha256"]==b["sha256"]==read(web/"web.json")["sha256"]
    assert not b["cache"] and a["axis"]==b["axis"] and a["pages"]>=b["pages"]
    prev,e,w=[read(p/"engineering.json") for p in (old,folder,web)]
    for k in ("native","dimensions","features","covered","tabulated","deferred","hidden","quality"):
        assert w[k]==e[k],k
    before,after=native(prev["native"]),native(e["native"])
    assert all(after[k][1:]==value[1:] for k,value in before.items())
    fixed={k:[v[0],after[k][0]] for k,v in before.items() if after[k][0]!=v[0]}
    records={x["id"]:x for x in e["features"]}
    for k,(_,new) in fixed.items():
        assert records[new].get("hole") and records[new]["faces"]
    q=e["quality"]
    summary=q["summary"]
    items=[d for key in ("dimensions","tabulated","covered","deferred","hidden") for d in e[key]]
    assert len(items)==len({d["id"] for d in items})==summary["candidateTotal"]==sum(q["inventory"].values())
    assert sum(q["featureStates"].values())==len(records)
    assert not any(summary[k] for k in ("errors","duplicate","conflicts","linkErrors"))
    assert all(d["need"] and d["reason"] and set(d["refs"])<=records.keys() for d in items)
    assert all({x["fid"] for x in d["evidence"]}==set(d["refs"]) for d in e["covered"])
    assert all(d["need"] not in ("manual","key") for d in e["deferred"]+e["tabulated"])
    check,saved=[read(folder/file) for file in ("core.json","reopened.json")]
    assert check["state"]=="passed" and not check["host_cross"] and not saved["crossings"]
    assert saved["dwg_sha256"]==sha(folder/"sheet.dwg")
    assert check["max_error"]<.0002 and saved["max_error"]<.0002
    labels=check["labelBounds"]
    assert set(l[0] for l in labels)==set(after)
    for (k,*box),(j,*box2) in combinations(labels,2):
        assert not overlap(box,box2),(k,j,box,box2)
    return dict(sha256=b["sha256"],before=len(before),after=len(after),pages=b["pages"],
                corrected=fixed,added={k:v for k,v in after.items() if k not in before},
                inventory=q["inventory"],featureStates=q["featureStates"],summary=summary,
                dwg=saved["dwg_sha256"],reopened=saved["linkReport"],maxError=saved["max_error"])


def check_failures(source,record):
    """Exercise failures in a disposable in-memory sheet, never in a submitted file."""
    from engine.quality import inspect
    from engine.necessity import table_evidence
    uid=record["dimensions"][0]["id"]
    bore=next(d["id"] for d in record["overview"] if d["label"].startswith("孔径"))
    book=Sheet(read(source),"Review","AX-TEST",options={"mode":"standard",
              "edits":{k:{"hide":True} for k in (uid,bore)}})
    assert not {uid,bore} & {d["id"] for d in book.dims}
    assert book.quality["summary"]["hidden"]==2 and book.quality["inventory"]["hidden"]==1
    sample=next(d for d in book.covered if d["label"]=="孔段跨度")
    depth={**sample,"label":"孔深"}
    wrong={**sample,"value":sample["value"]+1}
    test=SimpleNamespace(data=book.data,rows=book.rows,pages=book.pages,
                         covered=[],deferred=[depth,wrong])
    table_evidence(test)
    assert test.deferred==[depth,wrong] and not test.covered
    next(d for d in book.dims if d.get("group"))["fid"]="F0001"
    book.deferred.append(book.plan[0])
    errors=inspect(book)["codes"]
    assert errors["link"] and errors["inventory"]


def run(args):
    assert __debug__
    target=ROOT/"out"/args.dest
    out=target/"cases"
    out.mkdir(parents=True,exist_ok=False)
    report={}
    for key,focus in [("gt",4),("gt-small",1)]:
        old=args.baseline/"out"/("public-step-"+args.old)/"cases"/key
        folder=ROOT/"out"/("public-step-"+args.new)/"cases"/key
        web=ROOT/"out"/args.web/"cases"/key
        rec=report[key]=audit(folder,old,web)
        print(key,rec["corrected"],rec["inventory"],flush=True)
        source=CACHE/args.new/(DIGEST+rec["sha256"][:16]+"auto")/"part.json"
        if key=="gt-small":
            check_failures(source,read(folder/"engineering.json"))
        data=read(source)
        book=Sheet(data,key,"AX-TEST",options={"mode":"standard"})
        result=subprocess.check_output([sys.executable,"-B","-c",BASELINE,args.old,rec["sha256"],key,str(focus)],
                                       cwd=args.baseline)
        original=SimpleNamespace(**json.loads(result))
        original.objects=[tuple(obj) for obj in original.objects]
        pair=[original,book.pages[focus-1]]
        assert pair[0].scale==pair[1].scale
        for i,(version,root,rendered) in enumerate([("Before",old,original.native),("P0",folder,book.dims)]):
            e=read(root/"engineering.json")
            assert native(rendered)==native(e["native"])
            n=read(root/"test.json")["pages"]
            stage(out,key+"-"+version,root/"sheet.dxf",e["native"],n,len(e["tabulated"])+len(e["deferred"]),focus)
            page=pair[i]
            note=("原版" if not i else "P0")+"   /   "+str(len(rendered))+" 原生尺寸"
            if key=="gt-small":
                note+="   ·   H04 → "+native(rendered)["PH004D"][0]
            page.objects.append(("text","CUT",(302,16,note,3.9,"middle",0,True),0))
            for d in page.dims:
                d["id"]=version+"-"+d["id"]
        drawing=SimpleNamespace(pages=pair,scale=pair[0].scale,title=key,papersize=(420,297))
        comparison=target/("P0-Pair-"+key+".dxf")
        dxf(drawing,comparison)
        pdf(drawing,comparison.with_suffix(".pdf"))
        stage(out,comparison.stem,comparison,[d for p in pair for d in p.dims],2,0,0)
    (target/"verified.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("baseline",type=Path,help="Trusted local checkout at the previous commit")
    p.add_argument("--old",default="v2.0-grouped")
    p.add_argument("--new",default="v2.0-p0fresh")
    p.add_argument("--web",default="p0-webfresh")
    p.add_argument("--dest",default="p0-compare")
    run(p.parse_args())
