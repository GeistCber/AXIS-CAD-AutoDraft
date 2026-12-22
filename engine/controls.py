"""Candidate controls for matched profiles. Values derive from the two model points."""
import math
from .topology import AXES,vec

def profile_dims(f,features,origin,add,span,angle,circular):
    p=f["params"]
    k=f["axis"]
    a,b=AXES[k]
    o=f["position"]
    view=f["view"]
    kind=f["type"]
    def locate(title,axes=(a,b)):
        for axis in axes:
            span(f,title+"".join(["XYZ"[axis]]),axis,origin[axis],o[axis],o,category="定位",view=view)
    def move(u,d):
        return vec(x+d*t for x,t in zip(o,u))
    def true_length(title,t,u):
        v=next((i for i,x in enumerate(u) if abs(abs(x)-1)<1e-9),None)
        add(f,title,move(u,-t/2),move(u,t/2),v,"linear" if v is not None else "aligned",view,"定形")
    if p.get("through"):
        family=f.get("family",[f["id"]])
        points=[features[i]["position"] for i in family]
        nr=len(family)
        axes=[i for i in (a,b) if len({q[i] for q in points})>1]
        pattern=nr>=2 and len(axes)==1 and all(abs((points[i][axes[0]]-points[0][axes[0]])-i*(points[1][axes[0]]-points[0][axes[0]]))<.0002 for i in range(2,nr))
        if f.get("ordinal"):
            if not pattern:locate("中心")
            return
        locate("首件中心" if nr>1 else "中心")
        if pattern:
            add(f,"槽节距",o,points[1],axes[0],view=view,category="定位",members=family)
        title={"矩形通槽":"通槽","长圆通槽":"长圆槽","圆角通窗":"通窗","双扁通孔":"双扁孔"}[kind]
        if kind=="双扁通孔":
            circular(f,"母圆直径",o,p["length"]/2,math.radians(p["angle"]))
            true_length("对边",p["width"],p["v"])
        else:
            true_length(title+"长",p["length"],p["u"])
            true_length(title+"宽",p["width"],p["v"])
        if .0005<p["angle"]<179.999 and abs(p["angle"]-90)>.0005:
            angle(f,"槽方向",o,view,p["angle"],reach=p["length"]/2)
    elif kind in ("轴上长圆槽","圆底槽"):
        i,j=p["long"],p["short"]
        title="轴槽" if kind=="轴上长圆槽" else "底槽"
        for axis,t in [(i,"长"),(j,"宽")]:
            value=p["length" if axis==i else "width"]
            span(f,title+t,axis,o[axis]-value/2,o[axis]+value/2,o,view=view)
        span(f,title+"深",k,o[k],o[k]+p["h"],o,view=("side","front","top")[i])
        locate(title+"中心")
    elif kind=="局部壁厚":
        add(f,"法向壁厚",o,p["end"],kind="aligned",view=view)
    elif kind=="等分球窝":
        circular(f,"球窝直径",p["centers"][0],p["dia"]/2)
        circular(f,"球心分布圆",o,p["pcd"]/2)
        angle(f,"球窝等分",o,view,p["pitch"],math.degrees(math.atan2(p["centers"][0][b]-o[b],p["centers"][0][a]-o[a])),p["pcd"]/2)
    elif kind in ("斜孔段","斜盲孔"):
        u=[(y-x)/p["length"] for x,y in zip(o,p["end"])]
        length=math.hypot(u[a],u[b])
        u=[t/length for t in u]
        normal=[0.,0.,0.]
        normal[a],normal[b]=-u[b],u[a]
        add(f,"斜孔直径",move(normal,-p["dia"]/2),move(normal,p["dia"]/2),kind="aligned",view=view,prefix="Ø")
        add(f,"斜孔深" if p["depthVerified"] else "斜孔轴向跨度",o,p["end"],kind="aligned",view=view)
        if p["depthVerified"]:
            locate("孔口")
            span(f,"孔口"+"XYZ"[k],k,origin[k],o[k],o,category="定位")
        t=math.degrees(math.atan2(u[b],u[a]))%180
        angle(f,"孔轴方向",o,view,t,reach=p["length"])

def reserve(book,batches):
    """Fill remaining degrees of freedom after the ordinary layout, never cap by count."""
    from .features import closed
    from collections import defaultdict
    features={f["id"]:f for f in book.data["features"]}
    fs=book.data["topology"]["faces"]
    byfeature=defaultdict(list)
    selected={d["id"] for _,group in batches for d in group}
    for d in book.plan:byfeature[d["fid"]].append(d)
    def request(d):
        if d["id"] not in selected:
            d["reserve"]=True
            selected.add(d["id"])
            batches.append((d["view"],[d]))
    for fid,items in byfeature.items():
        f=features[fid]
        if f.get("typicalContour",{}).get("first"):
            for d in items:
                if d["kind"]=="angle":
                    d["typicalOf"]=f["typicalContour"]
                    request(d)
        if f.get("profile"):
            for d in items:
                if d.get("typical",True) or d["manual"]:request(d)
        if f["type"] not in ("锥轴","锥孔") or f["review"] or any(d.get("series") for d in items):continue
        p=f["params"]
        if not min(p["r0"],p["r1"]):continue
        face=fs[f["faces"][0]]
        known={d["label"] for d in items if d["id"] in selected}
        if "锥段长度" not in known:continue
        full=[]
        adjacent=[]
        for end,z,r in (("始端",p["lo"],p["r0"]),("末端",p["hi"],p["r1"])):
            tag=f["type"]+end
            rims=[e for e in face.get("rims",[]) if abs(e["level"]-z)<.0002]
            if not closed([(e["angle"],e["sweep"]) for e in rims]):continue
            full.append(tag)
            for e in rims:
                neighbor=e["neighbor"]
                if fs[neighbor]["type"]!="cylinder" or abs(fs[neighbor]["radius"]-r)>.0002:continue
                if any(neighbor in g["faces"] for g in book.groups) or any(neighbor in row["faces"] for row in book.rows):
                    known.add(tag)
                    adjacent.append(tag)
        # For a 45-degree chamfer adjacent to an existing bore use the included angle.
        choices=(["锥面夹角"] if adjacent and abs(p["angle"]-90)<.0005 else [])+full+["锥面夹角"]
        for tag in choices:
            if len(known)>=3:break
            if tag in known:continue
            d=next((q for q in items if q["label"]==tag),None)
            if d:
                request(d)
                known.add(tag)
    for d in book.plan:
        if d["manual"]:request(d)


def repeated_sections(book):
    """Keep every station in the register. Never infer a thread specification."""
    from collections import defaultdict
    fs={f["id"]:f for f in book.data["features"]}
    stations=defaultdict(list)
    for f in fs.values():
        if f["type"]!="锥孔" or f["review"]:continue
        p=f["params"]
        if not min(p["r0"],p["r1"]):continue
        key=(f["axis"],tuple(f["position"][k] for k in AXES[f["axis"]]),p["r0"],p["r1"],p["length"])
        stations[key].append((p["lo"],f["id"]))
    repeats={}
    for row in stations.values():
        row.sort()
        if len(row)<3:continue
        pitches=[y[0]-x[0] for x,y in zip(row,row[1:])]
        if min(pitches)>.0002 and max(pitches)-min(pitches)<.0002:
            for _,fid in row[1:]:
                repeats[fid]=dict(first=row[0][1],pitch=pitches[0],count=len(row))
    for d in book.plan:
        if all(fid in repeats for fid in d["refs"]):
            d["series"]=[repeats[fid] for fid in d["refs"]]
