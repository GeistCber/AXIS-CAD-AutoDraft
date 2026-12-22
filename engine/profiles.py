"""Independent feature inventory from matched entrance loops and analytic surfaces.
All coordinates use the oriented solid frame, in mm. No sample metadata is read.
"""
from collections import defaultdict
import math
import numpy as np
from .topology import AXES,rnd,vec,TOL
from .features import pattern

def openings(raw,topo,emit):
    from OCP.BRepTools import BRepTools
    from OCP.TopAbs import TopAbs_WIRE,TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopTools import TopTools_IndexedMapOfShape
    from .topology import indices
    fs=topo["faces"]
    edge_map=TopTools_IndexedMapOfShape()
    uses=defaultdict(list)
    for i,face in enumerate(raw):
        for e in indices(face,TopAbs_EDGE,edge_map):
            uses[e].append(i)
    loops=defaultdict(list)
    residual=[]
    for f,face in zip(fs,raw):
        if f["type"]!="plane" or f["axis"] is None:continue
        outer=BRepTools.OuterWire_s(face)
        it=TopExp_Explorer(face,TopAbs_WIRE)
        while it.More():
            w=it.Current()
            it.Next()
            if w.IsSame(outer):continue
            edges=indices(w,TopAbs_EDGE,edge_map)
            neighbors=tuple(sorted({i for e in edges for i in uses[e] if i!=f["id"]}))
            if len(neighbors)<2:continue
            loops[(f["axis"],neighbors)].append((f,edges))
    claimed=set()
    for (k,ids),ends in loops.items():
        if len(ends)!=2:continue
        (a,ea),(b,eb)=ends
        if a["normal"][k]*b["normal"][k]>-.9999:continue
        if (a["center"][k]-b["center"][k])*a["normal"][k]<=0:continue
        faces=[fs[i] for i in ids]
        walls=[f for f in faces if f["type"]=="plane" and abs(f["normal"][k])<1e-6]
        arcs=[f for f in faces if f["type"]=="cylinder" and f["axis"]==k and f["inward"]]
        if not walls and len(arcs)==len(ids):continue
        # Classify only constant-section, inward-facing loops.
        if len(walls)+len(arcs)!=len(ids) or len(walls) not in (2,4):
            residual.append(list(ids))
            continue
        center=np.mean([np.min([p["lo"] for p in faces],0),np.max([p["hi"] for p in faces],0)],0)
        if not all(np.dot(center-np.array(p["center"]),p["normal"])>0 for p in walls):
            residual.append(list(ids))
            continue
        groups=defaultdict(list)
        for c in arcs:
            groups[tuple(c["origin"][j] for j in AXES[k])].append(c)
        # Parallel plane distance is the true in-plane size even for rotated slots.
        pairs=[]
        for i,left in enumerate(walls):
            for right in walls[i+1:]:
                n=np.array(left.get("exactNormal",left["normal"]))
                if np.linalg.norm(n+right["normal"])<2e-5:
                    pairs.append((abs(float(np.dot(n,np.subtract(right["center"],left["center"])))),n))
        if len(pairs)!=len(walls)//2: residual.append(list(ids));continue
        width,v=min(pairs,key=lambda t:t[0])
        u=np.cross(np.eye(3)[k],v)
        i,j=AXES[k]
        if u[j]<-1e-7 or (abs(u[j])<1e-7 and u[i]<0):u=-u
        r=arcs[0]["radius"] if arcs else 0
        if any(abs(t["radius"]-r)>TOL for t in arcs):residual.append(list(ids));continue
        kind=None
        if len(pairs)==2 and abs(float(np.dot(*[p[1] for p in pairs])))<1e-6:
            length=max(p[0] for p in pairs)
            if not arcs:kind="矩形通槽"
            elif len(groups)==4 and all(abs(sum(s["sweep"] for s in g)-math.pi/2)<.001 for g in groups.values()):
                kind="圆角通窗"
        elif len(pairs)==1 and len(groups)==2 and abs(2*r-width)<TOL:
            c,d=groups.keys()
            if all(abs(sum(s["sweep"] for s in g)-math.pi)<.001 for g in groups.values()):
                length=math.dist(c,d)+width
                kind="长圆通槽"
        elif len(pairs)==1 and len(groups)==1 and 2*r>width and len(arcs)>=2:
            if math.dist(next(iter(groups)),center[[i,j]])<TOL:
                length=2*r
                kind="双扁通孔"
        if not kind:
            residual.append(list(ids))
            continue
        direction=math.degrees(math.atan2(u[j],u[i]))%180
        if direction>179.999:direction=0
        params=dict(length=rnd(length),width=rnd(width),angle=rnd(direction),radius=r,through=True,
                    u=u.tolist(),v=v.tolist(),edges=[ea,eb],ends=[a["id"],b["id"]],walls=list(ids))
        emit(kind,[*ids,a["id"],b["id"]],center,k,params,profile=True)
        claimed.update(ids)
    topo["unknownLoops"]=residual
    return claimed

