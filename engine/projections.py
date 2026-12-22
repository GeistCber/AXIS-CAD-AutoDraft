"""Additional projections and registered OCP sections on the same 1:1 model space."""
from .sheet import hatch,fmt,ratio,fit_scale
import math

NAMES={"iso":"等轴测","left":"左视","side":"右视","rear":"后视","bottom":"仰视","aux":"辅助视图"}


def clip(lines,left,right):
    """Clip polylines to a vertical strip without changing their metric scale."""
    for line in lines:
        for (x,y),(u,v) in zip(line,line[1:]):
            a,b=0.,1.
            if abs(x-u)<1e-8:
                if not left<=x<=right:
                    continue
            else:
                low,high=sorted(((left-x)/(u-x),(right-x)/(u-x)))
                a,b=max(a,low),min(b,high)
            if b>a:
                yield [(x+t*(u-x),y+t*(v-y)) for t in (a,b)]


def compact_slots(book, panels, available):
    """Pair tall and short silhouettes at the same scale, leaving space for section notes."""
    if not book.grouped or len(panels) not in (3,4):
        return None
    heights=[]
    for t in panels:
        if "lines" in t:
            heights.append(book.data["size"][2]*book.scale+64)
        else:
            pts=[p for line in available[t["label"]]["v"] for p in line]
            if not pts:
                return None
            xx,yy=zip(*pts)
            s=min(book.scale,fit_scale(min(166/max(.01,max(xx)-min(xx)),162/max(.01,max(yy)-min(yy)))))
            heights.append((max(yy)-min(yy))*s+32)
    if len(panels)==3:
        heights.append(85)
    for split in ((0,1,2,3),(0,2,1,3),(0,3,1,2)):
        slots={}
        for col,(a,b) in enumerate((split[:2],split[2:])):
            if heights[a]+heights[b]>235:
                break
            h=(235+heights[a]-heights[b])/2
            slots[a]=(109+202*col,23,h)
            slots[b]=(109+202*col,23+h,235-h)
        if len(slots)==4:
            return slots
    return None


