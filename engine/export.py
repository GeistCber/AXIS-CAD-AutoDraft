"""Export a shared Sheet without rasterizing the geometry."""
import csv
import math
import os
from pathlib import Path

from .sheet import COLORS,WIDTH,DASH
from .cadlinks import attach, members


def pdf(sheet,path):
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    fonts=Path(os.environ.get("WINDIR","."))/"Fonts"
    normal,bold="AxisSans","AxisBold"
    if (fonts/"Deng.ttf").exists():
        if normal not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(normal,str(fonts/"Deng.ttf")))
            pdfmetrics.registerFont(TTFont(bold,str(fonts/"Dengb.ttf")))
    else:
        normal=bold="STSong-Light"
        pdfmetrics.registerFont(UnicodeCIDFont(normal))
    out=Canvas(str(path),pagesize=tuple(v*mm for v in sheet.papersize),pageCompression=1)
    out.setTitle(sheet.title)
    out.setAuthor("Axis")
    for page in sheet.pages:
        draw_page(page,out,normal,bold)
        out.showPage()
    out.save()


def draw_page(sheet,out,normal,bold):
    from reportlab.lib.colors import HexColor
    from reportlab.lib.units import mm
    out.scale(mm*sheet.factor,mm*sheet.factor)
    out.setLineJoin(1)
    out.setLineCap(1)
    for kind,layer,v,g in sheet.objects:
        if kind in ("row","hit"):
            continue
        color=HexColor(COLORS[layer])
        out.setStrokeColor(color)
        out.setFillColor(color)
        out.setLineWidth(WIDTH[layer])
        out.setDash(DASH.get(layer,[]))
        if kind in ("fill","path"):
            p=out.beginPath()
            for line in ([v] if kind=="fill" else v):
                if not line:
                    continue
                p.moveTo(line[0][0],297-line[0][1])
                for x,y in line[1:]:
                    p.lineTo(x,297-y)
                if kind=="fill":
                    p.close()
            out.drawPath(p,stroke=int(kind=="path"),fill=int(kind=="fill"))
        elif kind=="circle":
            x,y,r=v
            out.circle(x,297-y,r)
        elif kind=="text":
            x,y,val,h,align,angle,strong=v
            out.saveState()
            out.translate(x,297-y)
            out.rotate(-angle)
            out.setFont(bold if strong else normal,h)
            method={"start":out.drawString,"end":out.drawRightString,"middle":out.drawCentredString}
            method[align](0,-h*.335,val)
            out.restoreState()


def coordinates(sheet,path):
    # UTF-8 BOM for Excel. Coordinates are in the selected view, not the input world.
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.writer(f)
        writer.writerow(["主视方向","孔段组","序号","X/mm","Y/mm","直径/mm","Z下界/mm","Z上界/mm","轴向跨度/mm",
                         "分度圆直径/mm","相对+X角度/度","等分","分度圆心X/mm","分度圆心Y/mm","主视中心系原点相对图纸基准X","同Y","同Z","基准X/mm","基准Y/mm","基准下界/mm","基准上界/mm"])
        for h in sheet.groups:
            p=h["pattern"]
            def ang(pt):
                a=math.degrees(math.atan2(pt[1]-p["center"][1],pt[0]-p["center"][0]))%360
                return round(a,4)%360
            for i,(x,y) in enumerate(sorted(h["pts"],key=ang if p else None)):
                row=[sheet.data["axis"],h["label"],i+1,x,y,h["dia"],h["low"],h["high"],h["depth"]]
                if p:
                    row.extend([p["diameter"],ang((x,y)),"是" if p["equal"] else "否",*p["center"]])
                else:
                    row.extend([""]*5)
                datum=sheet.datum.get("origin",[0,0,0])
                row.extend([-v for v in datum]+[round(x-datum[0],5),round(y-datum[1],5),round(h["low"]-datum[2],5),round(h["high"]-datum[2],5)])
                writer.writerow(row)


