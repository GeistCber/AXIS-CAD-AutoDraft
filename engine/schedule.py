"""Stable witness IDs, chain constraints, priorities and persistent manual edits."""
from collections import defaultdict
import hashlib
import json
import math
from .topology import AXES


def identity(d):
    key=[d[k] for k in ("fid","label","axis","kind","a","b")]
    return "D"+hashlib.sha256(json.dumps(key).encode()).hexdigest()[:9].upper()


def merge_key(d,f):
    """Keep units, direction, feature role and the actual supporting geometry.

    Same-valued dimensions alone do not establish a repeated feature. In
    particular an angle on an unrelated cone is not a member of a hole array.
    """
    k=d["axis"]
    tag=d["label"]
    p=f["params"]
    if d["manual"] or d.get("indexColumn"):
        return ("individual",d["id"])
    ends=tuple(sorted((d["a"][k],d["b"][k]))) if k is not None else ()
    key=(tag,k,d["kind"],d["value"],d.get("prefix"),f["axis"])
    if d["category"]=="定位" and f.get("hole") and tag.startswith("孔位 "):
        # One projected datum coordinate can serve several coaxial bores.
        return key+("datum",ends,d["view"])
    key+=(f["type"],bool(f["review"]))
    if f.get("hole"):
        return key+("bore",p["dia"],p["lo"],p["hi"],f.get("group"),ends)
    if "r0" in p:
        return key+("cone",p["r0"],p["r1"],p["lo"],p["hi"])
    if f["type"] in ("内圆角","外圆角"):
        return key+("blend",p["R"])
    if f["type"] in ("倒角","斜面"):
        if f["type"]=="倒角" and d.get("prefix")=="C" and p["angle"]==45:
            # A symmetric C callout controls the two equal legs independent
            # of the sign of the slope. Do not apply this to other bevels.
            return key+("equal-leg chamfer",p["leg"],p["rise"])
        return key+("plane",p["angle"],p["leg"],p["rise"],p["sense"],ends if f["type"]=="斜面" else ())
    # An equal thickness or diameter elsewhere on the part is not necessarily
    # controlled by the same pair of support faces.
    return key+("faces",tuple(f["faces"]),ends,f["id"])


def choose(book,items,opts):
    manual=opts.get("edits",{})
    book.suppressed=[]
    book.chain=[]
    book.ignored=[]
    book.merged=[]
    kept={}
    byid={f["id"]:f for f in book.data["features"]}
    book.rawIds=[identity(d) for d in items]
    book.indexedCandidates=[]
    for d in items:
        d["id"]=identity(d)
        edit=manual.get(d["id"],{})
        if not isinstance(edit,dict):
            raise ValueError("标注参数需为对象")
        d["manual"]=bool(edit)
        d["locked"]=bool(edit.get("lock"))
        if edit.get("view") in d["views"]:
            d["view"]=edit["view"]
        delta=float(edit.get("offset",0))
        if not math.isfinite(delta) or abs(delta)>90:
            raise ValueError("标注偏移需在 ±90 图纸毫米内")
        d["offset"]=delta/book.factor
        if edit.get("hide"):
            book.suppressed.append(d)
            continue
        key=merge_key(d,byid[d["fid"]])
        if key in kept:
            base=kept[key]
            if d["fid"] not in base["refs"]:
                base["refs"].append(d["fid"])
            book.merged.append(dict(source=d["id"],target=base["id"],fid=d["fid"],targetFid=base["fid"],
                                    label=d["label"],value=d["value"],axis=d["axis"],kind=d["kind"],
                                    a=d["a"],b=d["b"],faces=byid[d["fid"]]["faces"]))
            continue
        kept[key]=d
    priority={"定位":30,"定形":20,"孔系":15,"结构":25,"参考":60}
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
    book.ignored=[key for key in manual if key not in {d["id"] for d in items} and not key.startswith("P")]
    return chosen


