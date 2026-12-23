"""A3 layout in paper mm. Geometry, preview, printing and CAD share the same primitives."""
import math
from itertools import pairwise
from html import escape
from .leaders import plan as route_leaders

COLORS={"FRAME":"#213345","LINE":"#152737","DIM":"#045f86","CENTER":"#337991",
        "CUT":"#b74d20","NOTE":"#51687c","HATCH":"#617c8e","HIDDEN":"#8e9ba8",
        "PITCH":"#117e86","PANEL":"#eef3f6","INK":"#102f43","WHITE":"#ffffff"}
WIDTH={"FRAME":.36,"LINE":.30,"DIM":.19,"CENTER":.15,"CUT":.23,"NOTE":.16,
       "HATCH":.15,"HIDDEN":.13,"PITCH":.21,"PANEL":0,"INK":.5,"WHITE":0}
DASH={"HIDDEN":(1.4,.85),"CENTER":(6,1,1,1),"PITCH":(3,1),"CUT":(8,1.5,1,1.5)}


def fmt(n):
    return f"{n:.3f}".rstrip("0").rstrip(".") if abs(n)>.00049 else "0"


def ratio(x):
    return "1 : "+fmt(1/x) if x<1 else fmt(x)+" : 1"


def fit_scale(limit):
    choices=[v*10**i for i in range(-6,7) for v in (1,1.25,1.5,2,2.5,10/3,4,5,6,8)]
    return max(s for s in choices if s<=limit*1.000001)


def hatch(contours,gap=2.1):
    # Clip 45-degree lines by parity. A broken contour never fills open space.
    edges=[(p,q) for line in contours for p,q in pairwise(line)]
    if not edges:
        return
    intercepts=[x+y for c in contours for x,y in c]
    k=min(intercepts)+.137
    while k<max(intercepts):
        hits=[]
        for (x,y),(u,v) in edges:
            a,b=x+y,u+v
            if (a<=k<b) or (b<=k<a):
                hits.append(x+(k-a)*(u-x)/(b-a))
        if len(hits)%2==0:
            hits.sort()
            for a,b in zip(hits[::2],hits[1::2]):
                if b-a>.03:
                    yield [(a,k-a),(b,k-b)]
        k+=gap*math.sqrt(2)


class LayoutFull(Exception):
    """A set of callouts needs more than one physical page."""


class Sheet:
    """A drawing set. Selection controls inclusion, capacity controls pagination."""
    capacity=8

    def __init__(self,data,title,code,selected=None,hidden=False,marked=True,centers=True,options=None):
        from .presentation import PAPERS
        from .datum import settings
        self.options=settings(options)
        self.paper=self.options.get("paper","A3")
        self.papersize=PAPERS[self.paper]
        self.factor=min(self.papersize[0]/420,self.papersize[1]/297)
        self.data=data
        self.title=title
        self.code=code
        ids=set(selected) if selected is not None else None
        self.groups=[g for g in data["groups"] if marked and (ids is None or g["id"] in ids)]
        self.hidden=hidden
        self.marked=marked
        self.centers=centers
        w,h,d=data["size"]
        self.scale=fit_scale(min(143/w,146/h,57/d)*self.factor)/self.factor
        self.pages=[]

        def append(groups):
            try:
                self.pages.append(Page(self,groups))
            except LayoutFull:
                if len(groups)<2:
                    raise ValueError("该孔组无法安排引线，请检查投影范围或更换视向")
                mid=(len(groups)+1)//2
                append(groups[:mid])
                append(groups[mid:])

        n=max(1,math.ceil(len(self.groups)/self.capacity))
        for j in range(n):
            append(self.groups[math.ceil(j*len(self.groups)/n):math.ceil((j+1)*len(self.groups)/n)])
        self.dims=[]
        self.quality={}
        self.notes={}
        self.views=[]
        self.relations=[]
        self.plan=[]
        # Outline and classic previews skip the engineering scheduler. They
        # still pass through the same review gate before an export is allowed.
        self.suppressed=[]
        self.tabulated=[]
        self.covered=[]
        self.rows=[]
        self.datum={}
        if self.marked and self.options.get("mode","classic")!="classic" and "features" in data:
            from .detail import engineering
            from .relations import relationships
            self.relations=relationships(data)
            engineering(self,self.options)
        for i,page in enumerate(self.pages,1):
            page.finish(i,len(self.pages))
            for j,dm in enumerate(page.dims,1):
                dm.setdefault("id",f"P{i}N{j}")
                if "fid" not in dm:
                    from .management import sources
                    dm["refs"]=sources(self,dm)
                    dm["fid"]=dm["refs"][0]
            self.dims.extend(page.dims)
        standard=self.options.get("mode","classic")!="classic" and self.marked
        if standard:
            from .management import register
            register(self)
        if self.dims or standard:
            from .management import mark_sections
            from .witness import attach
            mark_sections(self)
            attach(self)
        if standard:
            from .quality import inspect
            self.quality=inspect(self)

    def svg(self):
        if len(self.pages)==1:
            yield from self.pages[0].svg()
            return
        height=305*len(self.pages)-8
        yield f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 {height}" width="{self.papersize[0]}mm" height="{height*self.factor}mm">'
        for i,page in enumerate(self.pages):
            yield f'<g transform="translate(0 {305*i})">'
            yield from page.svg(nested=True)
            yield '</g>'
        yield '</svg>'


