"""Compose the captured UI, CAD evidence, engineering exports and local soundtrack."""
from pathlib import Path
import bisect, csv, functools, json, math, subprocess, sys
from PIL import Image,ImageFont,ImageDraw,ImageFilter
import fitz
import numpy as np
from demo_story import ROOT,CACHE,SHOTS,TARGET,FPS,LENGTH,LINES

S=(1920,1080)
WHITE='#f4f8fb'
INK='#0b1927'
GOLD='#ffb25d'
PALE='#acc3d5'
TEAL='#6ddacc'
EVIDENCE=ROOT/"docs/prompt-journal/assets"
BATCH=ROOT/"out/public-step-r3/cases"
TARGET.mkdir(exist_ok=True,parents=True)
FRAMES=sorted(int(p.stem[4:]) for p in SHOTS.glob('desk*.png'))
EVENTS=np.load(SHOTS/'events.npy').tolist()
KEYS=[r[0] for r in EVENTS]
clamp=lambda t: max(0.,min(1.,t))
def ease(t):
    t=clamp(t)
    return t*t*(3.-2.*t)
def window(t,t0,t1,d=.56):
    return ease((t-t0)/d)*ease((t1-t)/d)

@functools.lru_cache(None)
def font(s,face='reg'):
    file={'reg':'HarmonyOS_Sans_SC_Regular.ttf','bold':'HarmonyOS_Sans_SC_Bold.ttf',
          'code':'consola.ttf','codeb':'consolab.ttf','title':'bahnschrift.ttf'}[face]
    return ImageFont.truetype(str(Path(__import__('os').environ['WINDIR'])/'Fonts'/file),s)

def txt(d,x,y,val,size=32,c=WHITE,face='reg',a='lm'):
    d.text((int(x),int(y)),str(val),font=font(size,face),fill=c,anchor=a)

def brand(d,x,y,k=1):
    def path(points,col):
        d.polygon([(x+u*k,y+v*k) for u,v in points],fill=col)
    path([(20,1),(38,11),(20,21),(2,11)],GOLD)
    path([(20,7),(13,11),(20,15),(27,11)],INK)
    path([(2,15),(18,24),(18,39),(2,30),(2,24),(12,30),(12,27),(2,21)],'#ed8336')
    path([(22,24),(38,15),(38,21),(28,27),(28,30),(38,24),(38,30),(22,39)],'#ffc07c')
    txt(d,x+53*k,y+21*k,'AXIS',round(39*k),WHITE,'bold')
    txt(d,x+163*k,y+20*k,'轴线',round(26*k),PALE,'bold')

@functools.lru_cache(None)
def board():
    y,x=np.ogrid[0:1080,0:1920]
    q=np.exp(-((x-1400)/780)**2-((y-400)/710)**2)
    arr=np.stack([9+17*q,22+29*q,35+36*q],axis=2)
    arr[::48,::48,:]+=21
    return Image.fromarray(arr.astype('uint8'))

@functools.lru_cache(None)
def mask():
    y,x=np.ogrid[-1:1:1080j,-1:1:1080j]
    a=np.clip((1-np.maximum(abs(x),abs(y)))/.12,0.,1.)
    return Image.fromarray((255*a*a*(3-2*a)).astype('uint8'))

def intro(n):
    out=board().copy()
    with Image.open(SHOTS/f'hero{n:03d}.jpg') as src:
        w,h=src.size
        hero=src.resize((1080,1080),Image.Resampling.LANCZOS,box=(0,(h-w)*.5,w,(h+w)*.5))
    out.paste(hero,(832,0),mask())
    d=ImageDraw.Draw(out)
    brand(d,105,100,1.13)
    txt(d,110,282,'机械单零件    /    自动出图',29,TEAL,'bold')
    d.rectangle((110,330,110+int(530*ease((n+7)/26)),333),GOLD)
    dx=round(34*(1-ease(n/22)))
    txt(d,103,440+dx,'从 STEP 到',93,WHITE,'bold')
    txt(d,101,582+dx,'可编辑工程图',109,GOLD,'bold')
    txt(d,111,730,'自动标注    ·    逐孔复核    ·    原生尺寸',34,WHITE)
    txt(d,112,968,'GT-901',26,PALE,'codeb')
    txt(d,247,968,'九向径向壳体',23,PALE)
    return out

