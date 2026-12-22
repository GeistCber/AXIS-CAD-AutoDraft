"""Exercise the local browser interface in an isolated headless Chromium context.
Optional --film records live UI interactions and adds a separate explanatory caption strip.
"""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1]
ART=Path(os.environ.get("AXIS_TEST_ART",ROOT/"docs"/"preview"))
ART=Path(tempfile.mkdtemp(dir=ART,prefix="legacy-")) if os.environ.get("AXIS_TEST_ART") else ART
ART.mkdir(exist_ok=True,parents=True)
URL="http://127.0.0.1:"+os.environ.get("AXIS_PORT","18573")+"/?sample=large&mode=classic"
parser=argparse.ArgumentParser()
parser.add_argument("--film",action="store_true")
config=parser.parse_args()


def ready(p):
    p.locator("#paper svg").wait_for(timeout=215000)
    p.locator("#busy").wait_for(state="hidden",timeout=215000)
    p.wait_for_timeout(360)


def exported(p):
    expect(p.locator(".receipt")).to_be_visible(timeout=20000)
    expect(p.locator("#folder")).to_be_hidden()
    p.locator(".destination summary").click()
    expect(p.locator("#folder")).to_be_visible()
    return Path(p.locator("#folder").inner_text())


def audit_plate(p):
    import csv
    plate=ROOT/"out/public-step-20261222/sources/FTC09-B.step"
    if not plate.exists(): return
    p.locator("#file").set_input_files(str(plate))
    expect(p.locator("#included")).to_have_text("7 组入图",timeout=35000)
    ready(p)
    p.click("#review")
    expected=[]
    for i in range(10):
        expect(p.locator(".inspect strong")).to_have_text(f"孔 {i+1} / 10")
        expect(p.locator("#paper .ring.one")).to_have_count(1)
        expect(p.locator("#overlay text").last).to_have_text(f"#{i+1}")
        expected.append([float(f) for f in p.locator("#info dd").all_text_contents()[:2]])
        p.click("#next")
    expect(p.locator(".inspect strong")).to_have_text("孔 1 / 10")
    p.click("#finish")
    p.click('[data-select="7"]')
    p.click("#locate")
    expect(p.locator("#locate")).to_have_attribute("aria-pressed","true")
    assert int(p.locator("#ratio").inner_text().strip("%"))>=200
    r=p.locator("#space").bounding_box()
    for sel in ("#paper .ring.active",'#paper text.active:text-is("Ø19.05")'):
        b=p.locator(sel).first.bounding_box()
        for a,k in (("x","width"),("y","height")):
            assert r[a]<=b[a] and r[a]+r[k]>=b[a]+b[k],(sel,r,b)
    p.screenshot(path=ART/"detail.png")
    p.click("#locate")
    p.click("#blank")
    expect(p.locator("#count")).to_have_text("0 项标注")
    expect(p.locator("#locate")).to_be_hidden()
    p.click("#export")
    p.click("#restore")
    out=exported(p)
    assert p.locator(".receipt b").all_text_contents()==["1","11","7","29"]
    with (out/"holes.csv").open(encoding="utf-8-sig",newline="") as f:
        rows=[r for r in csv.DictReader(f) if r["孔段组"]=="H01"]
    assert len(rows)==10
    for i,r in enumerate(rows):
        assert int(r["序号"])==i+1
        assert max(abs(float(r[key])-v) for key,v in zip(("X/mm","Y/mm"),expected[i]))<=.00051
    p.click("#close")
    p.click("#blank")
    expect(p.locator("#count")).to_have_text("0 项标注")
    p.click("#export")
    p.click("#outlines")
    out=exported(p)
    assert len((out/"holes.csv").read_text(encoding="utf-8-sig").splitlines())==1
    assert p.locator(".receipt b").all_text_contents()==["1","0","0","0"]
    p.click("#close")
    print("FTC09-B coordinate ordering, focus and outline export checks passed",flush=True)


