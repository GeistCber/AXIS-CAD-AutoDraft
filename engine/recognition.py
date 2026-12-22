"""Feature inventory. Labels describe geometry only. No manufacturing assumptions."""
import math
from collections import defaultdict
from .topology import AXES, TOL, graph, cylinders, rnd, vec, dot
from .features import closed


def planar_rims(fs,ids,k,z):
    """Planar neighbours sharing a complete circle at this cylinder end."""
    rims=defaultdict(list)
    for face in ids:
        for arc in fs[face].get("rims",[]):
            other=fs[arc["neighbor"]]
            if other["type"]=="plane" and other["axis"]==k and abs(arc["level"]-z)<TOL:
                rims[other["id"]].append((arc["angle"],arc["sweep"]))
    return sorted(i for i,parts in rims.items() if closed(parts))


def depth_evidence(fs,ids,k,lo,hi,cap,join,r):
    ends=[planar_rims(fs,ids,k,z) for z in (lo,hi)]
    for i,z in enumerate((lo,hi)):
        sign=1 if i==0 else -1
        openings=[p for p in ends[1-i] if p not in cap and fs[p]["normal"][k]*sign>0]
        if len(openings)!=1:
            continue
        for p in ends[i]:
            if fs[p]["normal"][k]*sign<0:
                continue
            if p in cap:
                return dict(entry=openings[0],bottom=p,kind="cap")
            for small in join:
                if (small["r"]<r and p in planar_rims(fs,small["faces"],k,z)
                        and abs(fs[p]["area"]-math.pi*(r*r-small["r"]**2))<max(.0005,r*r*1e-5)):
                    return dict(entry=openings[0],bottom=p,kind="shoulder")
    return None


