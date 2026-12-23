"""Edit a local screencast from real UI samples, CAD viewport captures and property recording."""
from pathlib import Path
import json,hashlib,sys,math
from fractions import Fraction
import av
from PIL import Image,ImageDraw,ImageFont

def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def edit(take,desktop,output):
    src=Path("out")/take
    cad=Path("out")/desktop
    part=cad/"out/REF-counter"
    out=Path("out")/output
    out.mkdir(exist_ok=False,parents=True)
    receipt=read(src/"export.json")
    assert sha(part/"sheet.dxf")==receipt["decision"]["sha256"]==sha(src/"sheet.dxf")
    lines=(cad/"live.tsv").read_text("utf-8-sig").splitlines()
    rows=[v.split("\t") for v in lines if v.startswith("REF-counter\t")]
    assert len(rows)==2 and lines[-1]=="DONE"
    assert all(r[3].split("/")[0]==receipt["target"] and r[4]=="RotatedDimension" and r[6]=="6" and r[8]=="True" for r in rows)
    clips=read(src/"trace.json")
    # Give viewers time to read the selection before the detail moves in.
    presentation={"03":"六个安装孔，同组高亮","06":"选择 60° 等分角，核对相邻孔轴",
                  "09":"沿孔轴查看 B-B 剖面，区分台肩与下段","10":"沉孔深 6 mm，从入口量到台肩",
                  "11":"隐藏沉孔深度，测试导出保护","13":"点「定位」，查看缺少尺寸的孔壁",
                  "14":"恢复后，阻断清零，仍有两项待核","15":"导出审阅稿，保留尺寸来源"}
    for c in clips:
        c["caption"]=presentation.get(c["file"],c["caption"])
        if c["file"] in ("06","10","12","02","08","14"):c["duration"]+=.65
    clips.insert(2,dict(file="orbit",duration=2.5,caption="拖动模型，观察孔壁与板厚"))
    clips.extend([dict(file="immediate",duration=3.5,caption="导入即显示，三张图共 9 个原生尺寸"),
                  dict(file="import-detail",duration=3.1,caption="放大沉孔尺寸，核对 6 mm"),
                  dict(file="native",duration=4.8,caption="重开 DWG，检查 AX_DIM 层的原生标注"),
                  dict(file="finish",duration=4.8,caption="轮廓改动后，请重新出图复核")])
    fps=24
    w,h=1920,1080
    palette=("#0a1725","#fbaf52","#79e3d3","#e6f0f7","#86a8bf")
    navy,gold,jade,white,muted=palette
    def font(px,bold=False):
        return ImageFont.truetype("C:/Windows/Fonts/"+("msyhbd" if bold else "msyh")+".ttc",px)
    cap,sub,stage,display=font(34,True),font(22),font(25,True),font(38,True)
    conversion=av.open(str(out/"作品演示.mp4"),mode="w",options={"movflags":"+faststart"})
    track=conversion.add_stream("libx264",rate=fps)
    track.width=w;track.height=h;track.pix_fmt="yuv420p";track.thread_count=1
    track.options={"crf":"15","preset":"veryfast","tune":"stillimage","g":"48"}
    timeline=[]
    total=sum(round(c['duration']*fps) for c in clips)
    frames=0
    def fit(im,size):return im.resize(size,Image.Resampling.LANCZOS)
    def bitmap(p):
        with Image.open(p) as im:return im.convert('RGB')
    def ease(t):return t*t*(3-2*t)
    def frame(image,rect):
        full=Image.new("RGB",(w,h),navy)
        left,top,bw,bh=rect
        full.paste(fit(image,(bw,bh)),(left,top))
        return full
    def zoom(im,t,info):
        strength,fx,fy=info
        z=1+(strength-1)*ease(min(1,max(0,(t-.08)/.57)))
        x,y=im.size
        l,r=x-x/z,y-y/z
        return im.crop((fx*l,fy*r,x-(1-fx)*l,y-(1-fy)*r))
    # Move the camera only within the exact captured viewport.
    camera={"06":(2.26,1,.505),"08":(1.58,0,.25),"09":(2.15,.55,.46),"10":(2.43,.992,.47),
            "11":(1.70,0,.95),"12":(2.05,0,.90),"14":(1.85,0,.92),"15":(1.48,.5,.5)}
    motion=sorted(src.glob("orbit-*.png"))
    assert len(motion)==36
    video=av.open(str(src/"cad-native.mp4"))
    video.streams.video[0].thread_count=1
    native=[f.to_image().convert('RGB') for f in video.decode(video=0)]
    video.close()
    assert len(native)>=15
    for c in clips:
        key=c["file"]
        number=int(key) if key.isdigit() else (3 if key=="orbit" else 17)
        stage_name=("01    导入实体" if number<4 else "02    核对孔系" if number<=6 else "03    检查剖面" if number<=10
                    else "04    处理问题" if number<=14 else "05    导出图纸" if number<=16 else "06    CAD 复核")
        n=round(c["duration"]*fps)
        timeline.append(dict(source=key,start=round(frames/fps,3),frames=n,caption=c['caption']))
        print(frames,key,flush=True)
        image=bitmap(src/(key+".png")) if key.isdigit() else None
        if key in ("immediate","import-detail"):image=bitmap(part/(key+".png"))
        cache=None;last=-1
        for i in range(n):
            t=i/(n-1)
            step=(int(t*(len(motion)-1)) if key=="orbit" else int(t*(len(native)-1)) if key=="native"
                  else min(i,math.ceil(.65*(n-1))) if key in camera else 0)
            if last!=step:
                last=step
                if key in ("native","finish"):
                    capture=native[step if key=="native" else -1]
                    cache=Image.new("RGB",(w,h),navy)
                    d=ImageDraw.Draw(cache)
                    d.text((90,123),"AutoCAD 2023   /   DWG 重开复核",font=display,fill=white,anchor="lm")
                    d.text((1830,123),"沉孔板     ·     02 / 03",font=stage,fill=jade,anchor="rm")
                    if key=="native":
                        cache.paste(capture,((w-capture.width)//2,220))
                    else:
                        # Both enlargements are crops of the same final desktop frame.
                        assert capture.size==(1740,548)
                        cache.paste(fit(capture.crop((0,0,343,280)),(686,560)),(90,208))
                        cache.paste(fit(capture.crop((445,174,1455,526)),(1010,352)),(820,208))
                        d.text((835,644),"可编辑尺寸   /   几何关联关闭",font=display,fill=white,anchor="lm")
                        d.text((835,712),"尺寸 ID 可追溯到模型面",font=stage,fill=muted,anchor="lm")
                    d.text((90,857),"沉孔深    6 mm",font=display,fill=gold,anchor="lm")
                    d.text((1830,857),"原生线性尺寸     /     "+receipt["target"]+"     /     "+rows[1][3].split("/")[1],font=stage,fill=muted,anchor="rm")
                elif key in ("immediate","import-detail"):
                    if key=="import-detail":
                        x,y=image.size
                        stamp=image.crop((int(.12*x),int(.10*y),int(.79*x),int(.99*y)))
                    else:stamp=image
                    ratio=min(1850/stamp.width,960/stamp.height)
                    sw,sh=round(stamp.width*ratio),round(stamp.height*ratio)
                    cache=frame(stamp,((w-sw)//2,(994-sh)//2,sw,sh))
                else:
                    viewport=bitmap(motion[step]) if key=="orbit" else image
                    if key in camera:viewport=zoom(viewport,t,camera[key])
                    cache=frame(viewport,(80,6,1760,990))
                d=ImageDraw.Draw(cache)
                d.rectangle((80,1015,85,1056),fill=gold)
                d.text((110,1036),stage_name,font=stage,fill=gold,anchor="lm")
                d.text((960,1035),c["caption"],font=cap,fill=white,anchor="mm")
                d.text((1838,1036),"AXIS   /   轴线",font=sub,fill=muted,anchor="rm")
            made=cache.copy()
            # Editorial outline on the actual input and restore buttons. No synthetic clicks.
            hint={"01":(1573,11,1738,69),"13":(75,815,167,859)}.get(key)
            if hint and .42<t<.98:
                u=min(1,(t-.42)*8,(.98-t)*8)
                rect=tuple(round(v*11/12+(6 if j%2 else 80)) for j,v in enumerate(hint))
                ImageDraw.Draw(made).rounded_rectangle(rect,radius=9,outline=gold,width=round(3*u))
            if frames:ImageDraw.Draw(made).rectangle((0,1076,int(w*frames/total),1079),fill=jade)
            f=av.VideoFrame.from_image(made)
            f.pts=frames;f.time_base=Fraction(1,fps)
            for packet in track.encode(f):conversion.mux(packet)
            frames+=1
        image=cache=None
    for packet in track.encode():conversion.mux(packet)
    conversion.close()
    (out/"edit.json").write_text(json.dumps(dict(frames=frames,seconds=frames/fps,dxf=sha(src/"sheet.dxf"),clips=timeline),ensure_ascii=False,indent=2),encoding="utf8")
    print(frames,frames/fps)
if __name__=="__main__":edit(*sys.argv[1:])
