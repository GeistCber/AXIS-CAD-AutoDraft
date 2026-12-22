"""Compare a fresh STEP run against the local frozen product and stage native desktop files."""
from pathlib import Path
from types import SimpleNamespace
import argparse
from itertools import combinations
import hashlib
import json
import re
import shutil
import ezdxf

from engine.sheet import Sheet
from engine.export import dxf, pdf
from engine.quality import overlap
from tools.regress import ROOT, CACHE, DIGEST, cases


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def witnesses(record):
    items = [d for name in ("dimensions","tabulated","deferred","hidden") for d in record.get(name,[])]
    keyed = {d["id"]:{key:d.get(key) for key in ("a","b","axis","fid","kind","value","label","refs","center")} for d in items}
    assert len(keyed)==len(items)
    return keyed


def native(items):
    result = {d["id"]:(d["fid"], d["kind"], round(d["value"],5)) for d in items}
    assert len(result)==len(items)
    return result


def compare(old, new, web=None, host=True):
    a,b = [read(p/"test.json") for p in (old,new)]
    assert a["sha256"]==b["sha256"] and a["axis"]==b["axis"]
    old_data, data = [read(p/"engineering.json") for p in (old,new)]
    assert witnesses(old_data)==witnesses(data)
    assert native(old_data["native"]).items()<=native(data["native"]).items()
    assert old_data["views"]==data["views"] and old_data["paper"]==data["paper"]
    assert old_data["datum"]==data["datum"]
    def positions(record):
        return [{k:v for k,v in r.items() if k not in ("page","location")} for r in record["coordinates"]]
    assert positions(old_data)==positions(data)
    assert b["pages"]<=a["pages"]
    assert all(1<=d["ledger"]["page"]<=b["pages"] for d in data["deferred"])
    q=b["quality"]
    assert not any(q[k] for k in ("conflicts","duplicate","errors","overlaps","outside")),q
    assert q["missing"]<=a["quality"]["missing"]
    assert q["candidateTotal"]==a["quality"]["candidateTotal"]
    if web:
        w=read(web/"engineering.json")
        assert w["native"]==data["native"] and w["quality"]["summary"]==q
        assert witnesses(w)==witnesses(data) and w["tabulated"]==data["tabulated"]
    if host:
        check=read(new/"core.json")
        saved=read(new/"reopened.json")
        assert check["state"]=="passed" and not check["host_cross"] and not saved["crossings"]
        assert check["max_error"]<.0002 and saved["max_error"]<.0002
        assert saved["dwg_sha256"]==sha(new/"sheet.dwg")
        labels=check["labelBounds"]
        assert set(l[0] for l in labels)==set(native(data["native"]))
        for (k,*box),(j,*box2) in combinations(labels,2):
            assert not overlap(box,box2),(k,j,box,box2)
    return dict(beforePages=a["pages"],pages=b["pages"],beforeNative=a["dimensions"],native=b["dimensions"],
                beforeDeferred=a["deferred"],deferred=b["deferred"],tabulated=len(data["tabulated"]),
                review=q["review"],nativePreserved=True,totalCandidates=len(witnesses(data)),
                coordinates=len(data["coordinates"]),conflicts=q["conflicts"],sha256=b["sha256"])


def package(folder, key, src, expected, pages, count, focus=2):
    dest=folder/key
    dest.mkdir()
    copy=dest/"sheet.dxf"
    shutil.copyfile(src,copy)
    doc=ezdxf.readfile(copy)
    ms=doc.modelspace()
    labels=[d for d in ms.query("TEXT") if d.has_xdata("AXIS_REGISTER")]
    assert len(labels)==count
    dims=list(ms.query("DIMENSION"))
    measured={d.get_xdata("AXIS")[0].value:d.get_measurement() for d in dims}
    assert len(dims)==len(measured)==len(expected)
    assert all(abs(measured[d["id"]]-d["value"])<.0002 for d in expected)
    result=dict(focus=focus,pages=pages,dimensions=len(dims),register=count,dxf=sha(copy))
    (dest/"layout.json").write_text(json.dumps(result,indent=2),encoding="utf-8")


def run(version,name,web):
    target=ROOT/"out"/name
    folder=target/"cases"
    assert not target.exists()
    folder.mkdir(parents=True)
    report={}
    for key,path,axis,_ in cases():
        if key not in ("gt","gt-small"):
            continue
        old=ROOT/"out/public-step-v2.0-product/cases"/key
        new=ROOT/"out"/("public-step-"+version)/"cases"/key
        t=read(new/"test.json")
        assert t["sha256"]==sha(path) and not t["cache"]
        report[key]=compare(old,new,ROOT/"out"/web/"cases"/key if web else None)
        source=CACHE/version/(DIGEST+sha(path)[:16]+axis)/"part.json"
        data=read(source)
        pair=[]
        for base,layout,label in ((old,"legacy","V200"),(new,"grouped","Grouped")):
            record=read(base/"engineering.json")
            book=Sheet(data,key,"AX-TEST",options={"mode":"standard","layout":layout})
            assert len(book.pages)==read(base/"test.json")["pages"]
            assert native(book.dims)==native(record["native"])
            count=sum(len(getattr(page,"register",{})) for page in book.pages)
            package(folder,key+"-"+label,base/"sheet.dxf",book.dims,len(book.pages),count)
            # Rebuild page 2 on precisely the same projection at the same scale.
            # Namespace comparison IDs only, keeping full drawings untouched.
            page=book.pages[1]
            for d in page.dims:
                d["id"]=label+"-"+d["id"]
            page.text(295,16,("V2.0.0   /   原布局" if layout=="legacy" else "优化分支   /   按特征合并")+
                      f"     {len(book.pages)} 页   ·   {len(book.dims)} 尺寸",4,"CUT","middle",bold=True)
            pair.append(page)
        assert pair[0].scale==pair[1].scale
        drawing=SimpleNamespace(pages=pair,scale=pair[0].scale,title=key,papersize=(420,297))
        comparison=target/("Pair-"+key+".dxf")
        dxf(drawing,comparison)
        pdf(drawing,comparison.with_suffix(".pdf"))
        package(folder,"Pair-"+key,comparison,[d for p in pair for d in p.dims],2,0,focus=0)
        print(key,report[key],flush=True)
    assert len(report)==2
    (target/"verified.json").write_text(json.dumps(report,indent=2),encoding="utf-8")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("version")
    p.add_argument("name")
    p.add_argument("--web")
    args=p.parse_args()
    assert __debug__ and all(re.fullmatch("[A-Za-z0-9.-]+",v) and not v.startswith(".") for v in (args.version,args.name,args.web or "none"))
    run(args.version,args.name,args.web)