def extract(faces,size,groups):
    topo=graph(faces)
    fs=topo["faces"]
    result=[]
    def emit(kind,ids,center,k,params,review="",**extra):
        f=dict(id=f"F{len(result)+1:04d}",type=kind,solid=1,faces=sorted(set(ids)),position=vec(center),
               axis=k,params=params,confidence=.6 if review else .97,review=review,view=("side","front","top")[k],
               status="pending",**extra)
        result.append(f)
        return f

    emit("外形",[],[0]*3,2,dict(X=size[0],Y=size[1],Z=size[2]))
    cs=list(cylinders(fs))
    stacks=defaultdict(list)
    for c in cs:
        if c["full"]:
            stacks[(c["axis"],*(c["center"][i] for i in AXES[c["axis"]]))].append(c)
    planes=[p for p in fs if p["type"]=="plane"]
    cones=[p for p in fs if p["type"]=="cone" and p["axis"] is not None]
    for c in cs:
        k=c["axis"]
        a,b=AXES[k]
        o=c["center"]
        r=c["r"]
        ids=c["faces"]
        f=fs[ids[0]]
        adj={i for j in ids for i in fs[j]["adj"] if i not in ids}
        if not c["full"]:
            # A true blend must meet two distinct tangent planes.
            tangent=[i for i in adj if fs[i]["type"]=="plane" and
                     abs(fs[i]["normal"][k])<1e-5 and
                     abs(abs(dot(fs[i]["normal"],[x-y for x,y in zip(o,fs[i]["center"])]))-r)<TOL]
            if len(tangent)>=2 and sum(fs[j]["sweep"] for j in ids)<math.pi-.001:
                emit("内圆角" if c["inside"] else "外圆角",ids,o,k,dict(R=r,phase=f["midAngle"]),tangent=tangent)
            continue
        lo,hi=c["lo"],c["hi"]
        pp=dict(dia=rnd(2*r),lo=lo,hi=hi,length=rnd(hi-lo))
        stack=stacks[(k,o[a],o[b])]
        join=[d for d in stack if d is not c and d["inside"]==c["inside"] and
              min(abs(d["lo"]-hi),abs(d["hi"]-lo))<TOL]
        if not c["inside"]:
            outer=emit("轴段" if join else "外圆",ids,o,k,pp)
            for d in join:
                if d["r"]<r:
                    z=hi if abs(d["lo"]-hi)<TOL else lo
                    emit("轴肩",ids+d["faces"],o,k,dict(inner=d["r"],outer=r,z=z,height=rnd(r-d["r"])))
            for d in stack:
                if d["inside"] and d["r"]<r and min(hi,d["hi"])-max(lo,d["lo"])>TOL:
                    emit("壁厚",ids+d["faces"],o,k,dict(inner=d["r"],outer=r,height=rnd(r-d["r"]),
                         z=rnd((min(hi,d["hi"])+max(lo,d["lo"]))/2)))
            continue
        # A circular planar cap closing the entire section is strong evidence for a blind bottom.
        cap=[i for i in adj if fs[i]["type"]=="plane" and fs[i]["axis"]==k and
             abs(fs[i]["area"]-math.pi*r*r)<max(.0005,r*r*1e-5) and
             all(abs(fs[i]["center"][j]-o[j])<TOL for j in (a,b))]
        openings=sum(abs(z-limit)<TOL for z,limit in [(lo,-size[k]/2),(hi,size[k]/2)])
        entry=any(fs[i]["type"]=="plane" and fs[i]["axis"]==k and i not in cap and
                  ((abs(fs[i]["center"][k]-hi)<TOL and fs[i]["normal"][k]>0) or
                   (abs(fs[i]["center"][k]-lo)<TOL and fs[i]["normal"][k]<0)) for i in adj)
        transitions=[p for p in cones if p["id"] in adj and p["axis"]==k and p["inward"]
                     and min(p["radii"])>TOL and abs(min(p["radii"])-r)<TOL]
        reason=""
        if transitions:
            kind="锥形沉头孔"
            pp.update(angle=rnd(transitions[0]["half"]*2),mouth=rnd(2*max(transitions[0]["radii"])))
            if not openings and not entry:
                reason="锥口与圆柱段相接，核对入口及底部"
        elif join:
            kind="多级同轴孔" if len([d for d in stack if d["inside"]])>2 else (
                 "圆柱沉孔" if (entry or openings) and any(d["r"]<r for d in join) else "台阶孔")
            if kind=="多级同轴孔":
                reason="按各段轴向长度列出，确认实际加工方向"
        elif openings==2 and all(planar_rims(fs,ids,k,z) for z in (lo,hi)):
            kind="通孔"
        elif cap:
            kind="盲孔"
            if not openings and not entry:
                reason="平底孔的入口未在外包面，确认孔深起点"
        else:
            kind="孔段"
            reason="端面非完整平底或开口不明，仅给圆柱跨度"
        group=next((g["id"] for g in groups if k==2 and set(ids).intersection(g["faces"]) and
                    abs(lo-g["low"])<TOL and abs(hi-g["high"])<TOL),None)
        proof=depth_evidence(fs,ids,k,lo,hi,cap,join,r)
        valid=bool(proof and (kind,proof["kind"]) in (("盲孔","cap"),("圆柱沉孔","shoulder")))
        if kind in ("盲孔","圆柱沉孔") and not valid:
            reason="孔口与底面缺少完整边界证据，圆柱跨度不能作为加工孔深"
        emit(kind,ids,o,k,pp,reason,hole=True,group=group,connected=[d["faces"] for d in join],
             depthVerified=valid,depthFaces=proof if valid else None)
    for g in groups:
        if g["count"]>1:
            center=[sum(p[i] for p in g["pts"])/g["count"] for i in (0,1)]
            emit("孔阵列",g["faces"],center+[g["high"]],2,dict(count=g["count"],dia=g["dia"]),group=g["id"])
    for p in cones:
        k=p["axis"]
        z0,z1=p["lo"][k],p["hi"][k]
        center=p["origin"][:]
        center[k]=(z0+z1)/2
        r0,r1=p["radii"]
        if abs(r1-r0)<TOL or z1-z0<TOL:
            continue
        name="锥孔" if p["inward"] else "锥轴"
        if abs(p["half"]-45)<TOL and abs(r1-r0)<.2*max(r0,r1) and not p["inward"]:
            name="倒角"
        emit(name,[p["id"]],center,k,dict(r0=r0,r1=r1,lo=z0,hi=z1,length=rnd(z1-z0),
             angle=rnd(2*p["half"]),leg=rnd(abs(r1-r0))),"核对非完整锥面" if p["sweep"]<6.28 else "")
    for p in planes:
        n=p["normal"]
        if p["axis"] is not None:
            continue
        k=next((i for i,v in enumerate(n) if abs(v)<1e-5),None)
        if k is None:
            continue
        a,b=AXES[k]
        angle=math.degrees(math.atan2(abs(n[a]),abs(n[b])))
        legs=[p["hi"][i]-p["lo"][i] for i in (a,b)]
        if min(legs)<.001 and "exactNormal" in p:
            precise=p["exactNormal"]
            angle=math.degrees(math.atan2(abs(precise[a]),abs(precise[b])))
        boundary={fs[j]["axis"] for j in p["adj"] if fs[j]["type"]=="plane"}
        bevel=max(legs)<.22*min(size[a],size[b]) and {a,b}<=boundary
        emit("倒角" if bevel else "斜面",[p["id"]],p["center"],k,
             dict(angle=rnd(angle),leg=rnd(legs[0]),rise=rnd(legs[1]),sense=-1 if n[a]*n[b]>0 else 1))
    for k in range(3):
        # Measure successive levels only if the faces share a connecting planar wall.
        levels=[p for p in planes if p["axis"]==k and p["area"]>.0001*size[AXES[k][0]]*size[AXES[k][1]]]
        seen=set()
        for p in levels:
            for wall in p["adj"]:
                if fs[wall]["type"]!="plane" or fs[wall]["axis"] in (k,None):
                    continue
                for i in fs[wall]["adj"]:
                    q=fs[i]
                    if q["type"]!="plane" or q["axis"]!=k or q["normal"]!=p["normal"]:
                        continue
                    low,high=p["center"][k],q["center"][k]
                    if not TOL<high-low<size[k]-TOL or (low,high) in seen:
                        continue
                    seen.add((low,high))
                    emit("台阶",[p["id"],i,wall],fs[wall]["center"],k,
                         dict(lo=low,hi=high,height=rnd(high-low)))
    from .structure import structures
    structures(topo,size,result,emit)
    reconcile_bores(groups,fs,result,emit)
    from .profiles import extract_profiles
    extract_profiles(faces,topo,result,emit)
    return topo,result