@functools.lru_cache(maxsize=5)
def read(path):
    with Image.open(path) as im:return im.convert("RGB")

def pointer(n):
    t=n/FPS
    i=bisect.bisect_right(KEYS,t)
    last,x,y,_=EVENTS[i-1] if i else (5.,1148,121,0)
    if i<len(KEYS):
        seq,u,v,_=EVENTS[i]
        blend=min(seq-last,.36+.00027*math.hypot(u-x,v-y))
        k=ease((t-seq+blend)/max(.0001,blend))
        x+=k*(u-x)
        y+=k*(v-y)
    click=next((t-t0 for t0,_,_,c in reversed(EVENTS) if c and 0<=t-t0<.46),None)
    return x,y,click

def cursor(im,x,y,click):
    x,y=round(x),round(y)
    if x<0 or y<0 or x>=1920 or y>=960:return
    d=ImageDraw.Draw(im,'RGBA')
    if click is not None:
        k=click/.46
        r=11+30*ease(k)
        d.ellipse((x-r,y-r,x+r,y+r),fill=(255,169,60,int(75*(1-k))),outline=(255,151,49,int(250*(1-k))),width=4)
    pts=[(x+i,y+j) for i,j in [(0,0),(0,27),(7,20),(13,32),(18,29),(12,18),(23,18)]]
    d.line(pts+[pts[0]],fill=(3,13,27,95),width=8,joint="curve")
    d.polygon(pts,fill=INK)
    d.line(pts+[pts[0]],fill=WHITE,width=3,joint="curve")

@functools.lru_cache(maxsize=4)
def crop_desk(frame,bbox):
    src=read(SHOTS/f'desk{frame:04d}.png')
    return src.resize((1920,960),Image.Resampling.BICUBIC,box=bbox)

def desk(n):
    t=n/FPS
    frame=FRAMES[bisect.bisect_right(FRAMES,n)-1]
    z=1.
    cx=768
    cy=384
    for a,b,mag,kx,ky in [
        (10.85,15.08,1.37,525,314),
        (18.5,25.3,1.47,514,459),
        (30.33,34.98,1.53,768,384),
        (36.28,41.08,1.31,577,452),
        (48.72,53.0,1.4,768,384)]:
        if a<t<b:
            k=window(t,a,b,.60)
            z=1+(mag-1)*k
            cx=768+(kx-768)*k
            cy=384+(ky-384)*k
    w,h=1536/z,768/z
    left=max(0,min(1536-w,cx-w/2))
    top=max(0,min(768-h,cy-h/2))
    rect=(left*1.5,top*1.5,min(2304,(left+w)*1.5),min(1152,(top+h)*1.5))
    out=crop_desk(frame,rect).copy()
    x,y,c=pointer(n)
    if t<48.96:cursor(out,(x-left)*z*1.25,(y-top)*z*1.25,c)
    return out

@functools.lru_cache(maxsize=24)
def rail(index):
    start,step,title,text,_=LINES[index]
    im=Image.new('RGB',(1920,120),'#0a1724')
    d=ImageDraw.Draw(im)
    d.rectangle((0,0,1919,2),'#2e4256')
    txt(d,49,58,f'{step:02}',36,GOLD,'codeb')
    txt(d,114,56,title,29,WHITE,'bold')
    d.line((304,32,304,85),'#435c6e',2)
    txt(d,352,56,text,37,WHITE,'bold')
    txt(d,1870,60,'AXIS',31,'#93aaba','bold','rm')
    return im

@functools.lru_cache(None)
def pdf(path,width):
    with fitz.open(path) as doc:
        s=width/doc[0].rect.width
        pix=doc[0].get_pixmap(matrix=fitz.Matrix(s,s),alpha=False)
        return Image.frombytes("RGB",(pix.width,pix.height),pix.samples)

