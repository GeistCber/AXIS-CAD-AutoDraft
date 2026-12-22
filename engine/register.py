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


def micro_angle(face,k):
    """A rounded bounding box cannot prove an angle on a microscopic land.

    Require the exact analytical normal and a real straight boundary on the
    same face. Vertical generators have no projection and are excluded.
    """
    normal=face.get("exactNormal")
    if not normal or abs(normal[k])>1e-9:
        return None
    a,b=AXES[k]
    angle=math.degrees(math.atan2(abs(normal[a]),abs(normal[b])))
    agrees=[]
    for edge in face.get("straightDirections",[]):
        unit=edge["unit"]
        if math.hypot(unit[a],unit[b])<1e-8:
            continue
        edge_angle=math.degrees(math.atan2(abs(unit[b]),abs(unit[a])))
        if (abs(sum(x*y for x,y in zip(normal,unit)))>1e-8 or
                abs(edge_angle-angle)>.0002):
            return None
        agrees.append(edge["edge"])
    return dict(normalAngle=angle,edges=agrees) if agrees else None


def measured(dim, features, faces):
    if dim.get("reference") or dim.get("manual"):
        return False
    for fid in dim["refs"]:
        f=features[fid]
        if f["type"]=="局部壁厚" and f["params"]["hits"] and len(f["faces"])==2:
            if abs(f["params"]["distance"]-dim["value"])>.0002:return False
            continue
        if f["type"]=="斜孔段" and not f["review"]:
            if dim["kind"]=="angle":
                v=[y-x for x,y in zip(f["position"],f["params"]["end"])]
                if abs(dim["value"]-math.degrees(math.atan2(v[AXES[f["axis"]][1]],v[AXES[f["axis"]][0]]))%180)>.001:return False
            elif abs(math.dist(dim["a"],dim["b"])-dim["value"])>.0002:return False
            continue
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
            if min(leg,rise)<.001:
                proof=micro_angle(face,k)
                if not proof or dim["label"]!="斜面角":
                    return False
                angle=proof["normalAngle"]
            elif abs(angle-math.degrees(math.atan2(rise,leg)))>.04:
                return False
            val={"斜面投影":leg,"斜面角":angle}.get(dim["label"])
        elif f["type"] in ("锥孔","锥轴") and "radii" in face and face["sweep"]>=6.28:
            r0,r1=face["radii"]
            h=face["hi"][k]-face["lo"][k]
            # The face graph stores radii to five decimals. On a short frustum
            # atan2 of rounded radii can bias the angle. Verify the analytic
            # half-angle against both radii within their rounding interval.
            slope=math.tan(math.radians(face["half"]))
            if h<=0 or abs(abs(r1-r0)-h*slope)>.000011*(1+abs(slope))+h*(1+slope*slope)*1e-7:
                return False
            val={f["type"]+"始端":r0*2,f["type"]+"末端":r1*2,"锥段长度":h,
                 "锥面夹角":2*face["half"]}.get(dim["label"])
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
        rank={"manual":0,"key":1,"verify":2,"form":3,"reference":4}[d["need"]]
        groups[rank,not ok,d["fid"],d["view"]].append(d)
    rows=[]
    for (_,pending,fid,view),items in sorted(groups.items()):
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
        page.text(37,16,"/   尺寸复核    ·    按必要性排序",3.55)
        page.text(15,31,"橙色  待排或待核      蓝色  结构测量      灰色  辅助测量      /      mm、°      × 为关联特征数",3.35,"INK",bold=True)
        page.text(405,31,f"孔表已载 {len(book.covered)} 项    ·    表列 {sum(len(g) for (_,p,_,_),g in groups.items() if not p)} 项    ·    待排或待核 {sum(len(g) for (_,p,_,_),g in groups.items() if p)} 项",3.35,"CUT","end",bold=True)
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
                shade="CUT" if pending else "NOTE" if cells[0][1]["need"]=="reference" else "DIM"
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
        micro=sorted({d["fid"] for d,_ in page.register.values() if d.get("microPlane")})
        if micro:
            ids="、".join(micro[:6])+(" 等" if len(micro)>6 else "")
            page.text(15,252,ids+" 微斜面角采用实体直边与法向双重复核。仅供几何测量，设计作用须人工确认。待核项不得直接用于加工。",3.1,"CUT")
        else:
            page.text(15,252,"位置为该特征中心在指定平面的坐标。表列项目用特征编号追溯，未计入原生尺寸。待核项不得直接用于加工。",3.1,"NOTE")
    book.tabulated=printed
    book.deferred=waiting
    return True
