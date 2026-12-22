"""Explain geometric priorities separately from placement and manufacturing intent."""
from collections import Counter
from math import isclose
from .topology import AXES


def classify(book):
    features={f["id"]:f for f in book.data["features"]}
    faces=book.data["topology"]["faces"]
    size=book.data["size"]

    def rule(d):
        sources=[features[fid] for fid in d["refs"]]
        if d["manual"]:
            return "manual","用户指定优先，几何疑点仍需核实"
        if any(f["review"] for f in sources):
            return "verify","关联曲面不完整或孔口不明确，确认后再用于加工"
        if d.get("reference"):
            return "reference","由已有尺寸链推导，作为参考"
        if d["kind"]=="linear" and d["value"]*book.scale*book.factor<.05:
            return "verify","纸面间隔不足 0.05 mm，需放大并确认设计意图"
        if d["category"]=="定位" or any(f.get("hole") or f.get("prism") for f in sources):
            return "key","优先确定定位基准、孔位或槽腔轮廓"
        if d["label"].startswith("斜面"):
            # An area threshold is a proposal for review, never a tolerance.
            def area_fraction(f):
                a,b=AXES[f["axis"]]
                reference=max(size[a],size[b])*size[f["axis"]]
                return sum(faces[i]["area"] for i in f["faces"])/max(reference,1e-9)
            if max(map(area_fraction,sources))<.01:
                return "reference","各关联斜面均小于对应包围侧面面积的 1%，列作测量参考"
            return "form","主要斜面，优先保留角度及投影"
        if d["label"].startswith(("台阶","轴","壁厚","薄壁","外圆","凸台","倒角","环形槽")):
            return "key","优先表达定位后的截面变化和材料厚度"
        return "form","独立定形或结构尺寸"

    for d in book.plan+book.suppressed:
        d["need"],d["reason"]=rule(d)
        d["checkGeometry"]=any(features[key]["review"] for key in d["refs"])
    book.expectedIds=[d["id"] for d in book.plan+book.suppressed]


def table_evidence(book):
    """Resolve an unplaced candidate only when every referenced member is printed.
    A cylinder span never substitutes for a depth, even at equal numerical values.
    """
    by_id={f["id"]:f for f in book.data["features"]}
    rows={r["source"]:r for r in book.rows}
    groups={g["id"]:(idx,g,page.groupRows[g["id"]]) for idx,page in enumerate(book.pages,1)
            for g in page.groups if g["id"] in getattr(page,"groupRows",{})}
    def match(fid,d):
        f=by_id[fid]
        row=rows.get(fid)
        group=groups.get(f.get("group"))
        if d["label"]=="孔段跨度" and f.get("hole") and d["axis"]==f["axis"]:
            if row and row["axis"]==d["axis"] and abs(row["length"]-d["value"])<.0002:
                return dict(source="孔位表",fid=fid,row=row["group"]+"."+str(row["n"]),
                            page=row["page"],location=[358,row["location"][1]])
            if group:
                page,g,y=group
                if fid in g.get("members",[]) and abs(g["depth"]-d["value"])<.001:
                    return dict(source="总图孔表",fid=fid,row=g["label"],page=page,location=[77,y])
        if d["kind"]=="angle" and f["type"]=="孔阵列" and group:
            page,g,y=group
            pat=g.get("pattern")
            if (pat and pat["equal"] and "start" in pat and len(g.get("members",[]))==g["count"]
                    and isclose(d["value"],pat["pitch"],abs_tol=.0002)
                    and isclose(d["startAngle"],pat["start"],abs_tol=.0002)):
                return dict(source="总图角距与起角",fid=fid,row=g["label"],page=page,location=[143,y])

    waiting=[]
    for d in book.deferred:
        proof=[match(fid,d) for fid in d["refs"]]
        if not d["manual"] and proof and all(proof):
            first=proof[0]
            d.update(evidence=proof,covered=True,page=first["page"],location=first["location"])
            d["reason"]=first["source"]+" "+first["row"]+" 已记录同一几何值，保留结构复核"
            book.covered.append(d)
        else:
            waiting.append(d)
    book.deferred=waiting


def audit_inventory(book,issue):
    buckets={"native":book.plan,"measured":book.tabulated,"covered":book.covered,
             "pending":book.deferred,"hidden":book.suppressed}
    counts=Counter()
    for channel,items in buckets.items():
        for d in items:
            counts[d["id"]]+=1
            d["channel"]=channel
    expected=Counter(book.expectedIds)
    for uid in sorted(expected.keys() | counts.keys()):
        if counts[uid]!=1 or expected[uid]!=1:
            issue("error","inventory","候选丢失、重号或重复归类 "+uid)
    return {k:len(v) for k,v in buckets.items()}