def draw_projection(book,opts):
    from .detail import Additional,render_dim
    from .axial import check,windows
    check(book)
    data=book.data
    sheet0=book.pages[0]
    book.views=["top","front","section"]
    extra=data.get("extraViews",{})
    available={**extra,"side":data["side"]}
    requested=opts.get("views")
    auto=["iso"] if len(data["features"])>1 else []
    if any(f.get("hole") and f["axis"]==0 for f in data["features"]) or data["partType"]=="箱体或支架":
        auto.append("side")
    if "aux" in extra:
        auto.append("aux")
    if opts.get("mode")=="detail":
        auto.extend(k for k in ("left","rear","bottom") if k in extra)
    views=[k for k in NAMES if k in (auto if requested is None else requested) and k in available]
    chosen=opts.get("section","auto")
    cuts=[] if chosen=="main" else [t for t in data["cuts"] if t["lines"]]
    if opts.get("mode")!="detail":
        cuts=cuts[:1]
    if opts.get("mode")=="compact":
        cuts=[]
        if requested is None:
            views=[]
    for t in cuts:
        s=book.scale
        w,h,d=[v*s for v in data["size"]]
        if t["axis"]==1:
            y=123-t["offset"]*s
            ends=[(111-w/2-3,y),(111+w/2+3,y)]
            vx,vy=0,1
        else:
            x=111+t["offset"]*s
            ends=[(x,123-h/2-3),(x,123+h/2+3)]
            vx,vy=1,0
        sheet0.line("CUT",*ends)
        for x,y in ends:
            p=(x-vx*4,y-vy*4)
            sheet0.line("CUT",p,(x+vx*4,y+vy*4))
            sheet0.arrow(p,(x,y),2,"CUT")
            # Cut markers are placed after leaders. Keep both endpoints and
            # move only the letter when the default offset hits a label.
            from .quality import text_box,overlap
            occupied=[text_box(val) for k,_,val,_ in sheet0.objects if k=="text"]
            tx,ty=x+vx*6,y+vy*6
            for offset in (6,-7,11,-12):
                u,v=x+vx*offset,y+vy*offset
                rect=text_box((u,v,t["label"][0],3.4,"middle",0,True))
                if 10<rect[0] and rect[2]<218 and 36<rect[1] and rect[3]<207 and not any(overlap(rect,b) for b in occupied):
                    tx,ty=u,v
                    break
            sheet0.text(tx,ty,t["label"][0],3.4,"CUT","middle",bold=True)
    panels=cuts+[dict(label=v) for v in views]
    slots=compact_slots(book,panels,available)
    for n,t in enumerate(panels):
        key=t["label"]
        book.views.append(key)
        if n==0 or (not slots and n%2==0):
            pg=Additional(book,[])
            pg.text(37,16,"/   结构视图     "+data["partType"],3.55)
            pg.line("NOTE",(210,23),(210,258))
            book.pages.append(pg)
        x,top,height=slots[n] if slots else (109+202*(n%2),23,235)
        if top>23:
            pg.line("NOTE",(x-101,top),(x+101,top))
        y=top+height/2+2.5
        if "lines" in t:
            v=t["lines"]
            title="断面 "+key+"    "+t["fid"]+"  "+t["type"]
            pg.text(x-91,top+(16 if slots else 25),"XY"[t["axis"]]+" = "+fmt(t["offset"])+" mm   /   见主视图剖切线",3.1,"NOTE")
            s=book.scale
            dx=dy=0
            if chosen in ("half","local"):
                # A genuine clipped section. Open clipping boundaries must not participate in parity fill.
                half=data["size"][1-t["axis"]]/2
                mid=next(f["position"][1-t["axis"]] for f in data["features"] if f["id"]==t["fid"])
                l,r=(0,half) if chosen=="half" else (mid-half*.35,mid+half*.35)
                def trans(lines):
                    return [[(x+a*s,y-b*s) for a,b in line] for line in lines]
                pg.add("path","HATCH",list(clip(hatch(trans(v)),x+l*s,x+r*s)))
                pg.add("path","LINE",trans(clip(v,l,r)))
                opposite=data["front" if t["axis"]==1 else "side"]["v"]
                for limits in ((-half,l),(r,half)):
                    pg.add("path","LINE",trans(clip(opposite,*limits)))
                for u in (l,r):
                    if abs(u)<half:
                        pg.line("CENTER",(x+u*s,y-d/2-4),(x+u*s,y+d/2+4))
                title+=("   半剖" if chosen=="half" else "   局部剖")
            else:
                contours=[[(x+a*s,y-b*s) for a,b in line] for line in v]
                pg.add("path","HATCH",list(hatch(contours)))
                pg.add("path","LINE",contours)
            pg.text(x-91,top+height-8 if slots else 235,"剖面由实体平面求交生成    /    "+ratio(s),3.3,"NOTE")
            dims=[d for d in book.plan if t["fid"] in d["refs"]]
            for i,dm in enumerate(dims[:5]):
                pg.text(x-91+(i%3)*60,(top+height-23+7*(i//3)) if slots else (208+10*(i//3)),dm["label"]+"  "+fmt(dm["value"])+"   P"+str(dm["page"]),3.25,"DIM")
        else:
            lines=available[key]["v"]
            pts=[p for line in lines for p in line]
            if not pts:
                continue
            xx,yy=zip(*pts)
            dx=(max(xx)+min(xx))/2
            dy=(max(yy)+min(yy))/2
            s=min(book.scale,fit_scale(min(166/max(.01,max(xx)-min(xx)),162/max(.01,max(yy)-min(yy)))))
            title=NAMES[key]+"    "+ratio(s)
            for layer,items in [("HIDDEN",available[key]["h"] if book.hidden else []),("LINE",lines)]:
                pg.add("path",layer,[[(x+(a-dx)*s,y-(b-dy)*s) for a,b in line] for line in items])
            pg.text(x-91,top+height-7 if slots else 242,"辅助表达    /    尺寸请以正投影标注为准",3.1,"NOTE")
        pg.text(x-91,top+(8 if slots else 12),f"{n+1:02}    "+title,4,"INK",bold=True)
        if n==len(panels)-1 and n%2==0:
            if slots:
                x,top,height=slots[3]
                pg.line("NOTE",(x-101,top),(x+101,top))
                if windows(book,pg,cuts,x,top,height):
                    continue
                pg.text(x-91,top+10,"主视方向评估    /    "+data["axis"]+"    ·    "+data["partType"],4,"INK",bold=True)
                for i,c in enumerate(data["choices"]):
                    yy=top+24+i*14
                    pg.text(x-91,yy,c["axis"],4,"DIM",bold=True)
                    pg.text(x-75,yy,f'{c["positions"]} 个孔位    ·    稳定平面占比 {round(c["support"]*100)}%',3.5)
                    pg.box(x+12,yy-1,72,2)
                    pg.box(x+12,yy-1,72*max(0,c["score"])/max(1,max(r["score"] for r in data["choices"])),2,"PITCH")
                pg.text(x-91,top+height-9,"按平面支撑、孔轴、旋转轴与投影范围推荐，请结合加工基准复核。",3.3,"NOTE")
                continue
            pg.text(226,39,"主视方向评估    /    "+data["axis"],4.5,"INK",bold=True)
            for i,c in enumerate(data["choices"]):
                yy=66+i*30
                pg.text(226,yy,c["axis"],4.5,"DIM",bold=True)
                pg.text(247,yy,f'{c["positions"]} 个孔位    ·    稳定平面占比 {round(c["support"]*100)}%',3.5)
                pg.box(247,yy+8,135,1.8)
                pg.box(247,yy+8,135*max(0,c["score"])/max(1,max(r["score"] for r in data["choices"])),1.8,"PITCH")
            pg.text(226,175,"几何候选    /    "+data["partType"],4,"INK",bold=True)
            pg.text(226,190,"综合平面支撑、孔轴、旋转轴与投影范围。",3.5,"NOTE")
            pg.text(226,203,"请按零件实际工作位置确认主视方向。",3.5,"NOTE")
