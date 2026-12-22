"""Inspect HLR recommendations without changing previously exported directions."""
from tools.regress import ROOT, DIGEST, cases, CACHE
from tools.benchmark import REFERENCES
from app.view_review import review
from pathlib import Path
import json
import hashlib
import argparse


def run(path):
    rows={}
    valid=0
    total=0
    changed=[]
    for name,source,axis,_ in cases():
        key=DIGEST+hashlib.sha256(source.read_bytes()).hexdigest()[:16]+axis
        part=CACHE/"v2.0-final"/key/"part.json"
        if not part.exists():
            assert name=="FTC08-T"
            continue
        data=json.loads(part.read_bytes())
        result=review(data)
        assert len({r["axis"][-1] for r in result})==3
        assert all(0<=r["free"]<=1 and 0<=r["symmetry"]<=1 for r in result)
        rows[name]={"selected":data["axis"],"request":axis,"ranking":result}
        if axis=="auto" and result[0]["axis"]!=data["axis"]:
            changed.append(name)
        if name.startswith("REF-"):
            total+=1
            valid+=result[0]["axis"] in REFERENCES[name[4:]][1]
    assert len(rows)==90 and total==26
    with path.open("x",encoding="utf-8") as stream:
        json.dump(rows,stream,indent=2,ensure_ascii=False)
    print(len(rows),"three-axis inspections.",valid,"/",total,"allowed directions. Alternatives:",changed)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("result",type=Path)
    run(p.parse_args().result)