class Page:
    def __init__(self,book,groups):
        self.data,self.title,self.code=book.data,book.title,book.code
        self.factor,self.paper,self.papersize=book.factor,book.paper,book.papersize
        self.repeat=bool(book.pages and book.options.get("mode","classic")!="classic")
        self.scale,self.centers,self.hidden=book.scale,book.centers,book.hidden
        self.marked=book.marked
        self.groups=groups
        self.objects=[]
        self.dims=[]
        self.layout()

    def add(self,kind,layer,values,group=0):
        self.objects.append((kind,layer,values,group))

    def line(self,layer,*pts,g=0):
        self.add("path",layer,[pts],g)

    def box(self,x,y,w,h,layer="PANEL",g=0):
        self.add("fill",layer,[(x,y),(x+w,y),(x+w,y+h),(x,y+h)],g)

    def text(self,x,y,s,h=3,layer="FRAME",align="start",g=0,angle=0,bold=False):
        self.add("text",layer,(x,y,str(s),h,align,angle,bold),g)

    def arrow(self,tip,to,size=2,layer="DIM",g=0):
        x,y=tip
        a=math.atan2(to[1]-y,to[0]-x)
        dx,dy=size*math.cos(a),size*math.sin(a)
        self.add("fill",layer,[tip,(x+dx-dy*.17,y+dy+dx*.17),(x+dx+dy*.17,y+dy-dx*.17)],g)

    def dimension(self,p,q,offset,vertical=False):
        if not self.marked:
            return
        a,b=sorted([p,q],key=lambda v:v[int(vertical)])
        u,v=((offset,a[1]),(offset,b[1])) if vertical else ((a[0],offset),(b[0],offset))
        value=math.dist(u,v)/self.scale
        if value<.001:
            return
        start=len(self.objects)
        for point,end in [(a,u),(b,v)]:
            t=math.dist(point,end)
            if t<.1:
                continue
            dx=(end[0]-point[0])/t
            dy=(end[1]-point[1])/t
            self.line("DIM",(point[0]+dx*.9,point[1]+dy*.9),(end[0]+dx*1.5,end[1]+dy*1.5))
        self.line("DIM",u,v)
        self.arrow(u,v)
        self.arrow(v,u)
        x=(u[0]+v[0])/2-(2.8 if vertical else 0)
        y=(u[1]+v[1])/2-(0 if vertical else 2.9)
        self.text(x,y,fmt(value),3.65,"DIM","middle",angle=-90 if vertical else 0,bold=True)
        self.dims.append(dict(start=start,end=len(self.objects),kind="linear",a=a,b=b,base=u,
                              vertical=vertical,location=(x,y),value=value))

    def leader(self,route,dia,label,g,prefix,layer="DIM"):
        start=len(self.objects)
        x,y=route.end
        tx=x+route.sign*5
        tw=route.width
        cx=route.text[0]
        self.line(layer,route.tip,route.end,route.landing,g=g)
        self.arrow(route.tip,route.end,layer=layer,g=g)
        self.box(cx-tw/2-.8,y-2.4,tw+1.6,4.8,"WHITE",g)
        self.text(tx,y,label,2.95,layer,"end" if route.sign<0 else "start",g,bold=True)
        self.dims.append(dict(start=start,end=len(self.objects),kind="diameter",center=route.center,
                              location=route.text,tip=route.tip,value=dia,prefix=prefix,group=g))

    def view(self,key,x,y):
        s=self.scale
        def transform(lines):
            return [[(x+u*s,y-v*s) for u,v in line] for line in lines]
        if key=="section":
            v=transform(self.data[key])
            self.add("path","HATCH",list(hatch(v)))
        else:
            if self.hidden:
                self.add("path","HIDDEN",transform(self.data[key]["h"]))
            v=transform(self.data[key]["v"])
        self.add("path","LINE",v)
        return [pt for line in v for pt in line]

    def tag(self,x,y,num,title,subtitle):
        self.box(x,y-2.7,8.6,5.4,"INK")
        self.text(x+4.3,y,num,2.9,"WHITE","middle",bold=True)
        self.text(x+11,y,title,3.35,bold=True)
        self.text(x+33,y,subtitle,2.55,"NOTE")

    def layout(self):
        data=self.data
        s=self.scale
        w,h,d=[v*s for v in data["size"]]
        ax,ay=111,123
        bx,by=311,80
        sx,sy=311,189
        ox,oy=data["datum"]
        def top(p):
            return ax+s*p[0],ay-s*p[1]
        cx,cy=top((ox,oy))
        self.box(8,8,404,15)
        self.box(8,8,4,15,"CUT")
        self.text(16,15.8,"AXIS",6,"INK",bold=True)
        self.text(35,15.8,"/   机械零件工程图",3.6)
        self.text(208,15.8,self.title,5,"INK","middle",bold=True)
        self.text(405,15.8,self.code,4,"INK","end",bold=True)
        self.line("FRAME",(8,8),(412,8),(412,289),(8,289),(8,8))
        for y in (23,258):
            self.line("FRAME",(8,y),(412,y))
        self.line("FRAME",(222,23),(222,258))
        self.line("FRAME",(222,134),(412,134))
        self.tag(14,30,"01","主视图","PLAN   /   "+data["axis"])
        self.tag(228,30,"02","正投影","ELEVATION")
        self.tag(228,141,"03","断面图","SECTION   A – A")
        plan=self.view("top",ax,ay)
        elev=self.view("front",bx,by)
        cut=self.view("section",sx,sy)
        if not cut:
            self.text(sx,sy,"未生成有效断面，请更换主视方向",4,"CUT","middle")
        if self.centers:
            self.line("CENTER",(cx,ay-h/2-5),(cx,ay+h/2+5))
            for x,y in [(bx,by),(sx,sy)]:
                self.line("CENTER",(x+ox*s,y-d/2-5),(x+ox*s,y+d/2+5))
        if self.marked:
            self.line("CUT",(ax-w/2-7,cy),(ax+w/2+7,cy))
            for x in (ax-w/2-6,ax+w/2+6):
                self.line("FRAME",(x,cy-4.5),(x,cy+5))
                self.arrow((x,cy-4.5),(x,cy),2.7,"FRAME")
                self.text(x,cy+8.6,"A",3.4,"FRAME","middle",bold=True)
            # Anchor the extension lines to extrema, not to the bounding box corners.
            if plan and elev and not self.repeat:
                self.dimension((ax-w/2,min(plan)[1]),(ax+w/2,max(plan)[1]),42)
                self.dims[-1]["outlineAxis"]=0
                self.dimension((min(plan,key=lambda p:p[1])[0],ay-h/2),
                               (max(plan,key=lambda p:p[1])[0],ay+h/2),23,True)
                self.dims[-1]["outlineAxis"]=1
                self.dimension((max(elev,key=lambda p:-p[1])[0],by-d/2),
                               (max(elev,key=lambda p:p[1])[0],by+d/2),400,True)
                self.dims[-1]["outlineAxis"]=2
        if cut and self.marked and not self.repeat:
            # Only dimension coaxial sections with actual wall traces on both sides.
            spans=[]
            for g in self.groups:
                if g["count"]!=1 or math.dist(g["pts"][0],(ox,oy))>.001:
                    continue
                left=sx+(ox-g["dia"]/2)*s
                right=sx+(ox+g["dia"]/2)*s
                y=sy-g["low"]*s
                z=sy-g["high"]*s
                # A single vertex at a shoulder cannot prove that there is a
                # cylindrical wall in the cutting plane. Require two axial traces.
                from .witness import section_traces
                if section_traces(data,g):
                    spans.append((g["dia"],left,right,y,z,g["id"]))
            if spans:
                _,a,b,y,z,gid=max(spans)
                if b-a>14:
                    self.dimension((a,y),(b,y),224)
                    self.dims[-1]["sectionGroup"]=gid
                _,a,b,y,z,gid=min(spans)
                if len(spans)>1 and b-a>14:
                    self.dimension((a,z),(b,z),152)
                    self.dims[-1]["sectionGroup"]=gid
        self.callouts(top,cy)
        self.table()
        self.text(229,121,"外廓    "+"  ×  ".join(fmt(v) for v in data["size"])+"  mm",3.35,"DIM",bold=True)
        self.text(406,121,"视向   "+data["axis"],3,"NOTE","end")
        self.line("NOTE",(229,230),(405,230))
        self.text(229,237,"剖切位置    Y = "+fmt(oy)+" mm",3.1,"DIM",bold=True)
        self.text(406,237,"剖切坐标原点    主视包围盒中心",2.9,"NOTE","end")
        other=[c["axis"]+" 向 "+str(c["positions"])+" 处" for c in data.get("choices",[])
               if c["positions"] and c["axis"].strip("-")!=data["axis"].strip("-")]
        note="其他方向孔位    "+"   ·   ".join(other)+"    请切换视向复核" if other else "截线来自实体与平面的交线。斜孔、相交孔及开口槽需单独复核。"
        self.text(229,246,note,3.05,"CUT" if other else "NOTE")

    def callouts(self,top,cut_y):
        rings=set()
        jobs=[]
        labels=[]
        for h in self.groups:
            g=h["id"]
            pat=h["pattern"]
            if pat:
                c=top(pat["center"])
                r=pat["diameter"]*self.scale/2
                key=(round(c[0],2),round(c[1],2),round(r,2))
                if key not in rings:
                    self.add("circle","PITCH",(*c,r),g)
                    jobs.append(([c],r,"PCD Ø"+fmt(pat["diameter"]),True))
                    labels.append((h,pat["diameter"],"PCD "))
                    rings.add(key)
            pts=[top(p) for p in h["pts"]]
            rad=h["dia"]*self.scale/2
            for x,v in pts:
                if self.centers and h["count"]>1:
                    sz=min(5,rad+1)
                    self.line("CENTER",(x-sz,v),(x+sz,v),g=g)
                    self.line("CENTER",(x,v-sz),(x,v+sz),g=g)
                if h["count"]>1:
                    self.add("circle","CENTER",(x,v,rad),g)
                self.add("hit","DIM",(x,v,rad),g)
            pre=(str(h["count"])+"×" if h["count"]>1 else "")
            jobs.append((pts,rad,pre+"Ø"+fmt(h["dia"]),False))
            labels.append((h,h["dia"],pre))
        fixed=[(a,b) for kind,layer,lines,_ in self.objects if kind=="path" and layer=="DIM"
               for line in lines for a,b in pairwise(line)]
        contour=[(a,b) for kind,layer,lines,_ in self.objects if kind=="path" and layer=="LINE"
                 for line in lines for a,b in pairwise(line) if min(a[0],b[0])<68 or
                 (max(a[0],b[0])>184 and min(a[0],b[0])<222)]
        from .quality import text_box
        occupied=[text_box(v) for k,_,v,_ in self.objects if k=="text"]
        routes=route_leaders(jobs,cut_y,fixed,contour,occupied)
        if routes is None:
            raise LayoutFull
        for route,(_,_,label,pitch),(h,dia,pre) in zip(routes,jobs,labels):
            self.leader(route,dia,label,h["id"],pre,"PITCH" if pitch else "DIM")
            if not pitch:
                self.text(route.end[0]+5,route.end[1]-4.6,h["label"],2.65,"NOTE",g=h["id"],bold=True)

    def table(self):
        self.groupRows={}
        self.box(8.3,208,213.5,7)
        self.line("FRAME",(8,208),(222,208))
        for x,title in zip([12,34,72,101,132,166],["孔号 / 特征","数量 × 直径","轴向跨度","分度圆","角距 / 起角","判定"]):
            self.text(x,211.5,title,2.95,"FRAME",bold=True)
        step=min(7.05,42.3/max(1,len(self.groups)))
        for j,h in enumerate(self.groups):
            y=215+(j+.5)*step
            p=h["pattern"]
            a=fmt(p["pitch"])+"°" if p and p["equal"] else ("不等分" if p else "—")
            status="等分孔组" if p and p["equal"] else "逐孔复核" if p else "内圆柱段"
            self.groupRows[h["id"]]=y
            if p and p["equal"] and "start" in p:
                a+=" / "+fmt(p["start"])+"°"
            linked=[f for f in self.data.get("features",[]) if f.get("group")==h["id"]]
            owner=next((f for f in linked if f["type"]=="孔阵列"),linked[0] if linked else None)
            if any(f.get("splitWall") for f in linked):
                status="分片孔壁 · 核深"
            if owner:
                self.text(20,y,owner["id"],2.85,"NOTE",g=h["id"])
            parts=[h["label"],str(h["count"])+" × Ø"+fmt(h["dia"]),fmt(h["depth"]),
                   "Ø"+fmt(p["diameter"]) if p else "—",a,status]
            g=h["id"]
            self.add("row","WHITE",(9,y-step/2+.12,212,step-.24),g)
            for x,value in zip([11,34,72,101,132,166],parts):
                layer="DIM" if x==11 else "CUT" if p and not p["equal"] and x>=132 else "FRAME"
                self.text(x,y,value,3.15,layer,g=g,bold=x==11)
            self.line("NOTE",(11,y+step/2),(219,y+step/2))
        if not self.groups:
            self.text(14,227,"本页未列出孔段",3.3,"NOTE")

    def finish(self,page,count):
        self.text(406,30,f"{page:02d}  /  {count:02d}",2.8,"NOTE","end")
        self.box(8.3,258.3,56,30.4,"INK")
        self.text(14,270,"AXIS",7.7,"WHITE",bold=True)
        self.text(14,281,"轴 线   /   制 图",3.5,"WHITE")
        for x in (212,295,357):
            self.line("FRAME",(x,258),(x,289))
        self.line("FRAME",(212,273.5),(412,273.5))
        self.text(70,265,"审阅说明   /   REVIEW",3.15,"CUT",bold=True)
        self.text(70,274,"孔径来自内圆柱面，跨度只表示圆柱段的轴向范围。",3.2)
        self.text(70,282,"仅供审图。公差、材料与工艺要求须经工程确认。",3.2)
        for x,y,lab,value in [(217,266,"图号",self.code),(217,281,"版本","A    /    审阅稿"),
                             (300,266,"比例",ratio(self.scale*self.factor)),(300,281,"单位","mm"),
                             (362,266,"幅面",self.paper),(362,281,"页码",f"{page} / {count}")]:
            self.text(x,y,lab,3,"NOTE")
            self.text(x+15,y,value,3.65,"INK",bold=True)

    def svg(self,nested=False):
        unit="" if nested else "mm"
        yield f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 297" width="{420 if nested else self.papersize[0]}{unit}" height="{297 if nested else self.papersize[1]}{unit}" font-family="Arial, Microsoft YaHei, sans-serif" stroke-linejoin="round" stroke-linecap="round">'
        yield '<rect width="420" height="297" fill="white"/>'
        targets={i:d for d in self.dims for i in range(d["start"],d["end"])}
        for index,(kind,layer,v,g) in enumerate(self.objects):
            attr=f' data-id="{g}"' if g else ''
            if index in getattr(self,"register",{}):
                rec,_=self.register[index]
                attr+=f' data-fid="{rec["fid"]}" data-dim="{rec["id"]}"'
                attr+=' data-faces="'+','.join(map(str,rec.get("witness",{}).get("faces",[])))+'"'
            if index in targets:
                dm=targets[index]
                attr+=f' data-fid="{dm["fid"]}" data-dim="{dm["id"]}"'
                attr+=' data-faces="'+','.join(map(str,dm.get("witness",{}).get("faces",[])))+'"'
            color=COLORS[layer]
            style=f'stroke="{color}" stroke-width="{WIDTH[layer]}" fill="none"'
            if layer in DASH:
                style+=' stroke-dasharray="'+' '.join(map(str,DASH[layer]))+'"'
            if kind=="path":
                path="".join("M"+" ".join(f"{x:.3f},{y:.3f}" for x,y in ps) for ps in v if ps)
                if path:
                    yield f'<path d="{path}" {style}{attr}/>'
            if kind=="fill":
                points=" ".join(f"{x:.3f},{y:.3f}" for x,y in v)
                yield f'<polygon points="{points}" fill="{color}"{attr}/>'
            if kind=="text":
                x,y,val,h,align,angle,bold=v
                yield f'<text transform="translate({x} {y}) rotate({angle})" text-anchor="{align}" y="{h*.345}" font-size="{h}" font-weight="{650 if bold else 400}" fill="{color}"{attr}>{escape(val)}</text>'
            if kind in ("hit","circle"):
                x,y,r=v
                if kind=="hit":
                    style='stroke="transparent" fill="none" class="ring" stroke-width="1.4"'
                yield f'<circle cx="{x}" cy="{y}" r="{r}" {style}{attr}/>'
            if kind=="row":
                x,y,w,h=v
                yield f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="transparent" class="tablerow"{attr}/>'
        yield '</svg>'
