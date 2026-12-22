"""Orthographic detail sheets. All primitives and native definitions share one transform."""
import math
from collections import defaultdict
from .sheet import Page, fmt
from .planning import candidates, VIEWS


class Additional(Page):
    def layout(self):
        self.line("FRAME",(8,8),(412,8),(412,289),(8,289),(8,8))
        self.box(8,8,404,15)
        self.box(8,8,4,15,"CUT")
        self.text(16,15.8,"AXIS",6,"INK",bold=True)
        self.text(208,15.8,self.title,5,"INK","middle",bold=True)
        self.text(405,15.8,self.code,4,"INK","end",bold=True)
        for y in (23,258):
            self.line("FRAME",(8,y),(412,y))




def partitions(dims):
    byview=defaultdict(list)
    for d in dims:
        byview[d["view"]].append(d)
    for v,items in byview.items():
        while items:
            batch=[]
            counts=[0,0]
            for d in items[:]:
                if d["axis"] is None or d["kind"]=="ordinate":
                    if batch:
                        break
                    items.remove(d)
                    batch.append(d)
                    break
                i=VIEWS[v].index(d["axis"])
                if counts[i]<2:
                    counts[i]+=1
                    batch.append(d)
                    items.remove(d)
            yield v,batch


def render_dim(pg,d,p,q,trans,slot,rect):
    x,y,w,h=rect
    k=d["kind"]
    begin=len(pg.objects)
    s=pg.scale
    prefix=d.get("prefix","")
    label=prefix+fmt(d["value"])
    adj=d.get("offset",0)
    if d.get("reference"):
        label="("+label+")"
    extra={}
    if k in ("linear","ordinate"):
        vert=VIEWS[d["view"]].index(d["axis"])==1
        off=(x+w+8 if slot else x-8) if vert else (y-8 if slot else y+h+8)
        off+=adj
        if k=="linear":
            pg.dimension(p,q,off,vert)
            dm=pg.dims[-1]
            pg.objects.pop()
            lx,ly=dm["location"]
            length=d["value"]*s
            if length<2.4*len(label)+6:
                if vert:
                    ly=y+h/2
                    if length<5:
                        ly=y+h+3
                else:
                    lx=x+w/2
                pg.line("DIM",(off,min(ly,p[1])),(off,max(ly,p[1]))) if vert else pg.line("DIM",(min(lx,p[0]),off),(max(lx,p[0]),off))
            pg.text(lx,ly,label,3.45,"DIM","middle",angle=-90 if vert else 0,bold=True)
            dm.update(end=len(pg.objects),location=[lx,ly],prefix=prefix,reference=d.get("reference"))
            return dm
        end=(off,q[1]) if vert else (q[0],off)
        pg.line("DIM",q,end)
        pg.arrow(q,end)
        loc=(end[0]-4,end[1]-3)
        extra=dict(a=p,b=q,base=end,vertical=vert)
    elif k in ("diameter","radius"):
        loc=(x+w+11,y+h/2-10+adj)
        if k=="diameter" and not d.get("control"):
            q=(p[0]+(q[0]-p[0])*.8660254037844386,p[1]-(q[0]-p[0])*.5)
        pg.line("DIM",p,q,(loc[0]-9,loc[1]+3),(loc[0]+10,loc[1]+3))
        pg.arrow(q,p)
        label=("Ø" if k=="diameter" else "R")+label
        extra=dict(center=p,tip=q,prefix=prefix)
    elif k=="aligned":
        a=math.atan2(q[1]-p[1],q[0]-p[0])
        vx,vy=math.sin(a)*(8+adj),-math.cos(a)*(8+adj)
        u,v=(p[0]+vx,p[1]+vy),(q[0]+vx,q[1]+vy)
        pg.line("DIM",p,u,v,q)
        pg.arrow(u,v)
        pg.arrow(v,u)
        loc=((u[0]+v[0])/2+vx*.4,(u[1]+v[1])/2+vy*.4)
        extra=dict(a=p,b=q,base=u,distance=(8+adj)/s,prefix=prefix)
    else:
        center=trans(d["center"])
        a=d["startAngle"]
        def at(t,r):
            t=math.radians(t)
            return (center[0]+math.cos(t)*r,center[1]-math.sin(t)*r)
        radius=math.dist(p,center)+7 if "等分" in d["label"] else 14
        # A shallow taper can have a theoretical apex metres off the sheet.
        # Anchor extensions on the real generatrices, keeping that apex only
        # as the mathematical centre of the native 3-point angle.
        remote=d.get("generators") and (abs(center[0]-x-w/2)>92 or
                                         abs(center[1]-y-h/2)>(94 if h>62 else 43))
        if remote:
            near,far=(r*s for r in d["generators"])
            mid=a+d["value"]/2
            def clearance(r):
                xx,yy=at(mid,r+5)
                return min(xx-x+15,x+w+15-xx,yy-y+15,y+h+15-yy)
            radius=max([far+7]+([near-9] if near>15 else []),key=clearance)
            root=far if radius>far else near
            p,q=at(a,root),at(a+d["value"],root)
        radius=max(5,radius+adj)
        if not adj:
            from .quality import hits,text_box
            middle=a+d["value"]/2
            for delta in (() if remote else (0,5,-5,10,-10,16,22,28)):
                trial=radius+delta
                if trial<4:
                    continue
                atx,aty=at(middle,trial+5)
                limit=text_box((atx,aty,label+"°",3.5,"middle",0,True))
                if not (x-20<limit[0]<limit[2]<x+w+20 and y-18<limit[1]<limit[3]<y+h+18):
                    continue
                if not any(hits(aa,bb,limit) for obj,layer,lines,_ in pg.objects if obj=="path" and layer=="LINE"
                           for line in lines for aa,bb in zip(line,line[1:])):
                    radius=trial
                    break
        arc=[at(a+d["value"]*i/24,radius) for i in range(25)]
        pg.line("DIM",p if remote else center,arc[0])
        pg.line("DIM",q if remote else center,arc[-1])
        pg.line("DIM",*arc)
        pg.arrow(arc[0],arc[2])
        pg.arrow(arc[-1],arc[-3])
        loc=at(a+d["value"]/2,radius+5)
        if not adj:
            box=text_box((*loc,label+"°",3.5,"middle",0,True))
            if any(hits(aa,bb,box) for shape,layer,lines,_ in pg.objects if shape=="path" and layer=="LINE"
                   for line in lines for aa,bb in zip(line,line[1:])):
                loc=(x+w/2,y+h+11)
                pg.line("DIM",arc[12],(loc[0],loc[1]-3))
        extra=dict(center=center,a=p,b=q,base=arc[12],fixed_label=bool(remote))
        label=label[:-1]+"°)" if d.get("reference") else label+"°"
    pg.text(*loc,label,3.5,"DIM","middle",bold=True)
    dm=dict(start=begin,end=len(pg.objects),kind=k,location=loc,value=d["value"],reference=d.get("reference"),**extra)
    pg.dims.append(dm)
    return dm