def test(p):
    p.goto(URL)
    ready(p)
    assert p.locator("#overlay ellipse").count()>=1
    assert p.locator("#paper .tablerow").count()>=5
    if p.locator("#samples").input_value()=="large":
        expect(p.locator("#count")).to_have_text("13 项标注")
        p.screenshot(path=ART/"workspace.png")
        p.locator('.tablerow[data-id="2"]').click(position={"x":4,"y":4})
        expect(p.locator("#info")).to_contain_text("不等分")
        p.click("#review")
        expect(p.locator(".inspect")).to_contain_text("24°")
        p.wait_for_timeout(300)
        p.screenshot(path=ART/"indexing.png")
        p.click("#next")
        expect(p.locator(".inspect")).to_contain_text("39°")
        p.locator("#hidden").check()
        expect(p.locator('#paper path[stroke="#8e9ba8"]').first).to_be_attached()
        expect(p.locator(".inspect")).to_contain_text("39°")
        p.click("#finish")
        p.click("#slice")
        p.wait_for_timeout(350)
        p.screenshot(path=ART/"section.png")
        p.locator("#plane").fill("12")
        expect(p.locator("#depth")).to_have_text("58.144 mm")
        p.click("#orbit")
        p.click("#blank")
        expect(p.locator("#count")).to_have_text("0 项标注")
        p.click("#annotated")
        expect(p.locator("#count")).to_have_text("13 项标注")
        p.click("#manage")
        p.locator('.row input[value="2"]').uncheck()
        p.click("#apply")
        expect(p.locator("#included")).to_have_text("5 组入图")
        assert p.locator('#paper [data-id="2"]').count()==0
        p.click("#plus")
        expect(p.locator("#ratio")).to_have_text("135%")
        p.click("#fit")
        p.select_option("#samples","small")
        ready(p)
        expect(p.locator("#count")).to_have_text("7 项标注")
        expect(p.locator("#projection")).to_contain_text("自动主视 Z")
        p.click("#settings")
        expect(p.locator(".axisStats .current")).to_contain_text("4 个孔位")
        p.select_option("#axis","-Y")
        p.click("#prefs button")
        expect(p.locator("#projection")).to_contain_text("主视 -Y",timeout=40000)
        expect(p.locator("#count")).to_have_text("8 项标注")
        p.screenshot(path=ART/"small.png")
    p.locator("#file").set_input_files(str(ROOT/"samples/AX-160.step"))
    expect(p.locator("#bbox")).to_contain_text("160 × 160 × 52",timeout=30000)
    ready(p)
    p.click('[data-select="2"]')
    expect(p.locator("#info")).to_contain_text("Ø128")
    p.locator("#hidden").check()
    expect(p.locator('#paper path[stroke="#8e9ba8"]').first).to_be_attached()
    p.locator("#hidden").uncheck()
    expect(p.locator('#paper path[stroke="#8e9ba8"]')).to_have_count(0)
    p.click("#settings")
    p.fill("#title","定位法兰复核")
    p.fill("#code","TEST-160")
    p.click("#prefs button")
    expect(p.locator("#modelTitle")).to_have_text("定位法兰复核")
    p.click("#export")
    out=exported(p)
    assert out.is_dir() and len(list(out.glob("*")))==4
    with p.expect_download() as response:
        p.locator('a[href$="sheet.dxf"]').click()
    assert response.value.path().read_bytes()==(out/"sheet.dxf").read_bytes()
    p.click("#close")
    p.click("#settings")
    p.select_option("#axis","X")
    p.click("#prefs button")
    expect(p.locator("#projection")).to_contain_text("主视 X",timeout=40000)
    p.locator("#file").set_input_files({"name":"bad.step","mimeType":"application/step","buffer":b"invalid"})
    expect(p.locator("#toast")).to_contain_text("单零件")
    plate=ROOT/".cache/pagination/sources/TEN.step"
    if plate.is_file():
        p.locator("#file").set_input_files(str(plate))
        expect(p.locator("#included")).to_have_text("10 组入图",timeout=30000)
        ready(p)
        expect(p.locator("#page option")).to_have_count(2)
        p.click('[data-select="10"]')
        expect(p.locator("#page")).to_have_value("1")
        expect(p.locator('#paper .tablerow[data-id="10"]')).to_have_count(1)
        p.select_option("#page","0")
        expect(p.locator('#paper .tablerow[data-id="1"]')).to_have_count(1)
        p.click("#manage")
        p.locator('.row input[value="2"]').uncheck()
        p.click("#apply")
        expect(p.locator("#included")).to_have_text("9 组入图")
        p.click("#export")
        out=exported(p)
        assert len((out/"holes.csv").read_text(encoding="utf-8-sig").splitlines())==10
        import fitz
        with fitz.open(out/"sheet.pdf") as pdf:
            assert len(pdf)==2
        p.click("#close")
        print("Multi-page preview, tab selection and nine-group filtered export passed")
    audit_plate(p)
    p.select_option("#samples","ax")
    ready(p)
    p.set_viewport_size({"width":390,"height":1140})
    p.click('[data-select="2"]')
    p.wait_for_timeout(450)
    assert p.evaluate("document.documentElement.scrollWidth")<=390
    p.screenshot(path=ART/"mobile.png",full_page=True)
    print("UI tested: sample change, linked table, angle check, section, layers, selection, upload, view, title, download, invalid input, narrow screen")


