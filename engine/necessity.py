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
        if d["label"]=="斜面角":
            from .register import micro_angle
            proof={}
            for f in sources:
                if min(f["params"]["leg"],f["params"]["rise"])<.001:
                    proof[f["id"]]=micro_angle(faces[f["faces"][0]],f["axis"])
            if proof:
                if all(p and abs(p["normalAngle"]-d["value"])<.0002 for p in proof.values()):
                    d["microPlane"]=proof
                    return "verify","微斜面角由直边与法向双重复算，仅为几何值，独立设计要求未知"
                # Do not make an unresolved obligation disappear from the
                # missing count by simply turning it into an optional check.
                return "form","缺少可独立核实的投影直边或面法向，微斜面角尚需补证"
        if d["label"]=="孔段跨度":
            return "verify","圆柱壁共存区间，仅可量测跨度，不能作为加工孔深"
        if any(f["review"] for f in sources):
            return "verify","关联曲面不完整或孔口不明确，确认后再用于加工"
        if d["manual"]:
            return "manual","用户指定优先，几何疑点仍需核实"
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
                return "form","斜面较小，仅降低排版优先级，是否需要独立控制须确认"
            return "form","主要斜面，优先保留角度及投影"
        if d["label"].startswith(("台阶","轴","壁厚","薄壁","外圆段","外圆直径","凸台","倒角","环形槽")):
            return "key","优先表达定位后的截面变化和材料厚度"
        return "form","独立定形或结构尺寸"

    for d in book.plan+book.suppressed:
        d["need"],d["reason"]=rule(d)
        d["checkGeometry"]=bool(d.get("microPlane")) or d["label"]=="孔段跨度" or any(features[key]["review"] for key in d["refs"])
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
        col=d.get("indexColumn")
        if col and row and f.get("hole") and row["axis"]==f["axis"] and row["source"]==fid:
            a,b=AXES[f["axis"]]
            if col=="dia":
                if d["kind"]!="diameter" or d["label"] not in ("侧孔孔径","孔段直径"):
                    return None
                actual=f["params"]["dia"]
            else:
                axis={"x":a,"y":b}[col]
                if d["axis"]!=axis or d["label"]!="孔位 "+"XYZ"[axis]:
                    return None
                actual=f["position"][axis]-book.datum["origin"][axis]
            if abs(row[col]-actual)<.0002 and abs(abs(actual)-d["value"])<.0002:
                return dict(source="孔位表",fid=fid,row=row["group"]+"."+str(row["n"]),column=col,
                            page=row["page"],location=[{"x":148,"y":190,"dia":232}[col],row["location"][1]])
        if d["label"]=="孔段跨度" and f.get("hole") and d["axis"]==f["axis"]:
            if (row and row["axis"]==d["axis"] and abs(row["length"]-d["value"])<.0002
                    and abs(row["high"]-row["low"]-row["length"])<.0002
                    and all(abs(row[r]+book.datum["origin"][d["axis"]]-d[p][d["axis"]])<.0002
                            for r,p in (("low","a"),("high","b")))):
                return dict(source="孔位表",fid=fid,row=row["group"]+"."+str(row["n"]),
                            column="length",page=row["page"],location=[358,row["location"][1]])
            if group:
                page,g,y=group
                if (fid in g.get("members",[]) and abs(g["depth"]-d["value"])<.0002
                        and abs(g["low"]-d["a"][2])<.0002 and abs(g["high"]-d["b"][2])<.0002):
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