def mark_dependencies(book,batches):
    """References need other selected native sources, not hypothetical candidates.

    Never connect unrelated boundaries just because projected coordinates match.
    """
    selected=[d for _,batch in batches for d in batch]
    features={f["id"]:f for f in book.data["features"]}
    labels={(fid,d["label"]):d for d in selected for fid in d["refs"]}
    def mark(d,others,reason):
        if (d["manual"] or d["checkGeometry"] or d.get("reference") or not others
                or any(x["checkGeometry"] or x.get("reference") for x in others)):
            return
        d.update(reference=True,need="reference",reason=reason,derivedFrom=[x["id"] for x in others])
        book.chain.append(d["id"])
    # A closed path is valid only with common geometric supports. Steps are
    # keyed by the actual end face indices, radial sizes by a single section.
    forest=defaultdict(lambda:defaultdict(list))
    for d in selected:
        f=features[d["fid"]]
        p=f["params"]
        k=d["axis"]
        if d["label"]=="孔段长" and f.get("hole"):
            for x in selected:
                if x["label"]!="沉孔深" or x["axis"]!=k:continue
                fx=features[x["fid"]]
                if (not fx.get("depthVerified") or not any(set(c)==set(fx["faces"]) for c in f.get("connected",[]))
                    or abs(x["value"]+d["value"]-book.data["size"][k])>.0002):continue
                mark(d,[x],"外形全厚扣除相邻沉孔深度，下段轴向跨度为参考")
                if d.get("reference"):d["derivedFrom"].append("P1N"+str(k+1))
        if d["label"]=="孔中心真距":
            legs=[labels.get((d["fid"],"孔距 "+axis)) for axis in "XY"]
            if all(legs) and abs(math.hypot(*(x["value"] for x in legs))-d["value"])<.0002:
                mark(d,legs,"正交孔距已标，真距由两轴孔距勾股求得")
            continue
        if d["label"]=="锥面夹角" and p.get("r0") and p.get("r1"):
            triples=[[labels.get((fid,t)) for t in (f["type"]+"始端",f["type"]+"末端","锥段长度")] for fid in d["refs"]]
            if all(all(tri) for tri in triples):
                x,y,h=triples[0]
                value=2*math.degrees(math.atan2(abs(x["value"]-y["value"]),2*h["value"]))
                if abs(value-d["value"])<.001:
                    mark(d,[x,y,h],"两端直径及轴向长度已标，夹角由三项联算")
            continue
        if k is None or d["checkGeometry"] or d.get("reference"):
            continue
        a,b=d["a"][k],d["b"][k]
        if f["type"]=="台阶":
            faces=book.data["topology"]["faces"]
            ends={faces[i]["center"][k]:i for i in f["faces"] if faces[i]["axis"]==k}
            if a not in ends or b not in ends:
                continue
            a,b=ends[a],ends[b]
            support=("step",k)
        elif f["type"] in ("壁厚","轴肩"):
            owned=[x for x in selected if x["kind"]=="diameter" and len(x["refs"])==1
                   and features[x["fid"]]["type"] in ("轴段","外圆","圆柱凸台")
                   and set(features[x["fid"]]["faces"])<=set(f["faces"])]
            if (len(owned)==2 and set().union(*(features[x["fid"]]["faces"] for x in owned))==set(f["faces"])
                    and abs(abs(owned[0]["value"]-owned[1]["value"])/2-d["value"])<.0002):
                mark(d,owned,"两轴径已独立标注，台肩高度为直径差之半")
                continue
            support=("radial",f["axis"],*(f["position"][j] for j in AXES[f["axis"]]),p["z"])
        elif d["category"]=="定位":
            support=("position",k,d["fid"])
        else:
            continue
        edges=forest[support]
        queue=[(a,[])]
        visited={a}
        for point,path in queue:
            if point==b:
                mark(d,path,"同一组几何支撑上的尺寸链已闭合，保留为参考")
                break
            for other,src in edges[point]:
                if other not in visited:
                    visited.add(other)
                    queue.append((other,path+[src]))
        else:
            edges[a].append((b,d))
            edges[b].append((a,d))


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
