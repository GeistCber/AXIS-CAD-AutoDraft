"""Stable witness IDs, chain constraints, priorities and persistent manual edits."""
from collections import defaultdict
import hashlib
import json
import math
from .planning import VIEWS


def identity(d):
    key=[d[k] for k in ("fid","label","axis","kind","a","b")]
    return "D"+hashlib.sha256(json.dumps(key).encode()).hexdigest()[:9].upper()


def choose(book,items,opts):
    manual=opts.get("edits",{})
    book.suppressed=[]
    book.chain=[]
    book.ignored=[]
    book.merged=[]
    kept={}
    for d in items:
        d["id"]=identity(d)
        edit=manual.get(d["id"],{})
        if not isinstance(edit,dict):
            raise ValueError("标注参数需为对象")
        d["manual"]=bool(edit)
        if edit.get("view") in d["views"]:
            d["view"]=edit["view"]
        delta=float(edit.get("offset",0))
        if not math.isfinite(delta) or abs(delta)>90:
            raise ValueError("标注偏移需在 ±90 图纸毫米内")
        d["offset"]=delta/book.factor
        if edit.get("hide"):
            book.suppressed.append(d)
            continue
        k=d["axis"]
        v=d["value"]
        tag=d["label"]
        # Merge coordinates on the exact same datum line. Group repeated radii/diameters
        # and equal spans only when their geometric role and support agree.
        key=(tag,k,round(v,4),d.get("prefix"))
        if k is not None:
            ends=tuple(sorted((round(d["a"][k],4),round(d["b"][k],4))))
            if d["category"]=="定位":
                key=("location",k,ends,d.get("prefix"))
            elif tag not in ("倒角投影","倒角","薄壁厚"):
                key+=(ends,)
        if d["kind"]=="angle":
            key+=(d["startAngle"],d["view"])
        if d["manual"]:
            key+=(d["id"],)
        if key in kept:
            base=kept[key]
            if d["fid"] not in base["refs"]:
                base["refs"].append(d["fid"])
            book.merged.append(dict(source=d["id"],target=base["id"]))
            continue
        kept[key]=d
    priority={"定位":30,"定形":20,"孔系":15,"结构":25,"参考":60}
    byid={f["id"]:f for f in book.data["features"]}
    def rank(d):
        f=byid[d["fid"]]
        if d["manual"]:
            return -1
        if d["category"]=="定位" and f.get("group"):
            return 9
        if f.get("prism") or f["type"] in ("圆柱沉孔","轴段","盲孔"):
            return 12
        return priority[d["category"]]+(15 if f["review"] else 0)
    chosen=sorted(kept.values(),key=rank)
    for d in chosen:
        d["priority"]=rank(d)
    # Endpoints are coordinates along each axis. Closing a path flags a dependent measure.
    roots=defaultdict(dict)
    def root(m,i):
        while m.setdefault(i,i)!=i:
            i=m[i]
        return i
    for d in chosen:
        k=d["axis"]
        if k is None or d["category"] not in ("定位","结构"):
            continue
        m=roots[k]
        a,b=[root(m,round(d[t][k],4)) for t in ("a","b")]
        if a==b:
            d["reference"]=True
            d["category"]="参考"
            book.chain.append(d["id"])
        else:
            m[b]=a
    book.ignored=[key for key in manual if key not in {d["id"] for d in items} and not key.startswith("P")]
    return chosen


def distribute(batches,limit):
    # Round-robin views within a priority band so that a dense plan cannot starve the section.
    ordered=[]
    count=defaultdict(int)
    for view,items in batches:
        priority=min(d["priority"] for d in items)
        ordered.append((priority+count[view]*4,view,items))
        count[view]+=1
    ordered.sort(key=lambda b:b[0])
    return [(v,items) for _,v,items in ordered[:limit]]