@functools.lru_cache(None)
def paper_scene():
    im=board().crop((0,0,1920,960))
    d=ImageDraw.Draw(im)
    txt(d,60,81,'FTC09-B    /    A3',29,PALE,'codeb')
    txt(d,1179,81,'sheet.pdf',25,TEAL,'code','rm')
    page=pdf(CACHE/'bundle/sheet.pdf',1120)
    im.paste(page,(60,120))
    txt(d,1255,85,'holes.csv',25,TEAL,'code')
    txt(d,1250,183,'孔心坐标',53,WHITE,'bold')
    txt(d,1853,191,'mm',28,PALE,'code','rm')
    with (CACHE/'bundle/holes.csv').open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f))
    assert len(rows)==29 and rows[-1]["孔段组"]=="H07"
    xs=[1258,1401,1555,1718,1855]
    for i,v in enumerate(['孔组','序号','X','Y','直径']):
        txt(d,xs[i],284,v,24,PALE,'bold','lm' if i==0 else 'rm')
    for j,row in enumerate(rows[-7:]):
        y=349+j*67
        d.line((1253,y-34,1858,y-34),'#364f64',1)
        if j==6:d.rounded_rectangle((1237,y-31,1870,y+31),7,fill='#4a3927')
        for k,key in enumerate(('孔段组','序号','X/mm','Y/mm','直径/mm')):
            txt(d,xs[k],y,row[key],27,GOLD if j==6 else WHITE,'codeb' if j==6 else 'code','lm' if k==0 else 'rm')
    txt(d,1256,860,'摘录最后 7 行    /    共 29 行',24,PALE)
    return im

def delivery(t):
    out=paper_scene().copy()
    d=ImageDraw.Draw(out,'RGBA')
    k=window(t,53.2,58.6,.42)
    # Projection of the H07 row onto the actual A3 page.
    x=60+int(1120*8/420)
    y=120+int(1120*(215+6*42.3/7)/420)
    d.rounded_rectangle((x,y,x+570,y+17),3,outline=(229,113,9,int(k*255)),width=2,fill=(255,153,32,int(k*58)))
    return out

