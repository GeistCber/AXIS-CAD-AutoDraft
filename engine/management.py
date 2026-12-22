"""Map the legacy overview to the same inspector as supplementary dimensions."""
import math


def register(book):
    book.overview=[]
    for index,page in enumerate(book.pages,1):
        for j,dim in enumerate(page.dims,1):
            if dim["id"].startswith("D"):
                continue
            gid=dim.get("group")
            source=gid or dim.get("sectionGroup")
            refs=[f["id"] for f in book.data["features"] if source and f.get("group")==source]
            if source and not refs:
                raise ValueError(f"H{source:02d} 未关联到孔壁，请重新解析 STEP 并核实圆柱面")
            fid=refs[0] if source else "F0001"
            dim["refs"]=refs or [fid]
            dim["fid"]=fid
            if gid:
                label="分度圆" if "PCD" in dim.get("prefix","") else "孔径"
                label+=" H%02d"%gid
            else:
                label=["外形 X","外形 Y","外形 Z"][j-1] if j<=3 else "断面直径"
            key="P"+label
            dim["id"]=("PH%03d"%gid+("P" if "PCD" in dim.get("prefix","") else "D")) if gid else f"P{index}N{j}"
            view="top" if gid or j<=2 else "front" if j==3 else "section"
            record=dict(id=dim["id"],fid=fid,refs=dim["refs"],page=index,value=dim["value"],kind=dim["kind"],
                        label=label,view=view,views=[view],category="孔系" if gid else "总体" if j<=3 else "参考",
                        location=dim["location"],overview=True)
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
