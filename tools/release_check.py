"""Reconcile immutable desktop and batch artifacts. Run with the Python that has fitz and PIL."""
from collections import Counter
import argparse
import csv
import hashlib
import json
from pathlib import Path

import fitz
from PIL import Image
from tools.benchmark import assess
from tools.public_review import SIZES, HOLES


ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"out"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def holes(folder):
    with (folder/"holes.csv").open(encoding="utf-8-sig",newline="") as fp:
        return list(csv.DictReader(fp))


def public_checks(cases):
    for code,size in SIZES.items():
        vals=read(cases/code/"test.json")["values"][:3]
        assert all(abs(v-e)<.001 for v,e in zip(sorted(vals), sorted(size))),code
    for code,expected in HOLES.items():
        found=Counter(float(row["直径/mm"]) for row in holes(cases/code))
        assert found==dict(expected), (code,expected,found)
    positions={(float(t["X/mm"]),float(t["Y/mm"])):float(t["直径/mm"]) for t in holes(cases/"FLANGE")}
    assert positions.pop((0,0))==40 and positions=={(x,y):9 for x in (-38,38) for y in (-38,38)}
    for code in ("CTC04-A","CTC04-B","CTC04-P"):
        assert sum(float(r["直径/mm"])==14 for r in holes(cases/code))==30,code
    for code in ("FTC09-A","FTC09-B","STC09-B"):
        assert any(float(r["直径/mm"])==19.05 for r in holes(cases/code)),code
    assert len(holes(cases/"CTC02-B-X"))==26
    for code in ("HS01","WELD","ANGLE"):
        assert read(cases/code/"test.json")["axis"]=="Z" and holes(cases/code)
    print(cases.parent.name,"public dimensions, hole sets, flange, 30-hole, 0.750 inch and X-view references OK")


def desktop(web,live,cases):
    # Each input must come from an actual browser bundle and match the current STEP hash.
    root=OUT/live
    lines=(root/"live.tsv").read_text("utf-8-sig").splitlines()
    assert lines[0].startswith("AutoCAD desktop\t24.2.") and lines[-1]=="DONE"
    assert sha(root/"bin/Release/Axis.AutoCAD.dll")==sha(ROOT/"bin/Release/Axis.AutoCAD.dll")
    records={}
    for line in lines[1:-1]:
        key,phase,n,link,kind,handle,value,error,selected,doc=line.split("\t")
        assert selected=="True" and float(error)<.0002 and handle and link
        info=read(OUT/web/"cases"/key/"web.json")
        folder=root/"out"/key
        assert int(n)==info["dimensions"]
        raw=read(cases/key/"engineering.json")
        web_data=read(OUT/web/"cases"/key/"engineering.json")
        assert raw["native"]==web_data["native"] and raw["quality"]["summary"]==info["quality"],key
        assert info["dxf"]==sha(folder/"sheet.dxf")==sha(OUT/web/"cases"/key/"sheet.dxf")
        assert info["sha256"]==read(cases/key/"test.json")["sha256"]
        assert (folder/"sheet.dwg").read_bytes()[:6]==b"AC1032"
        if phase=="reopen":
            # Original absolute log paths must never redirect an offline check
            # to another installation. Resolve the logged drawing in this copy.
            original=Path(doc)
            assert original.name in ("sheet.dwg","AXIS-"+key+".dwg")
            assert original.parent.parts[-4:]==folder.parts[-4:]
            assert sha(folder/original.name)==sha(folder/"sheet.dwg")
        for name in (phase+"-detail","immediate" if phase=="import" else "opened"):
            with Image.open(folder/(name+".png")) as im:
                assert im.width>600 and im.getbbox() and len(im.getcolors(65536) or [])>=2
        records.setdefault(key,{})[phase]=(n,link,kind,value)
    for key,row in records.items():
        assert row["import"]==row["reopen"]
    print(live,"desktop checks",len(records),"drawings")
    return records