def dxf(sheet,path):
    import ezdxf
    from ezdxf.enums import TextEntityAlignment as Align
    # Create only the named styles used here. The generic preset also installs
    # unrelated fonts and dimension styles which can trigger substitution on open.
    doc=ezdxf.new("R2013",setup=False,units=ezdxf.units.MM)
    doc.styles.get("Standard").dxf.font="simhei.ttf"
    s=sheet.scale
    doc.header["$MEASUREMENT"]=1
    doc.header["$LTSCALE"]=1/s
    doc.header["$LWDISPLAY"]=0
    colors={"DIM":4,"LINE":7,"PITCH":3,"CUT":30,"HIDDEN":8,"CENTER":151,"HATCH":9,"NOTE":8}
    for name in COLORS:
        lt="CONTINUOUS"
        if name in DASH:
            lt="AX_"+name
            parts=[x if i%2==0 else -x for i,x in enumerate(DASH[name])]
            doc.linetypes.add(lt,[sum(DASH[name]),*parts])
        weight=min((13,15,18,20,25,30,35,40,50),key=lambda w:abs(w-WIDTH[name]*100))
        doc.layers.add("AX_"+name,color=colors.get(name,7),linetype=lt,lineweight=weight)
    doc.styles.add("AX_CN",font="simhei.ttf")
    style=doc.dimstyles.new("AX_MM",dxfattribs={"dimscale":1/s,"dimlfac":1,"dimdec":3,
            "dimzin":8,"dimtxt":2.6,"dimasz":2,"dimexe":1.5,"dimexo":.9,"dimgap":.6,
            "dimtad":1,"dimtxsty":"AX_CN","dimtih":0,"dimtoh":1,"dimdsep":46})
    doc.appids.add("AXIS")
    doc.appids.add("AXIS_CELL")
    doc.appids.add("AXIS_REGISTER")
    doc.appids.add("AXIS_BREP")
    doc.appids.add("AXIS_HOLE")
    m=doc.modelspace()
    span=420+432*(len(sheet.pages)-1)
    for idx,page in enumerate(sheet.pages):
        dxf_page(page,doc,m,Align,432*idx,style)
    # The floating AutoCAD command history occupies the lower part of the view.
    height=max(416,span*.68)
    doc.set_modelspace_vport(height=height/s,center=(span/2/s,(148.5-.13*height)/s))
    doc.viewports.get("*Active")[0].dxf.aspect_ratio=2.34
    m.dxf.extmin=(8/s,8/s,0)
    m.dxf.extmax=((span-8)/s,289/s,0)
    doc.saveas(str(path))


