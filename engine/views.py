"""Compare orthographic directions before committing to a costly hidden-line calculation."""
from collections import Counter
import math
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepGProp import BRepGProp
from OCP.GeomAbs import GeomAbs_Plane,GeomAbs_Cylinder,GeomAbs_Cone
from OCP.GProp import GProp_GProps
from OCP.TopAbs import TopAbs_REVERSED
from .topology import cardinal


def score(candidates,faces,size):
    normals=[0.,0.,0.]
    supports=[0.,0.,0.]
    turns=Counter()
    profiles=Counter()
    for face in faces:
        surf=BRepAdaptor_Surface(face)
        t=surf.GetType()
        if t==GeomAbs_Plane:
            k=cardinal(surf.Plane().Axis().Direction().Coord())
            if k is not None:
                p=GProp_GProps()
                BRepGProp.SurfaceProperties_s(face,p)
                normals[k]+=p.Mass()
                supports[k]=max(supports[k],p.Mass())
        if t in (GeomAbs_Cylinder,GeomAbs_Cone):
            obj=surf.Cylinder() if t==GeomAbs_Cylinder else surf.Cone()
            k=cardinal(obj.Axis().Direction().Coord())
            if k is not None:
                profiles[k]+=1
                if face.Orientation()!=TopAbs_REVERSED and surf.LastUParameter()-surf.FirstUParameter()>3:
                    turns[k]+=1
    peak=max(turns,key=turns.get,default=-1)
    shaft=peak>=0 and size[peak]>1.18*max(s for i,s in enumerate(size) if i!=peak)
    family="轴类" if shaft else "法兰或回转件" if peak>=0 and max(c["positions"] for c in candidates)>2 else (
        "板类" if max(size)>3*min(size) else "箱体或支架" if max(supports)>0 else "异形")
    volume=math.prod(size)
    for k,c in enumerate(candidates):
        area=volume/size[k]
        main=area/(volume/min(size))
        flat=supports[k]/area
        holes=math.log1p(c["positions"])*2.25+math.log1p(c["segments"])*.35
        rotation=(2.7 if peak!=k else -3.0) if shaft else (.65 if peak==k else 0)
        density=math.log1p(profiles[k])/max(1,math.log1p(sum(profiles.values())))
        silhouette=normals[k]/max(sum(normals),.01)
        # Preserve the most informative hole direction unless there is strong axial evidence.
        retention=1.15 if c["positions"] and c["positions"]==max(q["positions"] for q in candidates) else 0
        score=retention+main*1.25+flat*.55+holes+rotation+.35*silhouette+density*.25
        c.update(score=round(float(score),4),support=round(float(flat),4),envelope=round(float(main),4),
                 rotation=rotation,profile=round(density,3),family=family)
    return max(candidates,key=lambda c:(c["score"],-c["thickness"]))


def extra_planes(features,base_y,size):
    # Interior cuts must actually pass through the target in the selected view.
    out=[]
    def priority(f):
        return (not f.get("prism"),f["type"] not in ("盲孔","锥形沉头孔","圆柱沉孔"),bool(f["review"]))
    targets=[f for f in features if f.get("prism") or f["type"] in
             ("盲孔","台阶孔","圆柱沉孔","锥形沉头孔","多级同轴孔","环形槽","键槽")]
    for f in sorted(targets,key=priority):
        k=0 if f["axis"]==1 else 1
        v=f["position"][k]
        if k==1 and abs(v-base_y)<.01 or abs(v)>=size[k]/2-.01:
            continue
        if any(t["axis"]==k and abs(t["offset"]-v)<.01 for t in out):
            continue
        letter=chr(66+len(out))
        out.append(dict(label=letter+"-"+letter,fid=f["id"],axis=k,offset=v,type=f["type"]))
        if len(out)==2:
            break
    return out
