"""Recognise prismatic cuts and pads from an oriented support face and its walls."""
from .topology import AXES, TOL, rnd, vec
from collections import Counter
import math


def structures(topo,size,result,emit):
    faces=topo["faces"]
    emitted=set()
    for f in faces:
        k=f["axis"]
        if k is None or f["type"]!="plane":
            continue
        s=f["normal"][k]
        a,b=sorted(AXES[k],key=lambda j:f["lo"][j]-f["hi"][j])
        w=f["hi"][b]-f["lo"][b]
        length=f["hi"][a]-f["lo"][a]
        if min(w,length)<TOL:
            continue
        z=f["center"][k]
        ctr=vec((x+y)/2 for x,y in zip(f["lo"],f["hi"]))
        adj=[faces[i] for i in f["adj"]]
        sides=[p for p in adj if p["type"]=="plane" and p["axis"] in (a,b)]
        arcs=[p for p in adj if p["type"]=="cylinder" and p["axis"]==k]
        # Only a coaxial inward/outward pair sharing an annular plane forms a ring seat.
        if len(arcs)==2 and arcs[0]["inward"]!=arcs[1]["inward"]:
            inner,outer=sorted(arcs,key=lambda p:p["radius"])
            if (outer["inward"] and all(abs(inner["origin"][j]-outer["origin"][j])<TOL for j in (a,b))
                and all(s*(p["center"][k]-z)>0 for p in arcs)):
                depth=min(p["hi"][k]-p["lo"][k] for p in arcs)
                emit("环形槽",[f["id"],inner["id"],outer["id"]],ctr,k,
                     dict(ri=inner["radius"],ro=outer["radius"],depth=rnd(depth),sign=s))
                continue
        for polarity in (1,-1):
            walls=[]
            for p in sides:
                j=p["axis"]
                edge=p["center"][j]
                if min(abs(edge-f["lo"][j]),abs(edge-f["hi"][j]))>TOL:
                    continue
                if (ctr[j]-edge)*p["normal"][j]*polarity<=TOL:
                    continue
                reach=max((end-z)*s*polarity for end in (p["hi"][k],p["lo"][k]))
                if reach>TOL:
                    walls.append((j,p,reach))
            ends=[p for p in arcs if p["inward"] and abs(p["sweep"]-math.pi)<.01 and abs(2*p["radius"]-w)<TOL]
            counts=Counter(j for j,p,d in walls)
            if counts[b]<2 or not walls:
                continue
            depth=min(d for _,p,d in walls)
            closed=counts[a]>=2
            kind=None
            reason=""
            cylinders=[faces[n] for _,p,d in walls for n in p["adj"] if faces[n]["type"]=="cylinder"
                       and not faces[n]["inward"] and faces[n]["axis"]==a]
            rect=abs(f["area"]-w*length)<max(.0002,w*length*1e-5)
            if polarity==1:
                if len(ends)==2:
                    kind="腰形槽"
                elif len(ends)==1:
                    kind="U 形槽"
                elif closed and cylinders and length/w>2:
                    kind="键槽"
                    depth=max(d for _,p,d in walls)
                    reason="轴上窄槽，键连接用途和圆柱母线起点需核对"
                elif closed:
                    kind=("矩形槽" if length/w>=2.4 else "矩形型腔") if rect else "异形型腔"
                    if not rect:
                        reason="按底面包围范围给出，复核岛屿和非矩形边界"
                elif rect and length/w>1.4 and (counts[a] or length>=size[a]-TOL):
                    kind="开口槽"
            elif closed and all(f["hi"][j]-f["lo"][j]<size[j]-TOL for j in (a,b)):
                kind="矩形凸台"
            elif (rect and length/w>3.5 and counts[a]==1 and depth>w and
                  length<size[a]-TOL and depth<size[k]-TOL and w<size[b]-TOL):
                kind="加强筋"
                reason="薄壁凸起，确认加强筋用途"
            if not kind:
                continue
            ids=[f["id"]]+[p["id"] for j,p,d in walls]+[p["id"] for p in ends]
            if (kind,tuple(sorted(ids))) in emitted:
                continue
            emitted.add((kind,tuple(sorted(ids))))
            params=dict(length=rnd(length),width=rnd(w),depth=rnd(depth),sign=polarity*s,long=a,short=b,
                        lo=f["lo"],hi=f["hi"],radius=rnd(w/2) if ends else 0,closed=bool(closed or len(ends)==2))
            if ends:
                arc=max(ends,key=lambda q:q["sweep"])
                center=arc["origin"][:]
                center[k]=z
                params.update(arcCenter=center,arcFace=arc["id"],arcPhase=arc["midAngle"])
            emit(kind,ids,ctr,k,params,reason,prism=True)
            if kind in ("矩形型腔","矩形槽"):
                for j in (a,b):
                    for side in (-1,1):
                        v=f["lo" if side<0 else "hi"][j]
                        gap=size[j]/2-v*side
                        if TOL<gap<min(size[j]*.12,depth):
                            exterior=[p for p in faces if p["type"]=="plane" and p["axis"]==j and abs(p["center"][j]-side*size[j]/2)<TOL]
                            if exterior:
                                emit("薄壁",ids+[exterior[0]["id"]],ctr,k,
                                     dict(thickness=rnd(gap),direction=j,start=v,end=rnd(side*size[j]/2)))
            break

    for f in result:
        if f["type"]=="外圆":
            k=f["axis"]
            p=f["params"]
            if p["length"]<size[k]-.001 and p["dia"]<min(size[j] for j in AXES[k])-.001:
                adj=[faces[n] for i in f["faces"] for n in faces[i]["adj"] if faces[n]["type"]=="plane"]
                if any(abs(x["area"]-math.pi*(p["dia"]/2)**2)<.001 for x in adj):
                    f["type"]="圆柱凸台"
        if f["type"]=="盲孔" and f["params"]["dia"]>3*f["params"]["length"]:
            f["review"]="浅圆底凹陷，也可能是圆形型腔"
            f["confidence"]=.72
    free=[f["id"] for f in faces if f["type"]=="free" or (f["axis"] is None and f["type"]!="plane")]
    if free:
        emit("待确认曲面",free,faces[free[0]]["center"],2,dict(count=len(free)),"自由曲面或非主轴曲面无法唯一确定加工尺寸")
    same={}
    for f in result:
        if f.get("prism"):
            for i in f["faces"]:
                same.setdefault(i,[]).append(f["id"])
    for f in result:
        if f["type"]=="台阶" and (owners:=same.get(f["faces"][-1])):
            f["overlap"]=owners