def dxf_page(sheet,doc,m,Align,offset,style):
    s=sheet.scale
    def pos(p):
        return ((offset+p[0])/s,(297-p[1])/s)
    cells={idx:(r,c) for idx,r,c in getattr(sheet,"cells",[])}
    def primitive(space,item,index=None):
        kind,layer,v,g=item
        attr={"layer":"AX_"+layer}
        if kind=="path":
            for line in v:
                if len(line)<2:
                    continue
                if len(line)==2:
                    space.add_line(pos(line[0]),pos(line[1]),dxfattribs=attr)
                else:
                    space.add_lwpolyline([pos(pt) for pt in line],dxfattribs=attr)
        elif kind=="circle":
            x,y,r=v
            space.add_circle(pos((x,y)),r/s,dxfattribs=attr)
        elif kind=="fill" and len(v)==3:
            space.add_solid([pos(p) for p in v],dxfattribs=attr)
        elif kind=="text":
            x,y,val,h,align,angle,strong=v
            a={"start":Align.MIDDLE_LEFT,"end":Align.MIDDLE_RIGHT,"middle":Align.MIDDLE_CENTER}[align]
            label=space.add_text(val,height=h*.74/s,rotation=-angle,dxfattribs={**attr,"style":"AX_CN"}).set_placement(pos((x,y)),align=a)
            if index in cells:
                r,c=cells[index]
                label.set_xdata("AXIS_CELL",[(1070,offset//432+1),(1070,r),(1070,c),(1040,1/s)])
                if c==1 and r in getattr(sheet,"hole_rows",{}):
                    row=sheet.hole_rows[r]
                    label.set_xdata("AXIS_HOLE",[(1070,r),(1000,row["source"]),(1070,row["axis"]),
                        (1040,row["dia"]),(1040,row["low"]),(1040,row["high"]),
                        *((1071,f) for f in row["faces"])])
            if index in getattr(sheet,"register",{}):
                rec,pending=sheet.register[index]
                label.set_xdata("AXIS_REGISTER",[(1000,rec["id"]),(1000,rec["fid"]),(1040,rec["value"]),(1070,int(pending))])
                attach(label,rec)

    native={dm["start"]:dm for dm in sheet.dims}
    i=0
    while i<len(sheet.objects):
        if i not in native:
            kind,layer,values,_=sheet.objects[i]
            if layer=="HATCH" and i+1<len(sheet.objects) and sheet.objects[i+1][:2]==("path","LINE") and values:
                from .section_fill import add_hatch
                if add_hatch(m,sheet.objects[i+1][2],pos,s):
                    i+=1
                    continue
            primitive(m,sheet.objects[i],i)
            i+=1
            continue
        dm=native[i]
        # Store true definition points and their nominal measurement in model millimetres.
        # A custom anonymous display block preserves arrow and leader placement on import.
        attr={"layer":"AX_DIM"}
        if dm["kind"]=="linear":
            ent=m.add_linear_dim(pos(dm["base"]),pos(dm["a"]),pos(dm["b"]),
                            angle=90 if dm["vertical"] else 0,text=dm.get("prefix","")+"<>",dimstyle=style.dxf.name,dxfattribs=attr)
        elif dm["kind"]=="aligned":
            ent=m.add_aligned_dim(pos(dm["a"]),pos(dm["b"]),dm["distance"],dimstyle=style.dxf.name,dxfattribs=attr)
            # ezdxf 1.4 creates a rotated linear dimension at the current
            # slope. Preserve the aligned type when either endpoint moves.
            attrs=ent.dimension.dxf
            attrs.dimtype=(attrs.dimtype & ~15) | 1
            if dm.get("prefix"):attrs.text=dm["prefix"]+"<>"
            # Keep group 50 as well. ezdxf projects onto it for readback.
        elif dm["kind"]=="radius":
            ent=m.add_radius_dim(pos(dm["center"]),mpoint=pos(dm["tip"]),dimstyle=style.dxf.name,dxfattribs=attr)
        elif dm["kind"]=="angle":
            ent=m.add_angular_dim_3p(pos(dm["base"]),pos(dm["center"]),pos(dm["a"]),pos(dm["b"]),
                                     dimstyle=style.dxf.name,dxfattribs=attr)
        elif dm["kind"]=="ordinate":
            add=m.add_ordinate_y_dim if dm["vertical"] else m.add_ordinate_x_dim
            delta=tuple(x-y for x,y in zip(pos(dm["base"]),pos(dm["b"])))
            ent=add(pos(dm["b"]),delta,origin=pos(dm["a"]),dimstyle=style.dxf.name,dxfattribs=attr)
        else:
            # The native diametric measurement already includes the diameter sign.
            # DXF 15 is the chord end AutoCAD connects to the label. ezdxf
            # assigns mpoint to DXF 10, the opposite end of that diameter.
            opposite=tuple(2*c-t for c,t in zip(dm["center"],dm["tip"]))
            ent=m.add_diameter_dim(pos(dm["center"]),mpoint=pos(opposite),dimstyle=style.dxf.name,
                                   text=dm["prefix"]+"<>",dxfattribs=attr,
                                   override={"dimtad":0,"dimtofl":0,"dimcen":0,"dimtih":1})
            ent.commit()
            ent.dimension.dxf.dimtype |= 128
        dim=ent.dimension
        if dm.get("reference"):
            dim.dxf.text="("+dm.get("prefix","")+"<>)"
        if dm.get("fixed_label"):
            # DXF flag 128 retains the chosen text point on host regeneration.
            dim.dxf.dimtype |= 128
            if dm["kind"]=="linear":
                dim.set_acad_dstyle(dict(dimtmove=2,dimtad=0,dimtoh=0,dimtih=0))
            elif dm["kind"]=="angle":
                dim.set_acad_dstyle(dict(dimtmove=1,dimtad=0))
            elif dm["kind"]=="radius":
                dim.set_acad_dstyle(dict(dimtmove=0,dimtad=0,dimtih=1,dimtoh=1))
        links=members(dm)
        dim.set_xdata("AXIS",[(1000,dm["id"]),(1000,links[0]),(1040,float(dm["value"]))]+
                      [(1000,key) for key in links[1:]])
        attach(dim,dm)
        measured=dim.get_measurement()
        if dm["kind"]=="ordinate":
            measured=abs(measured[int(dm["vertical"])])
        if abs(measured-dm["value"])>.0002:
            raise ValueError(f"DXF 标注与几何实测不一致 {dm['id']} {measured} vs {dm['value']}")
        dim.dxf.text_midpoint=pos(dm["location"])
        block=doc.blocks.new_anonymous_block(type_char="D")
        dim.dxf.geometry=block.name
        for item in sheet.objects[i:dm["end"]]:
            primitive(block,item)
        i=dm["end"]


def export(sheet,folder):
    folder=Path(folder)
    folder.mkdir(exist_ok=True,parents=True)
    if sheet.quality and sheet.marked:
        import json
        payload=dict(covered=sheet.covered,tabulated=sheet.tabulated,relationships=sheet.relations,overview=getattr(sheet,"overview",[]),quality=sheet.quality,notes=sheet.notes,paper=sheet.paper,views=sheet.views,settings=sheet.options,
                     hidden=getattr(sheet,"suppressed",[]),deferred=getattr(sheet,"deferred",[]),features=sheet.data["features"],dimensions=sheet.plan,datum=sheet.datum,coordinates=sheet.rows,
                     native=[{k:d[k] for k in ("id","fid","kind","value","refs","reference","witness") if k in d}
                             for d in sheet.dims])
        (folder/"engineering.json").write_text(json.dumps(payload,ensure_ascii=False),encoding="utf-8")
    pdf(sheet,folder/"sheet.pdf")
    coordinates(sheet,folder/"holes.csv")
    (folder/"sheet.svg").write_text("".join(sheet.svg()),encoding="utf-8")
    dxf(sheet,folder/"sheet.dxf")