def extract_profiles(raw,topo,features,emit):
    fs=topo["faces"]
    used=openings(raw,topo,emit)
    for ids in topo["unknownLoops"]:
        emit("待核贯通轮廓",ids,fs[ids[0]]["center"],2,dict(walls=ids),"两端可见但轮廓未分类",unresolvedLoop=True)
    spheres=defaultdict(list)
    for s in fs:
        if s["type"]=="sphere" and s.get("inward"):spheres[s["radius"]].append(s)
    for radius,parts in spheres.items():
        if len(parts)<3:continue
        k=min(range(3),key=lambda n:np.ptp([p["origin"][n] for p in parts]))
        if np.ptp([p["origin"][k] for p in parts])>.0002:continue
        i,j=AXES[k]
        pts=[p["origin"] for p in parts]
        pat=pattern([[p[i],p[j]] for p in pts])
        if pat and pat["equal"]:
            o=pts[0][:]
            o[i],o[j]=pat["center"]
            emit("等分球窝",[p["id"] for p in parts],o,k,
                dict(dia=2*radius,pcd=pat["diameter"],centers=pts,count=len(pts),pitch=pat["pitch"]),profile=True)
    for floor in fs:
        k=floor["axis"]
        if floor["type"]!="plane" or k is None:continue
        near=[fs[j] for j in floor["adj"]]
        for i in AXES[k]:
            arcs=[s for s in near if s["type"]=="cylinder" and s["axis"]==i and s["inward"]
                  and abs(s["sweep"]-math.pi/2)<.001]
            if len(arcs)!=2:continue
            c,d=arcs
            j=3-k-i
            r=c["radius"]
            if (abs(d["radius"]-r)>TOL or abs(c["origin"][k]-d["origin"][k])>TOL
                or abs(c["lo"][i]-d["lo"][i])+abs(c["hi"][i]-d["hi"][i])>TOL):continue
            rim=[fs[q] for q in set(c["adj"])&set(d["adj"]) if fs[q]["axis"]==k and q!=floor["id"] and fs[q]["type"]=="plane"]
            if len(rim)!=1:continue
            h=rim[0]["center"][k]-floor["center"][k]
            if abs(abs(h)-r)>TOL or h*floor["normal"][k]<0:continue
            o=vec(np.mean([floor["lo"],floor["hi"]],0))
            emit("圆底槽",[p["id"] for p in [floor,c,d,rim[0]]],o,k,
                 dict(width=rnd(abs(c["origin"][j]-d["origin"][j])+2*r),length=rnd(c["hi"][i]-c["lo"][i]),
                      h=h,long=i,short=j,radius=r,arc=c["id"]),profile=True)
        # A cylindrical outer journal with two inward half-round ends and a split planar floor.
        if any(s["type"]=="cylinder" for s in near):continue
        for i in AXES[k]:
            j=3-k-i
            walls=[s for s in near if s["type"]=="plane" and s["axis"]==j]
            if len(walls)!=2:continue
            common=set(walls[0]["adj"])&set(walls[1]["adj"])
            journals=[fs[v] for v in common if fs[v]["type"]=="cylinder" and not fs[v]["inward"] and fs[v]["axis"]==i]
            if len(journals)!=1:continue
            journal=journals[0]
            width=floor["hi"][j]-floor["lo"][j]
            arcs=[fs[t] for t in journal["adj"] if fs[t]["type"]=="cylinder" and fs[t]["axis"]==k and fs[t]["inward"]
                  and abs(2*fs[t]["radius"]-width)<TOL and set(fs[t]["adj"])&{s["id"] for s in walls}]
            ends=sorted({c["origin"][i] for c in arcs})
            if len(ends)!=2 or abs(sum(c["sweep"] for c in arcs)-math.tau)>.001:continue
            o=vec(np.mean([floor["lo"],floor["hi"]],0))
            if abs(o[j]-journal["origin"][j])>TOL or abs(2*o[i]-sum(ends))>TOL:continue
            h=journal["origin"][k]+floor["normal"][k]*journal["radius"]-o[k]
            if h*floor["normal"][k]<=0:continue
            emit("轴上长圆槽",[s["id"] for s in [floor,*arcs,*walls,journal]],o,k,
                 dict(length=rnd(ends[1]-ends[0]+width),width=rnd(width),long=i,short=j,h=h,ends=ends),profile=True)
    for f in features:
        if f["type"] in ("斜面","倒角") and set(f["faces"])<=used:
            f["controlledByLoop"]=True
            f["overlap"]=[g["id"] for g in features if g.get("profile") and set(f["faces"])<=set(g["faces"])]
        if f["type"]=="台阶" and len(set(f["faces"])&used)>=2:f["overlap"]=[g["id"] for g in features if g.get("profile") and len(set(f["faces"])&set(g["faces"]))>=2]
    # Group congruent openings only with the same sides, orientation and axial support.
    families=defaultdict(list)
    for f in features:
        if not f.get("profile") or not f["params"].get("through"):continue
        p=f["params"]
        families[(f["type"],f["axis"],*p["ends"],p["angle"],p["length"],p["width"],p["radius"])].append(f)
    for group in families.values():
        group.sort(key=lambda f:tuple(f["position"]))
        for n,f in enumerate(group):
            f["family"]=[t["id"] for t in group]
            f["ordinal"]=n