def reconcile_bores(groups,faces,features,emit):
    """Resolve each bore from its actual cylindrical patches, preserving earlier IDs.

    The projection detector unions angular intervals along the axis. The general
    cylinder pass groups by identical axial ends and can miss a split wall at an
    intersecting hole. Use only the common span, never infer a drill depth.
    """
    from .features import closed
    for g in groups:
        members=[]
        for point,ids in zip(g["pts"],g.get("memberFaces",[])):
            parts=[faces[i] for i in ids]
            if not parts or not all(p["type"]=="cylinder" and p["axis"]==2 and p["inward"]
                                    and math.dist(p["origin"][:2],point)<TOL
                                    and abs(2*p["radius"]-g["dia"])<TOL for p in parts):
                continue
            levels=sorted({z for p in parts for z in (p["lo"][2],p["hi"][2])})
            spans=[(l,h) for l,h in zip(levels,levels[1:]) if h>l and
                   closed([(p["angle"],p["sweep"]) for p in parts
                           if p["lo"][2]<=l and p["hi"][2]>=h])]
            if not spans or any(b-a>TOL for (_,a),(b,_) in zip(spans,spans[1:])):
                continue
            lo,hi=spans[0][0],spans[-1][1]
            if abs(lo-g["low"])>TOL or abs(hi-g["high"])>TOL:
                continue
            match=next((f for f in features if f.get("hole") and f["axis"]==2
                        and set(ids)==set(f["faces"]) and abs(f["params"]["lo"]-lo)<TOL
                        and abs(f["params"]["hi"]-hi)<TOL),None)
            if match is None:
                match=emit("孔段",ids,[*point,(lo+hi)/2],2,
                           dict(dia=g["dia"],lo=lo,hi=hi,length=rnd(hi-lo)),
                           "分片孔壁，跨度仅代表整周共存区间，入口和深度待核",
                           hole=True,group=g["id"],connected=[],splitWall=True,depthVerified=False,depthFaces=None)
            match["group"]=g["id"]
            members.append(match["id"])
        g["members"]=members
