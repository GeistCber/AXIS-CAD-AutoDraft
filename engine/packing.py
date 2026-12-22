"""Group dimension witnesses into paper-space cells without rescaling the part.

A cell is tried in local paper coordinates. Only a feasible placement is emitted,
using the same primitives for the PDF, SVG and the native DXF dimension block.
"""
from collections import defaultdict
from itertools import pairwise
import math

from .planning import VIEWS
from .quality import bounds, cross, hits, overlap, text_box
from .sheet import Page, fmt

NAMES = {"top": "主视", "front": "正投影", "side": "右视"}
ORIGIN = (110, 145)


def pad(box, delta):
    return box[0]-delta, box[1]-delta, box[2]+delta, box[3]+delta


def length(label, height=3.5):
    box = text_box((0, 0, label, height, "start", 0, True))
    return box[2]-box[0]


class Trial(Page):
    def layout(self):
        pass


def linear(pg, dim, p, q, rect, side, level, outside):
    x, y, w, h = rect
    vert = VIEWS[dim["view"]].index(dim["axis"]) == 1
    center = x+w/2 if vert else y+h/2
    off = center + side*((w if vert else h)/2 + 8 + level*8) + dim.get("offset", 0)
    pg.dimension(p, q, off, vert)
    dm = pg.dims[-1]
    pg.objects.pop()
    prefix = dim.get("prefix", "")
    label = prefix + fmt(dim["value"])
    if dim.get("reference"):
        label = "(" + label + ")"
    gap = length(label, 3.45)
    lo, hi = sorted((p[int(vert)], q[int(vert)]))
    def at(t):
        return (off, t) if vert else (t, off)
    t = (lo+hi)/2
    if hi-lo < gap+6:
        # Outside arrows and text keep even sub-mm spans legible at 1:4.
        pg.objects[-2:] = []
        for pos, direction in ((lo, -1), (hi, 1)):
            pg.arrow(at(pos), at(pos+direction*3))
            pg.line("DIM", at(pos), at(pos+direction*3))
        t = (hi+4+gap/2) if outside > 0 else (lo-4-gap/2)
        pg.line("DIM", at(hi if outside > 0 else lo), at(t+outside*gap/2))
    loc = (off+side*3.1, t) if vert else (t, off+side*3.1)
    pg.text(*loc, label, 3.45, "DIM", "middle", angle=-90 if vert else 0, bold=True)
    dm.update(location=loc, end=len(pg.objects), prefix=prefix, reference=dim.get("reference"))


def leader(pg, dim, p, q, rect, side, lane, tilt):
    x, y, w, h = rect
    dia = dim["kind"] == "diameter"
    label = ("Ø" if dia else "R")+fmt(dim["value"])
    half = length(label)/2
    if dia:
        r = math.dist(p, q)
        if not dim.get("control"):
            q = p[0]+side*r*math.cos(tilt), p[1]+r*math.sin(tilt)
    knee = x+w+3 if side > 0 else x-3
    ty = y+h/2+lane*10+dim.get("offset", 0)
    loc = knee+side*(half+1), ty-3.2
    pg.line("DIM", p, q, (knee, ty), (knee+side*(half*2+2), ty))
    pg.arrow(q, p)
    pg.text(*loc, label, 3.5, "DIM", "middle", bold=True)
    pg.dims.append(dict(kind=dim["kind"], location=loc, center=p, tip=q,
                        prefix=dim.get("prefix", ""), value=dim["value"]))


def shapes(pg):
    dm = pg.dims[-1]
    obj = pg.objects
    labels = [pad(text_box(v), .6) for k, _, v, _ in obj if k == "text"]
    arrows = [pad(bounds(v), .18) for k, _, v, _ in obj if k == "fill"]
    lines = [(a, b, dm["kind"] != "linear" or abs(a[int(not dm["vertical"])]-b[int(not dm["vertical"])]) < 1e-5)
             for k, _, paths, _ in obj if k == "path" for path in paths for a, b in pairwise(path)]
    pts = [pt for a, b, _ in lines for pt in (a, b)]
    return labels[0], arrows, lines, bounds(pts)


def incompatible(a, b):
    text, arrows, lines, _ = a
    other, tips, edges, _ = b
    if overlap(text, other) or any(overlap(text, t) for t in tips) or any(overlap(other, t) for t in arrows):
        return True
    if any(overlap(s, t) for s in arrows for t in tips):
        return True
    for a, b, m in lines:
        if hits(a, b, other) or any(hits(a, b, t) for t in tips):
            return True
        if not m:
            continue
        for c, d, n in edges:
            if n and cross(a, b, c, d):
                return True
            # Do not let nearly collinear neighbouring dimension lines coincide.
            if n and math.dist(a, b) > .01 and math.dist(c, d) > .01:
                u, v = b[0]-a[0], b[1]-a[1]
                if abs(u*(d[1]-c[1])-v*(d[0]-c[0])) < .0001:
                    if abs(u*(c[1]-a[1])-v*(c[0]-a[0])) < .3*math.hypot(u,v) and overlap(pad(bounds((a,b)),.2),pad(bounds((c,d)),.2)):
                        return True
    return any(hits(c, d, text) or any(hits(c, d, t) for t in arrows) for c, d, _ in edges)


