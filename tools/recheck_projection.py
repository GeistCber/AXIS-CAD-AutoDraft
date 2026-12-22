"""Recompute QA from the exact STEP caches after a review-only change.

Demand byte-identical DXF blocks and entities relative to the verified run
and check every printed candidate, witness and QA event outside the new rule.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

from engine.export import export
from engine.sheet import Sheet
from tools.p0_crosscheck import OUT, read, sha
from tools.regress import CACHE, DIGEST, TRUTH, cases


def drawing(path):
    raw=path.read_bytes()
    sections=[s for s in re.split(rb"SECTION\r?\n",raw)
              if re.match(rb"\s*2\s+(BLOCKS|ENTITIES)\r?\n",s)]
    assert len(sections)==2
    return [hashlib.sha256(s).hexdigest() for s in sections]


def run(version, verified, dest, previous_web, web):
    assert __debug__
    archive=read(OUT/verified/"desktop.json")
    assert set(archive)=={"gt","gt-small",*("REF-"+k for k in TRUTH)}
    target=OUT/dest
    target.mkdir(exist_ok=False)
    records={}
    for name,path,axis,_ in cases():
        if name not in archive:
            continue
        original=archive[name]
        assert original["sha256"]==sha(path)
        folder=OUT/original["run"]/"cases"/name
        assert sha(folder/"sheet.dwg")==original["dwg"]
        key=DIGEST+original["sha256"][:16]+axis
        data=read(CACHE/version/key/"part.json")
        result=target/"cases"/name
        book=Sheet(data,name,"AX-TEST",options={"mode":"standard"})
        export(book,result)
        original_json=read(folder/"engineering.json")
        new=read(result/"engineering.json")
        q=new["quality"]
        old=original_json["quality"]
        prior=[e for e in q["issues"] if e["code"]!="sameProjection"]
        assert prior==old["issues"],name
        assert all(q[t]==old[t] for t in ("inventory","disposition","overviewRoles","ledger","merged"))
        for field in new.keys() | original_json.keys():
            if field!="quality" and field!="features":
                assert new[field]==original_json[field],(name,field)
        changes=[e for e in q["issues"] if e["code"]=="sameProjection"]
        assert q["summary"]["projectionMatches"]==len(changes)
        for a,b in zip(new["features"],original_json["features"],strict=True):
            if a!=b:
                assert changes and a["status"]=="review" and dict(a,status=b["status"])==b
        for k,v in old["summary"].items():
            if k not in ("review","result","complete","tableOnly"):
                assert q["summary"][k]==v,(name,k)
        assert q["summary"]["review"]==old["summary"]["review"]+len(changes)
        record=records[name]=dict(sha256=original["sha256"],matches=changes,summary=q["summary"],
                                  dxf=drawing(result/"sheet.dxf"))
        assert record["dxf"]==drawing(folder/"sheet.dxf"),name
        assert sha(folder/"sheet.svg")==sha(result/"sheet.svg"),name
        if name in ("gt","gt-small"):
            before,after=[OUT/w/"cases"/name for w in (previous_web,web)]
            assert sha(before/"sheet.dxf")==read(OUT/verified/"cases"/name/"layout.json")["dxf"]
            assert read(after/"web.json")["sha256"]==original["sha256"] and read(after/"inspected.json")
            browser=read(after/"engineering.json")
            for key in ("features","quality","native","dimensions","overview","deferred","covered","hidden","tabulated","coordinates"):
                assert browser[key]==new[key],(name,key)
            record["webDxf"]=drawing(after/"sheet.dxf")
            assert record["webDxf"]==drawing(before/"sheet.dxf"),name
            assert sha(before/"sheet.svg")==sha(after/"sheet.svg"),name
        print(name,len(changes),flush=True)
    assert set(records)==set(archive)
    (target/"projection.json").write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding="utf-8")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("version","verified","dest","previous_web","web"):
        p.add_argument(name)
    args=p.parse_args()
    assert all(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]*",s) for s in vars(args).values())
    run(**vars(args))
