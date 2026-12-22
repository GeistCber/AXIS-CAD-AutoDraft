"""Generate dimension candidates with geometric witnesses in part space."""
import math
from collections import defaultdict
from itertools import pairwise
from .topology import AXES, vec, rnd

VIEWS={"top":(0,1),"front":(0,2),"side":(1,2)}


def moved(p,k,v):
    q=list(p)
    q[k]=v
    return vec(q)


def candidates(data,groups,origin,method="mixed"):
    features=data["features"]
    results=[]
    tables=[]
    bygroup={f["group"]:f for f in features if f.get("group") and f.get("hole")}
    # A reconciled split wall can be appended after its parent array.
    bygroup.update({f["group"]:f for f in features if f.get("group") and f["type"]=="孔阵列"})
    def add(f,label,a,b,axis=None,kind="linear",view=None,category="结构",**info):
        if axis is not None:
            value=abs(a[axis]-b[axis])
        else:
            value=info.pop("value",math.dist(a,b))
        if value<.001:
            return
        possible=[v for v,axes in VIEWS.items() if axis in axes] if axis is not None else [view]
        view=view or possible[0]
        results.append(dict(fid=f["id"],refs=[f["id"]],label=label,category=category,
                            kind=kind,value=rnd(value),view=view,views=possible,axis=axis,
                            a=vec(a),b=vec(b),**info))
    def span(f,label,k,low,high,p=None,**kw):
        p=p if p is not None else f["position"]
        add(f,label,moved(p,k,low),moved(p,k,high),k,**kw)
    def angle(f,label,o,view,t,start=0,reach=10):
        if .001<t<179.9999:
            a,b=VIEWS[view]
            def ray(theta):
                q=list(o)
                q[a]+=reach*math.cos(math.radians(theta))
                q[b]+=reach*math.sin(math.radians(theta))
                return q
            add(f,label,ray(start),ray(start+t),kind="angle",view=view,center=vec(o),value=t,startAngle=start)
    def circular(f,label,o,r,phase=0,radial=False):
        a,b=VIEWS[f["view"]]
        tip=list(o)
        tip[a]+=r*math.cos(phase)
        tip[b]+=r*math.sin(phase)
        add(f,label,o,tip,kind="radius" if radial else "diameter",view=f["view"],
            value=r if radial else r*2,category="定形")
    from .controls import profile_dims
    byid={f["id"]:f for f in features}
    typical={}
    dense=sum(g["count"] for g in groups)>12
    for g in groups:
        f=bygroup.get(g["id"])
        if not f:
            continue
        pts=g["pts"]
        z=g["high"]
        pat=g["pattern"]
        ring=pat and pat["equal"] and len(pts)>=3
        # A rectangular grid is not an equal circular pattern unless all angular steps agree.
        if ring:
            x,y=pat["center"]
            start=min(math.degrees(math.atan2(v-y,u-x))%360 for u,v in pts)
            if start>pat["pitch"]-.001:
                start=0
            f["params"].update(start=rnd(start),pitch=pat["pitch"],pcd=pat["diameter"])
            angle(f,f'{len(pts)} 等分 · 起始 {rnd(start)}°',[x,y,z],"top",pat["pitch"],start,pat["diameter"]/2)
            for j in (0,1):
                span(f,"阵列中心"+"XY"[j],j,origin[j],(x,y)[j],[x,y,z],category="定位")
        if method=="ordinate" or (method=="mixed" and (len(pts)>10 or dense)):
            ordered=sorted(pts,key=lambda p:math.atan2(p[1]-pat["center"][1],p[0]-pat["center"][0])%math.tau) if pat else pts
            tables.extend(dict(group=g["label"],fid=f["id"],n=i+1,x=rnd(x-origin[0]),y=rnd(y-origin[1]),
                               point=[x,y],dia=g["dia"],z=z) for i,(x,y) in enumerate(ordered))
            if method!="ordinate":
                continue
        if ring and method!="ordinate":
            continue
        for k in (0,1):
            uniq=sorted({p[k] for p in pts})
            pp={p[k]:p+[z] for p in pts}
            if method=="symmetric" and len(uniq)==2 and abs(sum(uniq)-2*origin[k])<.001:
                add(f,"对称孔距 "+"XY"[k],pp[uniq[0]],pp[uniq[1]],k,category="定位",prefix="SYM ")
                continue
            for i,n in enumerate(uniq):
                if method in ("baseline","ordinate") or not i:
                    span(f,"孔位 "+"XY"[k],k,origin[k],n,pp[n],category="定位",
                         kind="ordinate" if method=="ordinate" else "linear")
                else:
                    if method!="chain" and i==1 and len(uniq)>2 and all(abs(b-a-(uniq[1]-uniq[0]))<.0005 for a,b in pairwise(uniq)):
                        step=rnd(uniq[1]-uniq[0])
                        add(f,"等距 "+"XY"[k],pp[uniq[0]],pp[uniq[-1]],k,category="定位",
                            pitch=step,count=len(uniq)-1,prefix=f"{len(uniq)-1}×{step:g} = ")
                        break
                    add(f,"孔距 "+"XY"[k],pp[uniq[i-1]],pp[n],k,category="定位")
        if len(pts)==2 and all(abs(a-b)>.001 for a,b in zip(*pts)):
            add(f,"孔中心真距",pts[0]+[z],pts[1]+[z],kind="aligned",view="top",category="参考")
    for f in features:
        k=f["axis"]
        a,b=AXES[k]
        p=f["params"]
        o=f["position"]
        name=f["type"]
        if f.get("profile"):
            start=len(results)
            profile_dims(f,byid,origin,add,span,angle,circular)
            if name=="圆底槽":
                arc=data["topology"]["faces"][p["arc"]]
                m=arc["axis"]
                center=arc["origin"][:]
                center[m]=o[m]
                tip=center[:]
                for j,dv in zip(AXES[m],(math.cos(arc["midAngle"]),math.sin(arc["midAngle"]))):
                    tip[j]+=p["radius"]*dv
                add(f,"槽底半径",center,tip,kind="radius",view=("side","front","top")[m],
                    value=p["radius"],supportArc=arc["id"])
            for d in results[start:]:
                d["control"]=True
                if "family" in f and not f["ordinal"] and d["category"]!="定位":
                    d["refs"]=f["family"][:]
                    d["through"]=True
                if name in ("局部壁厚","斜孔段"):
                    key=(name,d["label"],round(d["value"],3),k,round(p.get("dia",0),3),round(p.get("length",0),3))
                    if name=="斜孔段" and d["kind"]=="angle":
                        key=(name,"angle",k,round(p["dia"],3),round(p["length"],3))
                    d["typical"]=key not in typical or bool(f.get("review"))
                    typical.setdefault(key,d["id"] if "id" in d else f["id"])
                    d["example"]=typical[key]
            continue
        if f.get("controlledByLoop") or f.get("boreFloor"):
            continue
        if f.get("hole"):
            if f.get("group") and f["group"] not in {g["id"] for g in groups}:
                continue
            if not f.get("group"):
                circular(f,"侧孔孔径" if k!=2 else "孔段直径",o,p["dia"]/2)
                for i in (a,b):
                    span(f,"孔位 "+"XYZ"[i],i,origin[i],o[i],o,view=f["view"],category="定位")
            if name!="通孔":
                depth={"盲孔":"盲孔深","圆柱沉孔":"沉孔深"}.get(name)
                label="孔段跨度" if f["review"] or (depth and not f.get("depthVerified")) else depth or "孔段长"
                span(f,label,
                     k,p["lo"],p["hi"],moved(o,a,o[a]+p["dia"]/2),category="孔系")
        elif name in ("外圆","轴段","圆柱凸台"):
            circular(f,name+"直径",o,p["dia"]/2)
            if abs(p["length"]-data["size"][k])>.001:
                span(f,"轴段长" if name=="轴段" else "凸台高度" if name=="圆柱凸台" else "外圆段长",
                     k,p["lo"],p["hi"],moved(o,a,o[a]+p["dia"]/2))
        elif name in ("轴肩","壁厚"):
            span(f,name,a,o[a]+p["inner"],o[a]+p["outer"],moved(o,k,p["z"]),view=f["view"])
        elif name in ("内圆角","外圆角"):
            circular(f,name,o,p["R"],p["phase"],True)
        elif name in ("倒角","斜面","锥孔","锥轴"):
            if "r0" in p:
                v=next(v for v,axes in VIEWS.items() if set(axes)=={k,a})
                for z,r,lab in [(p["lo"],p["r0"],"始端"),(p["hi"],p["r1"],"末端")]:
                    if r>.001 and name!="倒角":
                        circular(f,name+lab,moved(o,k,z),r)
                if name=="倒角":
                    span(f,"倒角",k,p["lo"],p["hi"],moved(o,a,o[a]+p["r0"]),view=v,prefix="C")
                else:
                    span(f,"锥段长度",k,p["lo"],p["hi"],o,view=v)
                    apex=moved(o,k,p["lo"]-p["r0"]*p["length"]/(p["r1"]-p["r0"]))
                    base=(90 if k>a else 0)+(180 if p["r1"]<p["r0"] else 0)
                    prior=len(results)
                    angle(f,"锥面夹角",apex,v,p["angle"],base-p["angle"]/2)
                    if len(results)>prior:
                        results[-1]["generators"]=sorted((math.hypot(apex[k]-p["lo"],p["r0"]),
                                                         math.hypot(apex[k]-p["hi"],p["r1"])))
            else:
                face=data["topology"]["faces"][f["faces"][0]]
                low=face["lo"]
                q=moved(low,b,face["hi"][b] if p["sense"]<0 else low[b])
                standard=name=="倒角" and abs(p["angle"]-45)<.001
                span(f,name+"投影",a,low[a],face["hi"][a],q,view=f["view"],prefix="C" if standard else "")
                if not standard:
                    angle(f,name+"角",q,f["view"],p["angle"],0 if p["sense"]>0 else -p["angle"])
        elif f.get("prism"):
            i,j=p["long"],p["short"]
            for axis,role in ((i,"长"),(j,"厚" if name=="加强筋" else "宽")):
                span(f,name+role,axis,p["lo"][axis],p["hi"][axis],o,view=f["view"],category="定形")
            span(f,name+("高" if name=="矩形凸台" else "深"),k,o[k],o[k]+p["sign"]*p["depth"])
            if p["radius"]:
                circular(f,"端部半径",p["arcCenter"],p["radius"],p["arcPhase"],True)
                results[-1]["supportArc"]=p["arcFace"]
            for axis in (i,j):
                span(f,name+"中心"+"XYZ"[axis],axis,origin[axis],o[axis],o,view=f["view"],category="定位")
        elif name=="环形槽":
            span(f,"环形槽宽",a,o[a]+p["ri"],o[a]+p["ro"],o,view=f["view"])
            span(f,"环形槽深",k,o[k],o[k]+p["sign"]*p["depth"],moved(o,a,o[a]+p["ri"]))
        elif name=="薄壁":
            span(f,"薄壁厚",p["direction"],p["start"],p["end"],o,view=f["view"])
        elif name=="台阶" and not f.get("overlap"):
            span(f,"台阶 "+"XYZ"[k],k,p["lo"],p["hi"])
    return results,tables