@functools.lru_cache(maxsize=4)
def cad_view(k):
    im=read(EVIDENCE/"r2-FTC09-B-focus.jpg")
    out=Image.new('RGB',(1920,960),'#0b141c')
    zoom=8/9+(2.03-8/9)*k
    w,h=min(1920,1920/zoom),min(1080,960/zoom)
    x=min(1920-w,max(0,960-245*k-w/2))
    y=min(1080-h,max(0,540-256*k-h/2))
    width=round(w*zoom)
    out.paste(im.resize((width,960),Image.Resampling.BICUBIC,box=(x,y,x+w,y+h)),((1920-width)//2,0))
    return out

def proof(t):
    if t<61.16:
        src=read(EVIDENCE/"r2-FTC09-B.jpg")
        im=src.crop((0,0,1920,960))
    elif t<63.3:
        im=cad_view(0).copy()
    else:
        k=ease((t-63.3)/1.04)
        im=cad_view(k).copy()
    d=ImageDraw.Draw(im,'RGBA')
    d.rounded_rectangle((1518,868,1874,928),radius=8,fill=(21,42,60,248),outline='#456078',width=1)
    d.ellipse((1542,891,1555,904),fill=TEAL)
    txt(d,1574,898,'AutoCAD 2023   实测截图',23,WHITE,'bold')
    if 64.55<t<68.19:
        k=window(t,64.55,68.19,.3)
        d.rounded_rectangle((1294,315,1450,421),radius=8,outline=(255,174,80,int(255*k)),width=4)
        d.ellipse((576,480,700,604),outline=(255,174,80,int(225*k)),width=3)
    return im

@functools.lru_cache(None)
def summary():
    results=[json.loads(p.read_bytes()) for p in BATCH.glob("*/test.json")]
    jobs=[r for r in results if r["state"]=="passed"]
    valid=sum(r["request"]=="auto" for r in jobs)
    manual=len(jobs)-valid
    dims=sum(r["dimensions"] for r in jobs)
    groups=sum(r["included"] for r in jobs)
    assert len(results)==61 and (valid,manual,dims,groups)==(48,12,410,186)
    assert all(r["identified"]==r["included"] and r["host_cross"]==0 for r in jobs)
    assert [r["id"] for r in results if r["state"]!="passed"]==["FTC08-T"]
    return ((str(dims),"原生尺寸逐项回读"),(str(groups),"已识别孔组全部入图"),("0","处直径引线交叉"))

@functools.lru_cache(None)
def last_card():
    im=board().copy()
    d=ImageDraw.Draw(im)
    brand(d,88,82,1.1)
    txt(d,95,241,'AutoCAD 2023    /    本地实测',28,TEAL,'bold')
    txt(d,88,351,'60 次有效出图',80,WHITE,'bold')
    txt(d,94,450,'48 份自动出图，另做 12 次指定方向测试',32,PALE)
    for i,(num,label) in enumerate(summary()):
        x=92+i*304
        txt(d,x,602,num,88,GOLD,'title')
        txt(d,x+1,691,label,25,WHITE,'reg')
    d.line((94,781,903,781),'#36546e',2)
    txt(d,94,846,'共测 49 份 STEP，其中 1 份纯网格文件无法精确标注。',27,PALE)
    txt(d,94,903,'孔组统计限当前视向。斜孔与公差仍需工程师复核。',27,PALE)
    txt(d,94,997,'AXIS    /    STEP     +     DXF     +     DWG',23,'#8ba6bc','codeb')
    for i,key in enumerate(['HS01','CTC02-B-X','CTC03-B','FTC09-B']):
        pic=pdf(BATCH/key/'sheet.pdf',395)
        x=995+(i%2)*425
        y=178+(i//2)*397
        im.paste(pic,(x,y))
        txt(d,x,y+316,key,26,WHITE,'codeb')
        r=json.loads((BATCH/key/'test.json').read_bytes())
        txt(d,x+394,y+316,str(r["dimensions"])+' 个原生尺寸',22,PALE,'reg','rm')
    return im

def frame(n):
    t=n/FPS
    if n<125:
        return intro(n)
    if t>=68.2:
        img=last_card()
        if t<68.56:
            return Image.blend(body(round(68.16*FPS)),img,ease((t-68.2)/.36))
        return img
    out=body(n)
    if t<5.28:
        out=Image.blend(intro(124),out,ease((t-5)/.28))
    return out

def body(n):
    t=n/FPS
    if t<52.6:area=desk(n)
    elif t<58.6:area=delivery(t)
    else:area=proof(t)
    im=Image.new('RGB',S,INK)
    im.paste(area)
    index=bisect.bisect_right([l[0] for l in LINES],t)-1
    im.paste(rail(index),(0,960))
    d=ImageDraw.Draw(im)
    d.rectangle((0,1074,round(1920*t/LENGTH),1079),GOLD)
    return im

def preview():
    ts=[1.4,5.5,7.35,9.6,12.03,16.8,20.45,23.65,28.3,32.6,38.6,45.9,50.6,55.4,59.9,62.5,66.2,74]
    out=Image.new("RGB",(3*512,6*288))
    for i,t in enumerate(ts):
        im=frame(round(t*FPS))
        im.save(CACHE/f"still{i:02d}.png")
        out.paste(im.resize((512,288),Image.Resampling.LANCZOS),((i%3)*512,(i//3)*288))
    out.save(CACHE/"storyboard.jpg",quality=94)

def encode():
    cmd=['ffmpeg','-v','error','-y','-f','rawvideo','-s','1920x1080','-pix_fmt','rgb24','-r',str(FPS),
        '-i','pipe:0','-an','-vf','scale=out_color_matrix=bt709,format=yuv420p','-color_range','tv',
        '-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-c:v','libx264',
        '-threads','6','-preset','veryfast','-crf','15','-g','50','-movflags','+faststart',str(CACHE/'picture.mp4')]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
        for n in range(FPS*LENGTH):
            pic=frame(n)
            if n==45:pic.save(TARGET/'AXIS-封面.jpg',quality=96,subsampling=0)
            proc.stdin.write(pic.tobytes())
            if n%(5*FPS)==0:print("video",n//FPS,"/",LENGTH,flush=True)
        proc.stdin.close()
        assert proc.wait()==0

def mux():
    for audio,name in [('commentary','中文讲解版'),('instrumental','现场演示版')]:
        target=TARGET/('AXIS-从STEP到可编辑工程图-'+name+'.mp4')
        subprocess.run(['ffmpeg','-v','error','-y','-i',str(CACHE/'picture.mp4'),'-i',str(CACHE/(audio+'.wav')),
            '-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','192k','-ar','48000',
            '-af','loudnorm=I=-17:TP=-1.6:LRA=8','-metadata','title=AXIS 轴线 · 从 STEP 到可编辑工程图',
            '-metadata','artist=AXIS','-movflags','+faststart',str(target)],check=True)
        print(target)

if __name__=="__main__":
    if '--preview' in sys.argv:preview()
    else:
        if '--audio-only' not in sys.argv: encode()
        mux()

