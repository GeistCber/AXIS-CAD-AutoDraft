"""Map the legacy overview to the same inspector as supplementary dimensions."""
import math


def sources(book,dim):
    """Bind a callout to the cylinder that its arrow actually touches."""
    features=book.data.get("features",[])
    if "outlineAxis" in dim:
        owner=next((f for f in features if f["type"]=="外形"),None)
        if owner is None:
            raise ValueError("总长宽高缺少外形特征，请重新解析模型")
        return [owner["id"]]
    group=dim.get("group") or dim.get("sectionGroup")
    rec=next((g for g in book.groups if group and g["id"]==group),None)
    if rec is None:
        raise ValueError("无法确定尺寸的机械特征，不允许自动绑定整件")
    linked=[f for f in features if f.get("group")==group]
    holes=[f for f in linked if f.get("hole")]
    if len(holes)!=rec["count"]:
        raise ValueError(f"H{group:02d} 实际孔壁与孔数不一致，请核对圆柱面")
    if "PCD" in dim.get("prefix",""):
        hits=[f for f in linked if f["type"]=="孔阵列"]
    elif dim.get("sectionGroup"):
        hits=holes
    else:
        x,y=dim["center"]
        point=((x-111)/book.scale,(123-y)/book.scale)
        hits=[f for f in holes if math.dist(f["position"][:2],point)<.001]
    if len(hits)!=1:
        raise ValueError(f"H{group:02d} 无法唯一定位标注的目标圆柱或阵列")
    return [hits[0]["id"]]+[f["id"] for f in linked if f is not hits[0]]


def register(book):
    book.overview=[]
    for index,page in enumerate(book.pages,1):
        for j,dim in enumerate(page.dims,1):
            if dim["id"].startswith("D"):
                continue
            gid=dim.get("group")
            fid=dim["fid"]
            if gid:
                label="分度圆" if "PCD" in dim.get("prefix","") else "孔径"
                label+=" H%02d"%gid
            else:
                label="外形 "+"XYZ"[dim["outlineAxis"]] if "outlineAxis" in dim else "断面直径"
            dim["id"]=("PH%03d"%gid+("P" if "PCD" in dim.get("prefix","") else "D")) if gid else f"P{index}N{j}"
            view="section" if dim.get("sectionGroup") else "front" if dim.get("outlineAxis")==2 else "top"
            record=dict(id=dim["id"],fid=fid,refs=dim["refs"],page=index,value=dim["value"],kind=dim["kind"],
                        label=label,view=view,views=[view],category="总体" if "outlineAxis" in dim else "孔系",
                        location=dim["location"],overview=True)
            for key in ("outlineAxis","group","sectionGroup","prefix"):
                if key in dim:
                    record[key]=dim[key]
            book.overview.append(record)
            edit=book.options.get("edits",{}).get(dim["id"],{})
            if edit.get("hide"):
                record["hidden"]=True
                continue
            shift=float(edit.get("offset",0))/book.factor
            if not math.isfinite(shift) or abs(shift)>90/book.factor:
                raise ValueError("总图偏移超出范围")
            if shift:
                move_text(page,dim,shift)
                record["location"]=dim["location"]
        hide={d["id"] for d in book.overview if d.get("hidden")}
        if hide:
            keep=[]
            for d in page.dims:
                if d["id"] in hide:
                    for i in range(d["start"],d["end"]):
                        page.objects[i]=("path","DIM",[],0)
                else:
                    keep.append(d)
            page.dims=keep
    book.dims=[d for page in book.pages for d in page.dims]


def mark_sections(book):
    """Parenthesise a section only if the same bore has a visible size callout."""
    overview={r["id"]:r for r in getattr(book,"overview",[])}
    diameters={d["group"]:d for d in book.dims if d.get("group") and d["kind"]=="diameter"
               and "PCD" not in d.get("prefix","") and not d.get("reference")}
    for page in book.pages:
        for dim in page.dims:
            if not dim.get("sectionGroup"):
                continue
            source=diameters.get(dim["sectionGroup"])
            reference=bool(source and source["fid"]==dim["fid"] and
                           set(source["refs"])==set(dim["refs"]) and abs(source["value"]-dim["value"])<.0002)
            dim.update(reference=reference,prefix="Ø",derivedFrom=[source["id"]] if reference else [])
            if dim["id"] in overview:
                overview[dim["id"]].update(reference=reference,prefix=dim["prefix"],derivedFrom=dim["derivedFrom"],
                      category="参考" if reference else "孔系",
                      reason="同一孔壁已标注直径，断面括号值仅供参考" if reference else "断面保留该孔壁的唯一可见直径")
            for i in range(dim["start"],dim["end"]):
                kind,layer,value,group=page.objects[i]
                if kind=="text":
                    x,y,label,*rest=value
                    text="Ø"+label
                    page.objects[i]=(kind,layer,(x,y,"("+text+")" if reference else text,*rest),group)


def move_text(page,d,shift):
    x,y=d["location"]
    dx,dy=(shift,0) if d.get("vertical") else (0,shift)
    d["location"]=[x+dx,y+dy]
    for i in range(d["start"],d["end"]):
        typ,layer,value,g=page.objects[i]
        if typ=="text":
            a,b,*rest=value
            page.objects[i]=(typ,layer,(a+dx,b+dy,*rest),g)
        elif typ=="fill" and layer=="WHITE":
            page.objects[i]=(typ,layer,[(a+dx,b+dy) for a,b in value],g)
        elif typ=="path" and d["kind"]=="diameter":
            page.objects[i]=(typ,layer,[[line[0]]+[(a+dx,b+dy) for a,b in line[1:]] for line in value],g)