class Projection:
    def __init__(self, book, view, width):
        self.book, self.view = book, view
        i, j = VIEWS[view]
        s = book.scale
        w, h = book.data["size"][i]*s, book.data["size"][j]*s
        x, y = ORIGIN
        self.rect = (x-w/2, y-h/2, w, h)
        self.units = 2 if h > 62 else 1
        height = self.units*117.5
        self.limit = (x-width/2+3, y-height/2+14, x+width/2-3, y+height/2-6)
        self.project = lambda p: (x+p[i]*s, y-p[j]*s)
        self.lines = defaultdict(list)
        for path in book.data[view]["v"]:
            for a, b in pairwise([(x+u*s,y-v*s) for u,v in path]):
                for row in range(int(min(a[1],b[1])//8),int(max(a[1],b[1])//8)+1):
                    self.lines[row].append((a,b))

    def clear(self, shape):
        text, arrows, _, stroke = shape
        l,t,r,b = self.limit
        if any(a < l or c > r or y < t or z > b for a,y,c,z in [text, stroke, *arrows]):
            return False
        if any(hits(a,b,text) for a,b,_ in shape[2]):
            return False
        for row in range(int(text[1]//8),int(text[3]//8)+1):
            if any(hits(a,b,text) for a,b in self.lines[row]):
                return False
        return True

    def trials(self, d):
        from .detail import render_dim
        p,q = self.project(d["a"]),self.project(d["b"])
        manual = bool(d.get("offset"))
        if d["kind"] == "linear":
            vert = VIEWS[self.view].index(d["axis"]) == 1
            near = 1 if (p[int(not vert)]+q[int(not vert)])/2 >= ORIGIN[int(not vert)] else -1
            for layer in range(1 if manual else 3):
                for sign in ((-1 if vert else 1,) if manual else (near,-near)):
                    for outside in (1,-1):
                        pg=Trial(self.book,[])
                        linear(pg,d,p,q,self.rect,sign,layer,outside)
                        yield pg
                        if len(pg.objects) <= 6:
                            break
        elif d["kind"] in ("diameter","radius"):
            side = 1 if q[0]>=ORIGIN[0] else -1
            lane0 = round((q[1]-ORIGIN[1])/10)
            lanes=sorted(range(-4*self.units+1,4*self.units),key=lambda v:abs(v-lane0))
            for lane in ([-1] if manual else lanes):
                for sign in ([1] if manual else [side,-side]):
                    for tilt in ([-.524] if d["kind"]=="radius" else [-.524,.524,0]):
                        pg=Trial(self.book,[])
                        leader(pg,d,p,q,self.rect,sign,lane,tilt)
                        yield pg
        else:
            deltas=[0,5,-5,10,16,22,28] if d["kind"]=="angle" else [0,-16,6,-22,16,-32,27,-43,38,-54,51,-67,66,-82]
            for delta in ([0] if manual else deltas):
                pg=Trial(self.book,[])
                render_dim(pg,dict(d,offset=d["offset"]+delta),p,q,self.project,0,self.rect)
                yield pg
            if d["kind"]=="angle" and not manual:
                # If the arc is surrounded by contours, use a separate label
                # beyond the projected envelope, preserving the defining rays.
                x,y,w,h=self.rect
                for sign in (1,-1):
                    for shift in (0,15,-15,30,-30):
                        pg=Trial(self.book,[])
                        dm=render_dim(pg,d,p,q,self.project,0,self.rect)
                        pg.objects.pop()
                        tx,ty=x+w/2+shift, y+h+10 if sign==1 else y-10
                        pg.line("DIM",dm["base"],(tx,ty-3*sign))
                        angle=fmt(d["value"])
                        pg.text(tx,ty,("("+angle+"°)" if d.get("reference") else angle+"°"),3.5,"DIM","middle",bold=True)
                        dm["location"]=(tx,ty)
                        yield pg


class Cell:
    def __init__(self, projection):
        self.projection=projection
        self.items=[]

    def score(self, d):
        return (not any(set(d["refs"]).intersection(other["refs"]) for other,_,_ in self.items),
                not any(other["category"]==d["category"] for other,_,_ in self.items),
                len(self.items))

    def accepts(self, shape):
        return all(not incompatible(shape, old) for _,_,old in self.items)

    def native_space(self, d):
        # AutoCAD regenerates a diametric elbow on the chord rather than at
        # the preview knee. Adjacent concentric elbows can intersect even
        # when the preview leaders clear each other.
        if d["kind"]!="diameter":
            return True
        center=self.projection.project(d["a"])
        for other,_,_ in self.items:
            if other["kind"]!="diameter":
                continue
            origin=self.projection.project(other["a"])
            if abs(origin[1]-center[1])<8:
                return False
        return True

    def draw(self, page, number, x, y, width, page_no):
        proj = self.projection
        view = proj.view
        h = 117.5*proj.units
        cx, cy = x+width/2, y+h/2+4
        dx, dy = cx-ORIGIN[0], cy-ORIGIN[1]
        def move(p):
            return (p[0]+dx,p[1]+dy)
        page.text(x+4,y+6.2,f"{number:02}   {NAMES[view]}",3.3,"CUT",bold=True)
        tags = [tag(d) for d,_,_ in self.items]
        # Maintain a readable font. Break the feature legend rather than squeezing type.
        for j,line in enumerate(wrap(tags,width)):
            page.text(x+25 if j==0 else x+4,y+6.2+j*5.2,line,3.1,"INK",bold=True)
        for key,layer in (("h","HIDDEN"),("v","LINE")):
            paths=page.data[view][key]
            if paths:
                page.add("path",layer,[[(cx+a*page.scale,cy-b*page.scale) for a,b in line] for line in paths])
        for d,src,_ in self.items:
            begin=len(page.objects)
            for kind,layer,value,g in src.objects:
                if kind=="text":
                    value=(*move(value),*value[2:])
                elif kind=="fill":
                    value=list(map(move,value))
                elif kind=="path":
                    value=[list(map(move,line)) for line in value]
                page.add(kind,layer,value,g)
            dm=src.dims[-1].copy()
            for field in ("location","a","b","center","tip","base"):
                if field in dm:
                    dm[field]=move(dm[field])
            dm.update(start=begin,end=len(page.objects),id=d["id"],fid=d["fid"],refs=d["refs"],fixed_label=True)
            page.dims.append(dm)
            d.update(location=dm["location"],page=page_no,cell=number)


def wrap(tags, width):
    lines=[""]
    for tag in tags:
        text=(lines[-1]+"   "+tag).strip()
        if length(text,3.1)>width-(47 if len(lines)==1 else 10):
            lines.append(tag)
        else:
            lines[-1]=text
    return lines


def tag(d):
    return d["fid"]+" "+("典型 " if d.get("typicalOf") else "")+d["label"]+(" 贯通" if d.get("through") else "")+(" ×"+str(len(d["refs"])) if len(d["refs"])>1 else "")


def compose(book, batches):
    """The prior selection is a hard floor, never an interchangeable quota."""
    from .detail import Additional
    if (len(batches)<3 and not any(d.get("control") for d in book.plan)) or book.options.get("method")=="ordinate":
        return False
    required={d["id"] for _,group in batches for d in group}
    required.update(d["id"] for d in book.plan if d["manual"])
    initial=[d for d in book.plan if d["id"] in required]
    cols=3 if max(book.data["size"])*book.scale<=72 else 2
    width=404/cols
    projections={}
    cells=[]
    def place(d,limit=None):
        v=d["view"]
        if v not in projections:
            projections[v]=Projection(book,v,width)
        proj=projections[v]
        options=[cell for cell in cells if cell.projection is proj and len(cell.items)<(5 if cols==3 else 6) and
                 cell.native_space(d) and
                 not any(e["label"]==d["label"] and fmt(e["value"])==fmt(d["value"]) for e,_,_ in cell.items) and
                 len(wrap([tag(e) for e,_,_ in cell.items]+[tag(d)],width))<=2]
        options.sort(key=lambda c:c.score(d))
        new=limit is None or sum(c.projection.units for c in cells)+proj.units<=limit
        if not options and not new:
            return False
        first=None
        for pg in proj.trials(d):
            geometry=shapes(pg)
            if not proj.clear(geometry):
                continue
            if first is None:
                first=(d,pg,geometry)
            for cell in options:
                if cell.accepts(geometry):
                    cell.items.append((d,pg,geometry))
                    return True
            if not options:
                break
        if first and new:
            cell=Cell(proj)
            cell.items.append(first)
            cells.append(cell)
            return True
        return False

    # Keep references belonging to the same feature contiguous within the view.
    def order(d):
        return (not d["manual"], d["category"]!="定位", d["priority"], d["fid"],d["sequence"])
    if not all(place(d) for d in sorted(initial,key=order)):
        return False
    units=sum(cell.projection.units for cell in cells)
    per_page=cols*2
    pages=math.ceil(units/per_page)
    legacy=math.ceil(len(batches)/(2 if any(p.rect[3]>70 for p in projections.values()) else 4))
    if pages>legacy and not any(d.get("reserve") for d in initial):
        return False
    # Fill gaps with reliable, functionally distinct witnesses first. Keep
    # uncertain cone ends and sub-resolution details in the review register.
    byid={f["id"]:f for f in book.data["features"]}
    remaining=[d for d in book.plan if d["id"] not in required and not d.get("reference")
               and not byid[d["fid"]]["review"] and not d["checkGeometry"] and d["value"]>=.05]
    def priority(d):
        related=any(d["fid"] in e["refs"] for e in initial)
        return (d.get("repeatProposal",False),d["label"].startswith("斜面"),d["label"].startswith("锥"),
                d["label"] not in ("壁厚","轴肩","盲孔深","沉孔深","倒角","倒角角","倒角投影"),
                not related,d["priority"],d["fid"],-d["value"])
    def slope_span(d):
        # Opposite inclines may have the same projected base interval, yet
        # distinct faces and angles. Offer both angles without merging them.
        f=byid[d["fid"]]
        if f["type"]!="斜面":
            return None
        face=book.data["topology"]["faces"][f["faces"][0]]
        k=VIEWS[f["view"]][0]
        return d["view"],face["lo"][k],face["hi"][k]
    spans={slope_span(e) for e in initial if e["label"]=="斜面投影"}
    remaining=[d for d in remaining if not d.get("control") and not d.get("series")]
    for d in sorted(remaining,key=priority):
        # Slopes on complex castings can be present by the hundred. Keep
        # related slope pairs together or use the keyed face schedule.
        if (d["label"].startswith("斜面") and not any(d["fid"] in e["refs"] for e in initial)
                and not (d["label"]=="斜面角" and slope_span(d) in spans)):
            continue
        place(d,pages*per_page)
    # Keep the baseline placements intact. Try another valid orthographic
    # projection for an independent linear dimension before requesting review.
    occupied={d["id"] for cell in cells for d,_,_ in cell.items}
    for d in sorted(remaining,key=lambda x:(x["need"]!="key",x["priority"],x["id"])):
        if d["id"] in occupied or d["need"] not in ("key","form") or d["kind"]!="linear":
            continue
        if d["category"]=="定位" or d["label"].startswith("斜面"):
            continue
        old=d["view"]
        for view in d["views"]:
            if view!=old:
                d["view"]=view
                if place(d,pages*per_page):
                    d["alternateFrom"]=old
                    break
        else:
            d["view"]=old
    from .controls import reserve
    controls=[(None,[d for cell in cells for d,_,_ in cell.items])]
    reserve(book,controls)
    for _,batch in controls[1:]:
        for control in batch:
            if not place(control):
                # The full-width legacy grid supplies an independent viewport.
                return False
    plan=[d for cell in cells for d,_,_ in cell.items]
    # Filling unused slots can close a dimensional chain. Refit any newly
    # parenthesized reference using the same clearance tests as initial layout.
    from .schedule import mark_dependencies
    prior=set(book.chain)
    mark_dependencies(book,[(None,plan)])
    for cell in cells:
        proj=cell.projection
        for i,(d,src,old_shape) in enumerate(cell.items):
            if not d.get("reference") or d["id"] in prior:
                continue
            for attempt in proj.trials(d):
                shape=shapes(attempt)
                if proj.clear(shape) and all(j==i or not incompatible(shape,v) for j,(_,_,v) in enumerate(cell.items)):
                    cell.items[i]=(d,attempt,shape)
                    break
            else:
                # Do not silently claim reference formatting if it did not fit.
                d.update(reference=False,need="verify",reason="尺寸链可能闭合，参考括号空间不足，需手工调整")
                book.chain.remove(d["id"])
    placed={d["id"] for d in plan}
    assert len(placed)==len(plan) and required<=placed
    book.deferred=[d for d in book.plan if d["id"] not in placed]
    book.plan=plan
    tall=[c for c in cells if c.projection.units==2]
    short=[c for c in cells if c.projection.units==1]
    columns=[[c] for c in tall]+[short[i:i+2] for i in range(0,len(short),2)]
    serial=0
    for start in range(0,len(columns),cols):
        page=Additional(book,[])
        book.pages.append(page)
        page.text(37,16,"/   特征尺寸    "+book.datum["name"],3.5)
        for j,column in enumerate(columns[start:start+cols]):
            x=8+width*j
            if j:
                page.line("NOTE",(x,23),(x,258))
            for row,cell in enumerate(column):
                serial+=1
                if row:
                    page.line("NOTE",(x,140.5),(x+width,140.5))
                cell.draw(page,serial,x,23+row*117.5,width,len(book.pages))
    return True
