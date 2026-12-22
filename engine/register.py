"""Keyed measurement register for high-density parts, including unresolved items.

Only analytical planes/cones whose face parameters independently reproduce the
dimension are eligible. Never count a row as a native DIMENSION or infer a fit.
"""
import math
from collections import defaultdict
from .planning import VIEWS
from .sheet import fmt
from .packing import length
from .topology import AXES


def measured(dim, features, faces):
    if dim.get("reference") or dim.get("manual"):
        return False
    for fid in dim["refs"]:
        f=features[fid]
        if f["review"] or len(f["faces"])!=1:
            return False
        face=faces[f["faces"][0]]
        k=f["axis"]
        a,b=AXES[k]
        if f["type"]=="斜面" and face["type"]=="plane":
            normal=face["normal"]
            leg=face["hi"][a]-face["lo"][a]
            rise=face["hi"][b]-face["lo"][b]
            angle=math.degrees(math.atan2(abs(normal[a]),abs(normal[b])))
            if min(leg,rise)<.001 or abs(angle-math.degrees(math.atan2(rise,leg)))>.04:
                return False
            val={"斜面投影":leg,"斜面角":angle}.get(dim["label"])
        elif f["type"] in ("锥孔","锥轴") and "radii" in face and face["sweep"]>=6.28:
            r0,r1=face["radii"]
            h=face["hi"][k]-face["lo"][k]
            val={f["type"]+"始端":r0*2,f["type"]+"末端":r1*2,"锥段长度":h,
                 "锥面夹角":2*math.degrees(math.atan2(abs(r1-r0),h))}.get(dim["label"])
        else:
            return False
        if val is None or abs(dim["value"]-val)>.0002:
            return False
    return True


def schedule(book):
    from .detail import Additional
    features={f["id"]:f for f in book.data["features"]}
    faces=book.data["topology"]["faces"]
    groups=defaultdict(list)
    for d in book.deferred:
        ok=measured(d,features,faces)
        groups[not ok,d["fid"],d["view"]].append(d)
    rows=[]
    for (pending,fid,view),items in sorted(groups.items()):
        f=features[fid]
        a,b=VIEWS[view]
        # Center shown in the same oriented model coordinates as the feature inspector.
        loc=" / ".join(fmt(f["position"][i]) for i in (a,b))
        face=("/".join(map(str,f["faces"])) if len(f["faces"])<=2 else "多面")
        title=fid+"·"+face
        plane="XYZ"[a]+"XYZ"[b]
        cells=[]
        for d in items:
            label=d["label"]+" "+fmt(d["value"])+("°" if d["kind"]=="angle" else "")
            if len(d["refs"])>1:
                label+=" ×"+str(len(d["refs"]))
            if cells and sum(length(t,3.15)+4 for t,_ in cells)+length(label,3.15)>57:
                rows.append((pending,title,plane,loc,cells))
                cells=[]
            cells.append((label,d))
        rows.append((pending,title,plane,loc,cells))
    # Measure all headers/values. Long labels use the wider legacy table if
    # necessary, without abbreviating or silently dropping any row.
    if any(length(title,3.15)>26 or length(pos,3.15)>34 or
           any(length(lab,3.15)>57 for lab,_ in cells) for _,title,_,pos,cells in rows):
        return False
    printed=[]
    waiting=[]
    for start in range(0,len(rows),87):
        page=Additional(book,[])
        page.register={}
        book.pages.append(page)
        page.text(37,16,"/   特征尺寸表与待核记录",3.55)
        page.text(15,31,"蓝色  已核算的几何值（表列）      橙色  待排或依据不足，需复核      /      单位 mm、°      × 表示关联特征数",3.35,"INK",bold=True)
        for j in range(3):
            block=rows[start+j*29:start+(j+1)*29]
            if not block:
                break
            x=13+132*j
            page.box(x,37,130,7,"INK")
            for offset,title in ((1.5,"特征 · 面号"),(28,"面"),(38,"中心系位置"),(73,"项目与数值")):
                page.text(x+offset,40.5,title,3.15,"WHITE",bold=True)
            for i,(pending,title,plane,pos,cells) in enumerate(block):
                y=47.5+i*7
                if not i%2:
                    page.box(x,y-3.5,130,7)
                shade="CUT" if pending else "DIM"
                page.text(x+1.5,y,title,3.15,shade)
                page.text(x+28,y,plane,3.15,"NOTE")
                page.text(x+38,y,pos,3.15,"FRAME")
                at=x+73
                for label,d in cells:
                    page.register[len(page.objects)]=(d,pending)
                    page.text(at,y,label,3.15,shade)
                    mark=dict(page=len(book.pages),location=[at+length(label,3.15)/2,y])
                    if pending:
                        d["ledger"]=mark
                        waiting.append(d)
                    else:
                        d.update(**mark,tabulated=True)
                        printed.append(d)
                    at+=length(label,3.15)+4
        page.text(15,252,"位置为该特征中心在指定平面的坐标。表列项目用特征编号追溯，未计入原生尺寸。待核项不得直接用于加工。",3.1,"NOTE")
    book.tabulated=printed
    book.deferred=waiting
    return True