def engineering(book,opts):
    data=book.data
    from .datum import datums
    from .schedule import choose,distribute,mark_dependencies
    book.datum=datums(data,opts)
    items,rows=candidates(data,book.groups,book.datum["origin"],opts.get("method","mixed"))
    from .indexes import index_pages,coordinate_rows,review_pages
    tabled=coordinate_rows(data,rows,book.datum["origin"],book.groups,opts.get("method","mixed"))
    book.rows=rows
    if tabled and opts.get("method","mixed")=="mixed":
        # Keep a distinct ID for every transverse hole coordinate and diameter.
        # The printed row must later prove each value or the candidate stays missing.
        from .topology import AXES
        axes={f["id"]:AXES[f["axis"]] for f in data["features"]}
        for d in items:
            if d["fid"] in tabled:
                if d["label"].startswith("孔位 "):
                    d["indexColumn"]=("x","y")[axes[d["fid"]].index(d["axis"])]
                elif d["label"] in ("侧孔孔径","孔段直径"):
                    d["indexColumn"]="dia"
    book.plan=choose(book,items,opts)
    from .necessity import classify,table_evidence
    classify(book)
    indexed=[d for d in book.plan if d.get("indexColumn") and not d["manual"]]
    book.plan=[d for d in book.plan if not d.get("indexColumn") or d["manual"]]
    for i,d in enumerate(book.plan):
        d["sequence"]=i+1
    from .controls import repeated_sections
    repeated_sections(book)
    adaptive=min(20,10+sum(not d.get("control") for d in book.plan)//12)
    budget={"compact":4,"standard":adaptive,"detail":max(36,min(64,adaptive*3))}.get(opts.get("mode"),10)
    # Seed independent value-and-direction families first. Repeated angles
    # with unrelated supports remain separate candidates, eligible for every
    # free slot and every subsequent measurement check.
    seeds=[]
    families=set()
    for d in book.plan:
        if (len(book.plan)>budget and not d["manual"] and opts.get("layout","grouped")=="grouped" and
                opts.get("mode") in ("standard","detail") and
                d["label"].startswith(("斜面","锥","倒角"))):
            k=d["axis"]
            family=(d["label"],d["kind"],k,d["value"],d["view"],d.get("startAngle"))
            if k is not None:
                family+=tuple(sorted((d["a"][k],d["b"][k])))
            if family in families:
                d["repeatProposal"]=True
                continue
            families.add(family)
        if not d.get("series") or d["manual"]:seeds.append(d)
    if opts.get("mode")!="compact":
        seeds=[d for d in seeds if not d.get("control")]
    groups=list(partitions(seeds))
    batches=distribute(groups,budget)
    # A side bore has no diameter on the overview. Reserve a separate cell when
    # its callout would otherwise fall outside the normal page budget.
    if opts.get("mode")!="compact":
        reserved={"侧孔孔径","孔段直径"}
        placed={d["id"] for _,batch in batches for d in batch}
        for view,batch in groups:
            required=[d for d in batch if d["label"] in reserved and d["id"] not in placed]
            if required:
                batches.append((view,required))
        batches.extend((d["view"],[d]) for d in book.plan if d["manual"] and d["id"] not in placed)
    mark_dependencies(book,batches)
    book.grouped=opts.get("layout","grouped")=="grouped" and opts.get("mode") in ("standard","detail")
    from .packing import compose
    if not (book.grouped and compose(book,batches)):
        if opts.get("mode")!="compact":
            from .controls import reserve
            reserve(book,batches)
        original(book,batches)
    index_pages(book,rows)
    book.deferred.extend(indexed)
    table_evidence(book)
    from .projections import draw_projection
    draw_projection(book,opts)
    from .presentation import supplement
    supplement(book,opts)
    if opts.get("mode")!="compact" and opts.get("ledger",True):
        review_pages(book)


def original(book,batches):
    data=book.data
    book.deferred=[d for d in book.plan if all(d not in batch for _,batch in batches)]
    book.plan=[d for _,batch in batches for d in batch]
    names={"top":"主视","front":"正投影","side":"右视"}
    tall=any(data["size"][VIEWS[v][1]]*book.scale>70 for v,_ in batches)
    capacity=2 if tall else 4
    for n,(v,batch) in enumerate(batches):
        if n%capacity==0:
            pg=Additional(book,[])
            pg.text(37,16,"/   特征尺寸    "+book.datum["name"],3.5)
            pg.line("NOTE",(210,23),(210,258))
            if not tall:
                pg.line("NOTE",(8,140.5),(412,140.5))
            book.pages.append(pg)
        cx=109+202*(n%2)
        cy=145 if tall else 87+117.5*((n%4)//2)
        i,j=VIEWS[v]
        s=pg.scale
        w,h=data["size"][i]*s,data["size"][j]*s
        # All views use an identical modelspace scale. A separate row handles tall views.
        def trans(p):
            return (cx+p[i]*s,cy-p[j]*s)
        pg.text(cx-93,cy-(111 if tall else 55),f"{n+1:02}   {names[v]}",3.3,"CUT",bold=True)
        desc="   ".join(f"{d['fid']} {d['label']}"+(f" ×{len(d['refs'])}" if len(d["refs"])>1 else "") for d in batch)
        pg.text(cx-65,cy-(111 if tall else 55),desc,min(3.2,200/max(1,len(desc))),"INK",bold=True)
        for key,layer in (("h","HIDDEN"),("v","LINE")):
            if data[v][key]:
                pg.add("path",layer,[[(cx+x*s,cy-y*s) for x,y in line] for line in data[v][key]])
        counts=defaultdict(int)
        for d in batch:
            p,q=trans(d["a"]),trans(d["b"])
            axis=d["axis"]
            dm=render_dim(pg,d,p,q,trans,counts[axis],(cx-w/2,cy-h/2,w,h))
            dm.update(id=d["id"],fid=d["fid"],refs=d["refs"])
            d.update(page=len(book.pages),location=dm["location"])
            counts[axis]+=1
    if len(batches)%capacity:
        start=len(batches)%capacity
        for cell in range(start,capacity):
            x=21+202*(cell%2)
            y=38+117.5*(cell//2)
            entries=[d for d in book.plan if d.get("page")==len(book.pages)]
            if cell==start:
                pg.text(x,y,"尺寸索引   /   mm · °",4.2,"INK",bold=True)
                for j,d in enumerate(entries[:14]):
                    yy=y+10+6.5*j
                    pg.text(x,yy,d["id"]+"    "+d["fid"],3,"NOTE")
                    pg.text(x+50,yy,d["label"],3.3)
                    pg.text(x+161,yy,fmt(d["value"])+("°" if d["kind"]=="angle" else ""),3.5,"DIM","end",bold=True)
            elif cell==start+1:
                pg.text(x,y,"定位基准   /   主视坐标系",4.2,"INK",bold=True)
                for j,value in enumerate(book.datum["origin"]):
                    pg.text(x,y+14+10*j,"XYZ"[j]+"     "+fmt(value)+" mm",4,"DIM")
                pg.text(x,y+52,"几何推荐基准，请结合安装面和工艺确认。",3.4,"NOTE")
            else:
                pg.text(x,y,"制图复核",4.2,"INK",bold=True)
                pg.text(x,y+14,f"待排候选   {len(book.deferred)}     /    实体面   {data['faces']}",4,"DIM")
                pg.text(x,y+26,"详见 engineering.json 的特征与几何关联记录。",3.4,"NOTE")
