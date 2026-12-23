"""Local-only GT review cut. Uses the offline comparison and recorded CAD zooms.
Never use this directory as submission material.
"""
import csv, json, sys
from pathlib import Path
from fractions import Fraction
import av
from PIL import Image,ImageDraw,ImageFont
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'out/acceptance'
# Editorial bookmarks only. All geometries, values, statuses and CAD handles
# are read from the archived local run, never passed to the drawing engine.
SHOT_LIST=ROOT/'docs/本地演示模板/复核片分镜.json'
EDIT=json.loads(SHOT_LIST.read_text(encoding='utf-8-sig'))
def read(p):return json.loads(p.read_bytes())
def capture(dest):
    with sync_playwright()as pw:
        exe=max((Path.home()/'AppData/Local/ms-playwright').glob('chromium_headless_shell-*/**/chrome-headless-shell.exe'))
        browser=pw.chromium.launch(headless=True,executable_path=str(exe),args=['--disable-gpu'])
        p=browser.new_page(viewport=dict(width=1440,height=810),device_scale_factor=1.3)
        errors=[]
        p.on('pageerror',lambda ex:errors.append(str(ex)))
        url=(BASE/'index.html').as_uri()
        p.goto(url)
        for i,(name,uid,*_)in enumerate(EDIT):
            if uid=='cad':continue
            if uid=='pending':
                p.select_option('#filter','待核与待排')
                assert p.locator('#list button').count()==71
            else:
                p.goto(url+'#'+name+'/'+uid)
                p.wait_for_function('u=>document.getElementById("info").textContent.includes(u)',arg=uid,timeout=4000)
                assert p.locator('#mark1').is_visible()
            p.wait_for_function("Array.from(document.images).every(i=>i.complete&&i.naturalWidth>0)")
            p.screenshot(path=dest/f'{i:02d}.png')
        assert not errors
        browser.close()

def make(dest):
    rows=read(BASE/'print-check.json')['rows']
    ids={r['uid']:r for r in rows if r['hot']}
    assert len(ids)==7 and set(ids)=={uid for _,uid,*_ in EDIT[:8]if uid!='cad'}
    assert sum(r['mark']=='待排或待核'for r in rows)==80
    dest.mkdir(exist_ok=False)
    capture(dest)
    def font(px,bold=False):
        return ImageFont.truetype("C:/Windows/Fonts/"+("msyhbd"if bold else"msyh")+".ttc",px)
    top,cap,small=font(24,True),font(36,True),font(20)
    chapters=[];frames=0;w,h=1920,1080
    navy='#0b1927';ice='#f1f6fa';gold='#ffb760';teal='#79decb'
    montage=Image.new("RGB",(420*3,236*5),navy)
    with av.open(str(dest/'作品演示.mp4'),mode='w',options={'movflags':'+faststart'}) as mux:
        stream=mux.add_stream('libx264',rate=24)
        stream.pix_fmt='yuv420p';stream.thread_count=2
        stream.width=w;stream.height=h
        stream.options={'preset':'veryfast','crf':'14','tune':'stillimage','g':'48'}
        for i,(part,uid,duration,caption,speech)in enumerate(EDIT):
            n=round(duration*24)
            f=ROOT/'out/desktop-r5/out'/part/'reopen-detail.png' if uid=='cad' else dest/f'{i:02d}.png'
            with Image.open(f)as im:im=im.convert('RGB')
            scene=Image.new('RGB',(w,h),navy)
            scale=min(1800/im.width,914/im.height)
            sw,sh=round(im.width*scale),round(im.height*scale)
            scene.paste(im.resize((sw,sh),Image.Resampling.LANCZOS),((w-sw)//2,56+(914-sh)//2))
            d=ImageDraw.Draw(scene)
            d.text((60,26),'AXIS   /   标注复核',font=top,fill=teal,anchor='lm')
            d.text((1860,26),'本地验证     ·     请勿外发',font=small,fill=gold,anchor='rm')
            d.rectangle((60,1002,65,1044),fill=gold)
            d.text((88,1023),('大件'if part=='gt'else'小件')+'    /    '+str(i+1).zfill(2),font=top,fill=gold,anchor='lm')
            d.text((960,1022),caption,font=cap,fill=ice,anchor='mm')
            if uid not in ('cad','pending'):
                r=next(q for q in rows if q['part']==part and q['uid']==uid)
                evidence=r['fid']+'    ·    P'+str(r['page'])
                if r['hot'] and r['value']==90:
                    evidence='面 '+str(r['faces'][0])+'    ·    P'+str(r['page'])
            elif uid=='cad':evidence='DWG   /   重开'
            else:evidence='加工覆盖率未评定'
            d.text((1858,1023),evidence,font=top,fill=teal,anchor='rm')
            montage.paste(scene.resize((420,236)),((i%3)*420,(i//3)*236))
            chapters.append(dict(start=round(frames/24,3),source=part+'-'+uid,frames=n,caption=caption,speech=speech))
            print(i,uid,frames,flush=True)
            fixed=av.VideoFrame.from_image(scene).reformat(format='yuv420p')
            for j in range(n):
                fixed.pts=frames;fixed.time_base=Fraction(1,24)
                for packet in stream.encode(fixed):mux.mux(packet)
                frames+=1
        for packet in stream.encode():mux.mux(packet)
    montage.save(dest/'review.jpg',quality=93)
    (dest/'edit.json').write_text(json.dumps(dict(frames=frames,seconds=frames/24,clips=chapters),ensure_ascii=False,indent=2),encoding='utf8')
if __name__=='__main__':make(ROOT/'out'/sys.argv[1])
