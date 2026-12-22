"""Build coordinate schedules for dense axial and transverse holes and a separate review ledger."""
from .topology import AXES,rnd
from .sheet import fmt


def coordinate_rows(data,rows,origin,groups,method):
    allowed={g["id"] for g in groups}
    holes=[f for f in data["features"] if f.get("hole") and (not f.get("group") or f["group"] in allowed)]
    transverse=[f for f in holes if not f.get("group")]
    include=len(transverse)>2 or len(data["features"])>24 or method=="ordinate"
    if include:
        for i,f in enumerate(transverse,1):
            rows.append(dict(group="S",n=i,fid=f["id"],dia=f["params"]["dia"]))
    features={f["id"]:f for f in data["features"]}
    for r in rows:
        f=features[r["fid"]]
        k=f["axis"]
        a,b=AXES[k]
        if "point" in r:
            group=next(g for g in groups if g["id"]==f["group"])
            owned=[set(ids) for pt,ids in zip(group["pts"],group["memberFaces"]) if pt==r["point"]]
            matches=[hole for hole in holes if hole.get("group")==f.get("group") and set(hole["faces"]) in owned and
                    abs(hole["params"]["dia"]-r["dia"])<.0002 and
                    all(abs(x-y)<.002 for x,y in zip(hole["position"][:2],r["point"]))]
            if len(matches)!=1:
                raise ValueError(f"孔表 {r['group']}.{r['n']} 无法唯一关联实体孔壁，请复核孔组")
            f=matches[0]
        if not f.get("hole") or not f.get("faces"):
            raise ValueError("孔表无确定孔壁，请复核来源面")
        r["faces"]=f["faces"]
        p=f["params"]
        center=r.get("point",[f["position"][a],f["position"][b]])
        r.update(axis=k,source=f["id"],x=rnd(center[0]-origin[a]),y=rnd(center[1]-origin[b]),
                 low=rnd(p.get("lo",0)-origin[k]),high=rnd(p.get("hi",0)-origin[k]),length=p.get("length",0))
    return {r["source"] for r in rows if "point" not in r}


def index_pages(book,rows):
    from .detail import Additional
    count=28 if book.grouped and len(rows)>22 else 22
    pitch=7.15 if count>22 else 9
    for n in range(0,len(rows),count):
        page=Additional(book,[])
        page.cells=[]
        page.hole_rows={}
        book.pages.append(page)
        page.text(37,16,"/   孔位表    "+book.datum["name"],3.5)
        page.text(17,31,"按孔轴读数     Z → X,Y     X → Y,Z     Y → X,Z      /      轴向区间与两平面坐标均相对所选原点",3.2,"NOTE")
        page.text(388,31,"mm",3.3,"DIM","end")
        head=["孔号","特征","轴","第一坐标","第二坐标","直径","下界","上界","段长"]
        for i,row in enumerate([None]+rows[n:n+count]):
            y=42+i*pitch
            if i%2==0:
                page.box(17,y-pitch/2,384,pitch,"PANEL")
            vals=head if not row else [row["group"]+"."+str(row["n"]),row["source"],"XYZ"[row["axis"]],
                                       *[fmt(row[k]) for k in ("x","y","dia","low","high","length")]]
            if row:
                row.update(page=len(book.pages),location=[68,y])
                page.hole_rows[i]=row
            for j,value in enumerate(vals):
                page.cells.append((len(page.objects),i,j))
                page.text(22+j*42,y,value,3.5,"INK" if not row else "DIM",bold=not row)
        page.text(17,249,"段长指解析圆柱的轴向范围。台阶与相交开口分别列出，请按原实体确认加工深度。",3,"NOTE")


def review_pages(book):
    from .detail import Additional
    deferred=book.deferred
    if book.grouped and len(deferred)>12:
        from .register import schedule
        if schedule(book):
            return
    for n in range(0,len(deferred),44):
        page=Additional(book,[])
        book.pages.append(page)
        page.text(37,16,"/   待排尺寸复核",3.55)
        page.text(17,31,"以下为几何候选，未计入图面标注。请按特征编号在尺寸面板选取，核实后使用「优先入图」。",3.35,"CUT")
        for j in (0,1):
            x=16+196*j
            if n+22*j>=len(deferred):
                break
            for i,d in enumerate([None]+deferred[n+22*j:n+22*(j+1)]):
                y=42+i*9
                if i%2==0:
                    page.box(x,y-4.5,191,9,"PANEL")
                if d:
                    a,b=AXES[{"top":2,"front":1,"side":0}[d["view"]]]
                    pos=[(d["a"][t]+d["b"][t])/2 for t in (a,b)]
                    lab=d["label"]
                    if len(lab)>13:
                        lab=lab[:12]+"…"
                    left=fmt(d["value"])+("°" if d["kind"]=="angle" else "")
                    values=[d["fid"],lab,left,{"top":"XY","front":"XZ","side":"YZ"}[d["view"]],
                            " / ".join(fmt(m) for m in pos)]
                    d["ledger"]=dict(page=len(book.pages),location=[x+17,y])
                else:
                    values=["特征","待排项","几何值","平面","定义点中点 · 中心系"]
                for dx,value in zip((3,27,83,114,134),values):
                    page.text(x+dx,y,value,min(3.1,85/max(1,len(value))),"FRAME" if d else "INK",bold=not d)
        page.text(17,249,"定位用中心系坐标，角度单位为度，其余单位为毫米。图面尺寸与人工指定要求优先。",3,"NOTE")
