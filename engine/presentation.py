"""Release-sheet options. Model coordinates are millimetres, layout uses an A3 reference frame."""
from .sheet import ratio,fmt,fit_scale
import math

PAPERS={"A4":(297,210),"A3":(420,297),"A2":(594,420),"A1":(841,594)}
FIELDS={"material":"材料","tolerance":"尺寸公差","form":"形位公差","roughness":"表面粗糙度","heat":"热处理",
        "thread":"螺纹及配合","other":"技术要求"}


def supplement(book,opts):
    from .detail import Additional
    projection=opts.get("projection","third")
    first=projection=="first"
    book.projection="第一角法" if first else "第三角法"
    book.notes={k:" ".join(str(opts.get("notes",{}).get(k,"")).split()) for k in FIELDS}
    if any(len(v)>96 for v in book.notes.values()):
        raise ValueError("每项技术要求最多 96 个字符")
    # The legacy overview is arranged as independently titled panels. This sheet is the
    # aligned orthographic set. For the right-side view its native YZ coordinates become -Z,Y.
    if opts.get("aligned",False) or "projection" in opts or opts.get("mode")=="detail" or any(book.notes.values()):
        page=Additional(book,[])
        book.pages.append(page)
        book.views.append("aligned")
        page.text(37,16,"/    对齐投影    "+book.projection,3.6)
        page.line("FRAME",(241,23),(241,258))
        w,h,d=book.data["size"]
        s=fit_scale(min(177/(w+d),169/(h+d))*book.factor)/book.factor
        sign=-1 if first else 1
        x=124-sign*(d*s+19)/2
        y=140-sign*(d*s+19)/2
        centers={"top":(x,y),"front":(x,y+sign*((h+d)*s/2+19)),"side":(x+sign*((w+d)*s/2+19),y)}
        for v,(u,t) in centers.items():
            def place(a,b):
                if v=="side":
                    a,b=-b,a
                return u+a*s,t-b*s
            for key,layer in (("h","HIDDEN"),("v","LINE")):
                if key=="h" and not book.hidden:
                    continue
                page.add("path",layer,[[place(a,b) for a,b in line] for line in book.data[v][key]])
        page.text(18,33,book.projection+"      "+ratio(s*book.factor),3.4,"NOTE")
        page.text(18,247,"主视 · 由下向上观察的正投影 · 右视   /   对齐视图",3.2,"NOTE")
        page.text(251,36,"工程要求    /    人工输入",4.1,"INK",bold=True)
        page.text(251,47,"来源为用户输入，空项均待确认。未自动读取 PMI。",3.1,"CUT")
        for index,(key,label) in enumerate(FIELDS.items()):
            yy=60+index*27
            page.line("NOTE",(251,yy-6),(399,yy-6))
            page.text(251,yy,label,3.3,"NOTE")
            txt=book.notes[key] or "待填写"
            for j in range(0,len(txt),40):
                page.text(251,yy+6+j/40*5,txt[j:j+40],3.35,"INK" if book.notes[key] else "NOTE")
        # Truncated cone and its end view. Positions swap between the projection conventions.
        cx,cy=205,34
        page.line("FRAME",(cx-7,cy-4),(cx+6,cy-6),(cx+6,cy+6),(cx-7,cy+4),(cx-7,cy-4))
        center=cx+(-17 if first else 17)
        for rad in (4,6):
            page.add("circle","FRAME",(center,cy,rad))
        page.line("CENTER",(min(center,cx)-9,cy),(max(center,cx)+9,cy))
    if opts.get("mode")=="detail" and book.plan:
        magnify(book)


def magnify(book):
    from .detail import Additional
    from .projections import clip
    target=min((d for d in book.plan if d["kind"] in ("radius","diameter","linear")),key=lambda d:d["value"],default=None)
    if not target:
        return
    from .planning import VIEWS
    v=target["view"]
    i,j=VIEWS[v]
    a,b=target["a"],target["b"]
    u,t=(a[i]+b[i])/2,(a[j]+b[j])/2
    s=max(book.scale*2,fit_scale(140/max(target["value"]*4,.1)))
    w,h=140/s,89/s
    page=Additional(book,[])
    page.text(37,16,"/    局部放大     "+target["fid"],3.6)
    page.text(25,36,target["label"]+"    "+fmt(target["value"])+" mm   /   见第 "+str(target["page"])+" 页",4,"INK")
    page.text(390,36,ratio(s*book.factor),3.6,"NOTE","end")
    for key,layer in (("h","HIDDEN"),("v","LINE")):
        seg=clip(book.data[v][key],u-w,u+w)
        swapped=[[(y,x) for x,y in line] for line in seg]
        page.add("path",layer,[[(210+(x-u)*s,145-(y-t)*s) for y,x in line] for line in clip(swapped,t-h,t+h)])
    page.line("CENTER",(202,145),(218,145))
    page.line("CENTER",(210,137),(210,153))
    page.text(25,247,"放大视图仅用于局部校阅，请勿从辅助图直接量取名义尺寸。",3.3,"CUT")
    book.pages.append(page)
    book.views.append("detail")