def batch(cases):
    public_checks(cases)
    old=OUT/"public-step-r3/cases"
    public_checks(old)
    summary=Counter()
    types=Counter()
    ref=Counter()
    samples={}
    errors=[]
    for report in sorted(cases.glob("*/test.json")):
        c=report.parent
        t=read(report)
        key=t["id"]
        assert not t["cache"] and key==c.name
        if (old/key).exists():
            baseline=read(old/key/"test.json")
            assert baseline["sha256"]==t["sha256"] and baseline["request"]==t["request"]
        if t["state"]=="no_brep":
            assert key=="FTC08-T" and not t["parsed"] and not (c/"sheet.dwg").exists()
            continue
        assert t["parsed"] and t["state"]=="exported",key
        core=read(c/"core.json")
        reopened=read(c/"reopened.json")
        assert reopened["dwg_sha256"]==sha(c/"sheet.dwg")
        n=t["dimensions"]
        assert core["state"]=="passed" and reopened["dimensions"]==n
        assert f"AXIS_GRAPHICS ready={n}/{n}" in core["log"]
        assert f"AXIS_LINKS linked={n} live={n} errors=0" in reopened["linkReport"]
        assert core["host_cross"]==0 and reopened["crossings"]==0
        assert sum(t["nativeKinds"].values())==n
        types.update(t["nativeKinds"])
        errors.extend([reopened["max_error"],core["max_error"]])
        record=read(c/"engineering.json")
        assert len({x["id"] for x in record["native"]})==n
        assert all(abs(x["value"]-value)<.0002 for x,value in zip(record["native"],t["values"]))
        q=t["quality"]
        assert q==record["quality"]["summary"]
        assert not (q["conflicts"] or q["errors"] or q["duplicate"]),key
        assert not any(e["level"]=="missing" and e["code"]!="deferred" for e in record["quality"]["issues"]),key
        for d in record["deferred"]:
            assert 1<=d["ledger"]["page"]<=t["pages"]
        if key in ("BOX905","BOX907"):
            # A longitudinal main view needs the diameters from both axial segments.
            labels=[d["value"] for d in record["dimensions"] if d["label"]=="侧孔孔径"]
            assert all(any(abs(x-y)<.001 for x in labels) for y in (3.5687,4.0894))
        for d in record["dimensions"]+record["deferred"]:
            assert d["label"]!="矩形凸台深"
        checks,scope=assess(t,False)
        assert all(v["status"]=="ok" for v in checks),key
        if key.startswith("REF-"):
            assert scope["axisJudgement"] is True
            ref.update(dict(dim=sum(len(v["target"])==2 for v in checks),
                       attributes=sum(len(v["target"])==3 for v in checks),expected=scope["scopeExpected"],
                       matched=scope["scopeMatched"],found=scope["scopeFound"],models=1))
        with fitz.open(c/"sheet.pdf") as pdf:
            assert pdf.page_count==t["pages"]
            for page in pdf:
                assert all(abs(x*25.4/72-y)<.05 for x,y in zip((page.rect.width,page.rect.height),(420,297)))
                assert "AXIS" in page.get_text(), (key,page.number)
        summary.update({k:v for k,v in q.items() if type(v) is int})
        summary.update(dict(dimensions=n,pages=t["pages"],historical=n if (old/key).exists() else 0,
                            drawings=1,deferred=t["deferred"],coordinates=t["tableRows"]))
        samples[key]=t
    assert len(samples)==90 and len(list(cases.glob("*/test.json")))==91
    assert ref["dim"]==145 and ref["attributes"]==15 and ref["models"]==26
    assert max(errors)<.0002
    print("Combined",summary)
    print("Limited reference scope",ref)
    print("Native",types,"max numeric delta",max(errors))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--version",default="v2.0-product")
    p.add_argument("--desktop",nargs=2,action="append",metavar=("WEB","LIVE"))
    p.add_argument("--desktop-only",action="store_true")
    args=p.parse_args()
    assert __debug__
    folder=OUT/("public-step-"+args.version)/"cases"
    if not args.desktop_only:
        batch(folder)
    if args.desktop:
        all_rows={}
        for web,live in args.desktop:
            all_rows.update(desktop(web,live,folder))
        assert len(all_rows)>=10 and {"gt","gt-small","AX-160","REF-shaft","REF-slot"}<=set(all_rows)
        for code,row in all_rows.items():
            assert int(row["import"][0])==read(folder/code/"test.json")["dimensions"],code
        print("Distinct desktop",len(all_rows),sum(int(r["import"][0]) for r in all_rows.values()),"native dimensions")
