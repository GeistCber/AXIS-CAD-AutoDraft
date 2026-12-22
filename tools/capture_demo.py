"""Frame-accurate capture of AXIS with the real browser controls. Run via private_run.py."""
import os, sys, csv, math, shutil, json, time
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/".cache/client"
SRC=ROOT/"out/public-step-20261222/sources/FTC09-B.step"
URL="http://127.0.0.1:"+os.environ["AXIS_PORT"]+"/"
FR=OUT/"record"
FR.mkdir(exist_ok=True,parents=True)
W,H=1536,768
F=25
motion=[]

def ease(k):
    return k*k*(3-2*k)

def sync(page,n=2):
    page.evaluate("async n=>{while(n--)await new Promise(requestAnimationFrame)}",n)

def wait_model(p):
    p.locator("#paper svg").wait_for(timeout=210000)
    p.locator("#busy").wait_for(state="hidden",timeout=210000)
    p.evaluate("document.fonts.ready")
    sync(p,3)

def center(p,css,u=.5,v=.5):
    rec=p.locator(css).bounding_box()
    return (rec['x']+rec['width']*u,rec['y']+rec['height']*v)

def hero(p):
    p.set_viewport_size(dict(width=2540,height=1490))
    sync(p,4)
    p.click("#guide")
    rec=p.locator(".viewport").bounding_box()
    p.mouse.move(*center(p,"#mesh",.64,.52))
    p.mouse.down()
    for j in range(125):
        t=j/124
        p.mouse.move(*center(p,"#mesh",.64-.32*t,.52+.018*math.sin(math.pi*t*2)))
        sync(p)
        p.screenshot(path=FR/f"hero{j:03d}.jpg",type="jpeg",quality=98,clip=rec)
        if j%25==0: print("Opening model rotation",j,flush=True)
    p.mouse.up()
    p.click("#guide")
    p.click("#orbit")
    p.set_viewport_size(dict(width=W,height=H))
    sync(p,4)

def film(p):
    def snap(t,delay=0):
        if delay: p.wait_for_timeout(delay)
        sync(p,2)
        p.screenshot(path=FR/f"desk{round(t*F):04d}.png")
    def move(t,sel,u=.5,v=.5,click=True):
        x,y=center(p,sel,u,v)
        motion.append((t,x,y,int(click)))
        p.mouse.move(x,y)
        return (x,y)
    def press(t,sel,after=None):
        x,y=move(t,sel)
        p.mouse.click(x,y)
        if after:after()
        snap(t+.08,205)
    snap(5,220)
    def count(n):
        return lambda:expect(p.locator("#count")).to_have_text(f"{n} 项标注")
    press(6.16,"#blank",count(0))
    press(8.08,"#annotated",count(13))
    press(10.68,"#slice")
    bar=p.locator("#plane").bounding_box()
    x,y=move(11.44,"#plane")
    p.mouse.down()
    for j in range(73):
        t=j/72
        f=.50+.25*ease(t/.43) if t<.43 else .75-.48*ease((t-.43)/.57)
        q=bar["x"]+bar["width"]*f
        p.mouse.move(q,y)
        motion.append((11.48+j/F,q,y,0))
        if "--reuse-slider" not in sys.argv:
            snap(11.48+j/F)
        else:
            assert (FR/f"desk{287+j:04d}.png").exists()
    p.mouse.up()
    press(15.12,"#orbit")
    press(16.16,'[data-select="2"]')
    expect(p.locator("#review")).to_contain_text("不等分")
    press(18.04,"#review")
    expect(p.locator(".inspect")).to_contain_text("24°")
    press(22.36,"#next")
    expect(p.locator(".inspect")).to_contain_text("39°")
    press(25.48,"#finish")
    print("Section and indexing captured")
    x,y=move(26.76,"#import")
    with p.expect_file_chooser() as upload:
        p.mouse.click(x,y)
    upload.value.set_files(str(SRC))
    expect(p.locator("#included")).to_have_text("7 组入图",timeout=35000)
    wait_model(p)
    snap(27.16,250)
    press(30.2,"#settings")
    expect(p.locator(".axisStats .current")).to_contain_text("29 个孔位")
    p.fill("#title","NIST FTC 09")
    p.fill("#code","FTC09-B")
    p.locator("#caption").click()
    snap(30.64,120)
    press(34.76,"#prefs button",lambda:expect(p.locator("#modelTitle")).to_have_text("NIST FTC 09"))
    press(36.04,"#review")
    press(37.92,"#next")
    press(39.56,"#next")
    press(41.12,"#finish")
    press(42.16,'[data-select="7"]')
    expect(p.locator("#info")).to_contain_text("19.05")
    press(43.52,"#locate")
    print("Detail zoom",p.locator("#ratio").inner_text())
    press(47.4,"#locate")
    press(48.4,"#export",lambda:p.locator(".receipt").wait_for())
    assert p.locator(".receipt b").all_text_contents()==["1","11","7","29"]
    assert not p.locator("#folder").is_visible()
    out=Path(p.locator("#folder").text_content())
    actual=OUT/"bundle"
    actual.mkdir(exist_ok=True)
    row=json.loads((ROOT/"out/public-step-r3/cases/FTC09-B/test.json").read_bytes())
    assert row["state"]=="passed" and 19.05 in row["measured"]
    for name in ("sheet.pdf","sheet.dxf","sheet.svg","holes.csv"):
        with p.expect_download() as download:
            p.locator(f'a[href$="{name}"]').click()
        download.value.save_as(actual/name)
        assert (actual/name).read_bytes()==(out/name).read_bytes()
    assert (actual/"holes.csv").read_bytes()==(ROOT/"out/public-step-r3/cases/FTC09-B/holes.csv").read_bytes()
    np.save(FR/"events.npy",np.array(motion))
    print("Workbench output captured, CSV matched AutoCAD test case")

if __name__=="__main__":
    with sync_playwright() as a:
        shells=list((Path.home()/"AppData/Local/ms-playwright").glob("chromium_headless_shell-*/**/chrome-headless-shell.exe"))
        launch={"headless":True,"args":["--enable-unsafe-swiftshader"]}
        if shells: launch["executable_path"]=str(max(shells,key=lambda p:p.stat().st_mtime))
        b=a.chromium.launch(**launch)
        p=b.new_page(viewport={"width":W,"height":H},device_scale_factor=1.5,locale="zh-CN")
        errors=[]
        p.on("pageerror",lambda e:errors.append(str(e)))
        try:
            p.goto(URL)
            wait_model(p)
            if "--desk" not in sys.argv: hero(p)
            if "--hero" not in sys.argv: film(p)
        finally:
            b.close()
        assert not errors,errors

