"""Non-cardinal bores and paired webs. Intersections and rim evidence precede selection."""
from collections import defaultdict
import math
import numpy as np
from .topology import AXES,rnd,vec,TOL

def local_form(shape,topo,features,topo_faces):
    fs=topo["faces"]
    def record(name,ids,center,k,**params):
        f=dict(id=f"F{len(features)+1:04d}",type=name,solid=1,faces=sorted(set(ids)),position=vec(center),
               axis=k,params=params,confidence=.94,review="",view=("side","front","top")[k],
               status="pending",profile=True)
        features.append(f)
        return f
    # An inclined bore is represented in a plane containing the actual axis.
    # Disjoint cylinders on that axis are kept separate, even with equal radii.
    byends=defaultdict(list)
    for f in fs:
        if f["type"]!="cylinder" or not f["inward"] or not f.get("axialEnds"):continue
        rims=sorted(f["axialEnds"],key=lambda e:e["center"])
        if len(rims)!=2 or math.dist(*[e["center"] for e in rims])<.001:continue
        byends[(tuple(rims[0]["center"]),tuple(rims[1]["center"]),f["radius"])].append(f)
    caps=set()
    for (pt,other,r),walls in byends.items():
        if abs(sum(w["sweep"] for w in walls)-math.tau)>.0001:continue
        ends=[sorted(w["axialEnds"],key=lambda e:e["center"]) for w in walls]
        if any(abs(sum(pair[i]["span"] for pair in ends)-math.tau)>.0001 for i in range(2)):continue
        a,b=[fs[e["neighbor"]] for e in ends[0]]
        if a["type"]!="plane" or b["type"]!="plane":continue
        length=math.dist(pt,other)
        u=np.subtract(other,pt)/length
        if any(abs(np.dot(u,s["normal"]))<.99998 for s in (a,b)):continue
        k=int(np.argmin(np.abs(u)))
        if abs(u[k])>.00001:continue
        cap=lambda p:abs(p["area"]-math.pi*r*r)<max(.0002,r*r*1e-5)
        if cap(a):a,b,pt,other=b,a,other,pt
        if cap(a):continue
        if cap(b):caps.add(b["id"])
        record("斜盲孔" if cap(b) else "斜孔段",[w["id"] for w in walls]+[a["id"],b["id"]],pt,k,
               dia=2*r,end=list(other),length=rnd(length),depthVerified=bool(cap(b)),
               axisVector=vec(np.subtract(other,pt)/length),edgeIds=[e["edge"] for pair in ends for e in pair],
               endFaces=[a["id"],b["id"]])
    for f in features:
        if f["type"] in ("斜面","倒角") and set(f["faces"])<=caps:
            f["boreFloor"]=True
            f["overlap"]=[g["id"] for g in features if g["type"]=="斜盲孔" and set(f["faces"])<=set(g["faces"])]
    # A small difference in centres on a common shoulder is not evidence of coaxiality.
    for f in features:
        if f["type"]!="斜孔段":continue
        for point,face in zip([f["position"],f["params"]["end"]],f["params"]["endFaces"]):
            rings=[end for j in fs[face]["adj"] for end in fs[j].get("axialEnds",[]) if end["neighbor"]==face]
            differences=[math.dist(point,x["center"]) for x in rings if TOL<math.dist(point,x["center"])<.05*f["params"]["dia"]]
            if differences:
                f.update(review=f"台肩圆心相差 {min(differences):.5f} mm，核对轴线，不能默认同轴",confidence=.65)
    from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
    from OCP.gp import gp_Pnt,gp_Dir,gp_Lin
    intersection=None
    slopes=[f for f in fs if "exactNormal" in f and f["area"]>TOL]
    used=set()
    for f in slopes:
        if f["id"] in used:continue
        n=np.array(f["exactNormal"])
        k=int(np.argmin(np.abs(n)))
        if abs(n[k])>1e-8:continue
        for g in sorted((g for g in slopes if g["id"] not in used and
                         float(np.dot(n,g["exactNormal"]))<-.999999999),key=lambda g:math.dist(f["center"],g["center"])):
            h=float(np.dot(np.subtract(f["center"],g["center"]),n))
            if not TOL<h<.45*math.sqrt(min(f["area"],g["area"])):continue
            if math.dist(f["center"],g["center"])>math.sqrt(max(f["area"],g["area"]))*.65:continue
            # Test the trimmed patches themselves. The first opposite hit
            # must be the intended mate, without any intervening boundary.
            if intersection is None:
                intersection=IntCurvesFace_ShapeIntersector()
                intersection.Load(shape,1e-6)
            good=[]
            for seed in (np.array(f["center"]),np.array(g["center"])+n*h,(np.array(f["center"])+g["center"]+n*h)/2):
                intersection.Perform(gp_Lin(gp_Pnt(*seed),gp_Dir(*(-n))),-.001,h+.001)
                pts=sorted([(intersection.WParameter(j),intersection.Face(j)) for j in range(1,intersection.NbPnt()+1)],key=lambda p:p[0]) if intersection.NbPnt()==2 else []
                if (pts and abs(pts[0][0])<.0001 and abs(pts[1][0]-h)<.0001 and
                    pts[0][1].IsSame(topo_faces[f["id"]]) and pts[1][1].IsSame(topo_faces[g["id"]])):
                    good.append(seed)
            if not good:continue
            start=good[0]
            record("局部壁厚",[f["id"],g["id"]],start,k,end=vec(start-n*h),distance=rnd(h),hits=len(good))
            used.update([f["id"],g["id"]])
            break