def film(p):
    p.goto(URL)
    ready(p)
    # The caption strip is outside the application. Only the pointer and captions are overlays.
    p.add_style_tag(content="""
        body{height:calc(100dvh - 94px)!important}
        #captionRail{position:fixed;inset:auto 0 0;height:94px;background:#081521;color:white;
          padding:0 38px;display:flex;align-items:center;z-index:20;border-top:1px solid #354657;
          font-size:25px;font-weight:520;letter-spacing:1px;gap:26px}
        #captionRail b{color:#ffb465;font:600 21px Consolas;letter-spacing:3px}
        #captionRail s{height:30px;width:1px;background:#425a69}
        #captionRail small{margin-left:auto;font:16px Consolas;color:#9fb0bf;letter-spacing:1.8px}
        #pointer{position:fixed;z-index:30;width:23px;height:23px;pointer-events:none;
          border-radius:50%;border:2px solid #f78b35;background:#ff953653;box-shadow:0 0 0 3px #ffffffb0;
          transform:translate(-50%,-50%)}
        dialog{margin-top:16vh}
    """)
    p.evaluate("""()=>{
      const rail=document.createElement('div');rail.id='captionRail'
      rail.innerHTML='<b></b><s></s><span></span><small>AXIS   /   STEP → CAD</small>'
      document.body.appendChild(rail)
      const dot=document.createElement('span');dot.id='pointer';document.body.appendChild(dot)
      document.addEventListener('pointermove',e=>{dot.style.left=e.clientX+'px';dot.style.top=e.clientY+'px'})
    }""")
    def caption(n,text):
        p.evaluate("([n,t])=>{document.querySelector('#captionRail b').textContent=n;document.querySelector('#captionRail span').textContent=t}",[n,text])
    def pause(t):
        p.wait_for_timeout(t*1000)
    def point(sel,x=.5,y=.5):
        r=p.locator(sel).bounding_box()
        return r["x"]+x*r["width"],r["y"]+y*r["height"]
    def click(sel,x=.5,y=.5):
        p.mouse.move(*point(sel,x,y),steps=12)
        pause(.2)
        p.mouse.click(*point(sel,x,y))
        pause(.45)
    def sweep(sel,x1,y1,x2,y2,steps):
        a,b=point(sel,x1,y1);c,d=point(sel,x2,y2)
        p.mouse.move(a,b,steps=8);p.mouse.down()
        for k in range(steps):
            p.mouse.move(a+(c-a)*(k+1)/steps,b+(d-b)*(k+1)/steps)
            pause(.036)
        p.mouse.up()
    caption("01 / 06","一份 STEP，自动排出主视、正投影和 A–A 断面")
    pause(2.3)
    sweep("#mesh",.38,.54,.72,.65,31)
    pause(1)
    caption("02 / 06","切换轮廓和标注，核对自动生成的尺寸与孔表")
    click("#blank");pause(1.4)
    click("#annotated");pause(1.7)
    x,y=point("#paper",.274,.43)
    p.mouse.move(x,y,steps=12)
    for _ in range(7):
        p.mouse.wheel(0,-100);pause(.11)
    pause(1.7)
    click("#fit")
    caption("03 / 06","同样是共圆孔，Ø150 上的 8 孔等分，Ø280 上的 10 孔却不等分")
    click("#orbit")
    click('.tablerow[data-id="2"]',.01,.5)
    pause(2.0)
    click("#review")
    expect(p.locator(".inspect")).to_be_visible()
    caption("03 / 06","相邻夹角从 24° 变到 39°，逐孔核对坐标，避免误标等分")
    pause(2.1)
    click("#next");pause(1.8)
    click("#next");pause(1.1)
    click("#finish")
    caption("04 / 06","沿 Y 轴剖切，橙色斜线显示切到的实体，孔腔保持贯通")
    click("#slice");pause(1.7)
    sweep("#plane",.50,.50,.78,.50,17)
    sweep("#plane",.78,.50,.35,.50,24)
    click("#slice");pause(1.6)
    caption("05 / 06","导入另一件阶梯法兰，同轴的 Ø18 和 Ø11 孔段分别标注")
    p.locator("#file").set_input_files(str(ROOT/"samples/AX-160.step"))
    expect(p.locator("#bbox")).to_contain_text("160 × 160",timeout=30000)
    ready(p)
    click('[data-select="2"]');pause(2.0)
    click('[data-select="3"]');pause(1.3)
    click("#slice");pause(1.6)
    caption("06 / 06","回到径向壳体，导出可编辑 DXF、审阅 PDF、矢量图和孔位表")
    p.select_option("#samples","large")
    ready(p)
    pause(1.6)
    click("#export")
    p.locator(".receipt").wait_for(timeout=20000)
    print("Film export",p.locator("#folder").text_content())
    pause(3.2)
    p.click("#close")
    caption("06 / 06","AutoCAD 2023 核心控制台已实测，DWG 回读保留 13 个原生尺寸")
    p.mouse.move(1895,946)
    pause(3.1)


with sync_playwright() as a:
    launch={"headless":True,"args":["--enable-unsafe-swiftshader"]}
    shells=list((Path.home()/"AppData/Local/ms-playwright").glob("chromium_headless_shell-*/**/chrome-headless-shell.exe"))
    if shells:
        launch["executable_path"]=str(max(shells))
    b=a.chromium.launch(**launch)
    size={"width":1920 if config.film else 1600,"height":1080 if config.film else 980}
    opts={"viewport":size,"locale":"zh-CN"}
    if config.film:
        opts.update(record_video_dir=tempfile.mkdtemp(dir=ROOT/".cache"),record_video_size=size)
    context=b.new_context(**opts)
    p=context.new_page()
    errors=[]
    p.on("pageerror",lambda err:errors.append(str(err)))
    try:
        (film if config.film else test)(p)
    finally:
        context.close()
        b.close()
    assert not errors,errors
    if config.film:
        path=p.video.path()
        print("Screen recording",path)
        out=ART/"AXIS.mp4"
        subprocess.run(["ffmpeg","-loglevel","error","-y","-i",str(path),"-an","-pix_fmt","yuv420p",
                        "-c:v","libx264","-preset","veryfast","-crf","15","-movflags","+faststart",str(out)],check=True)
        print(out)
