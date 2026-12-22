"""Responsive acceptance tests and reproducible recordings for the actual local desk."""
import json,sys,os,hashlib,shutil,time
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
root=Path(__file__).resolve().parents[1]
dest=root/"out"/sys.argv[1]
dest.mkdir(exist_ok=False)
rows={n:Path(path) for n,path,*_ in json.loads((root/"out/public-step-v3.full/manifest.json").read_bytes())}
url="http://127.0.0.1:"+os.environ["AXIS_PORT"]+"/?sample=ax"
record=len(sys.argv)>2
trace=[]
def snap(p,name,caption="",duration=2.8):
    p.wait_for_timeout(250)
    p.screenshot(path=dest/(name+".png"))
    trace.append(dict(file=name,caption=caption,duration=duration,ms=round(time.monotonic()*1000)))
    print(name,flush=True)
def settled(p):
    p.locator("#busy").wait_for(state="hidden",timeout=290000)
    p.locator("#paper svg").wait_for(state="visible",timeout=290000)
    p.wait_for_timeout(220)
def upload(p,file):
    with p.expect_response("**/api/preview",timeout=295000) as req:
        p.locator("#file").set_input_files(file)
    assert req.value.ok,req.value.text()[:180]
    settled(p)
    return req.value.json()["meta"]
def tab(p,name):p.locator('[data-tab="'+name+'"]').click()
def apply(p,btn):
    with p.expect_response("**/api/preview",timeout=120000) as r:p.locator(btn).click()
    assert r.value.ok,r.value.text()[:120]
    settled(p)
    return r.value.json()["meta"]
def pick(p,uid):
    tab(p,"dims")
    p.locator('#dimList button[data-dim="'+uid+'"]').click()
    expect(p.locator('#paper text.eng-focus').first).to_be_visible()
def checks(p):
    for t,n in [('wrong','CTC05-A'),('skew','QD-golden_oriented_slots')]:
        m=upload(p,rows[n])
        tab(p,'qa')
        snap(p,t+'-clean')
        # Deliberately hide a real, previously visible measurement.
        d=next(d for d in m["plan"] if not d.get("reference") and (t=="wrong" and d["label"]=="端部半径" or t=="skew" and d["label"]=="通槽宽"))
        pick(p,d['id'])
        p.locator("#dimHide").check()
        result=apply(p,"#dimApply")
        assert any(x["code"]=="hiddenControl" for x in result["decision"]["blocks"])
        for w,h in [(1280,720),(1366,768),(1440,900),(1920,1080),(390,844)]:
            p.set_viewport_size(dict(width=w,height=h))
            tab(p,'qa')
            snap(p,t+'-'+str(w))
            info=p.evaluate("""()=>{const box=document.querySelector('#engPanel').getBoundingClientRect()
            return {width:document.documentElement.scrollWidth,buttons:['.what','.why','#resolveIssue','#findIssue'].map(s=>{
            const r=document.querySelector('#priority '+s).getBoundingClientRect()
            return [s,Math.round(r.y),Math.round(r.bottom),r.top>=Math.max(0,box.y)&&r.bottom<=Math.min(innerHeight,box.bottom)+1]})}}""")
            trace[-1].update(info,ok=info["width"]<=w and all(x[-1] for x in info["buttons"]))
            p.locator("#findIssue").click()
            assert p.locator('#ratio').inner_text()!='100%'
            p.locator("#returnView").click()
        p.set_viewport_size(dict(width=1440,height=900))
        if p.locator("#resolveIssue").inner_text()!="恢复标注":
            p.locator("#nextIssue").click()
        restored=apply(p,"#resolveIssue")
        assert not restored["decision"]["blocks"],restored["decision"]["blocks"][:1]
        snap(p,t+'-restored')
        with p.expect_response("**/api/export") as done:p.locator("#export").click()
        assert done.value.ok,done.value.text()[:120]
        p.locator('#modal #close').click()
def movie(p):
    # Frames are from the running application. No simulated panels or drawn measurements.
    snap(p,"01","AXIS  轴线     /     从 STEP 到可编辑图纸",3.2)
    p.locator('#import').hover()
    with p.expect_response("**/api/preview",timeout=295000) as req:
        p.locator("#file").set_input_files(rows["REF-flange"])
        p.locator("#busy").wait_for(state="visible",timeout=8000)
        p.screenshot(path=dest/"02.png")
        trace.append(dict(file="02",caption="导入原创法兰，自动解析实体",duration=1.8))
    assert req.value.ok
    m=req.value.json()['meta']
    settled(p)
    box=p.locator("#mesh").bounding_box()
    x=box["x"]+.55*box["width"];y=box["y"]+.47*box["height"]
    p.mouse.move(x,y);p.mouse.down()
    for j in range(36):
        f=(j+1)/36
        p.mouse.move(x-165*f*f*(3-2*f),y-42*f)
        p.screenshot(path=dest/f"orbit-{j:03}.png")
    p.mouse.up()
    tab(p,"tree")
    snap(p,"03","旋转实体，核对特征与图纸",3.4)
    tab(p,"classic")
    p.locator("#plan").click()
    snap(p,"04","俯视定位，六孔均布在 Ø120 分度圆上",3.6)
    p.locator("#locate").click()
    snap(p,"05","放大孔组，核对 6 × Ø8 与引线",3.4)
    p.locator("#fit").click()
    p.locator("#orbit").click()
    angle=next(d for d in m['plan'] if "等分" in d['label'])
    pick(p,angle["id"])
    p.locator('#plus').click()
    assert abs(angle["value"]-60)<.05
    snap(p,"06","点选 60° 等分角，联动查看来源面",3.8)
    tab(p,'classic')
    counter=rows["REF-counter"]
    m=upload(p,counter)
    snap(p,"07","换入沉孔板，检查两级孔口",3.1)
    p.locator('#slice').click()
    assert abs(float(p.locator('#depth').inner_text().split()[0])-m["groups"][0]["pts"][0][1])<.001
    snap(p,"08","剖切面通过孔轴，露出台肩",3.7)
    p.locator('#page').select_option(str(len(m["pageGroups"])-1))
    snap(p,"09","从剖面区分入口、台肩与下段",3.8)
    uid=next(d["id"] for d in m["plan"] if d["label"]=="沉孔深")
    p.locator("#orbit").click()
    pick(p,uid)
    p.locator("#plus").click()
    snap(p,"10","沉孔深 6 mm，取自入口与台肩",3.6)
    p.locator("#dimHide").check()
    snap(p,"11","试着隐藏这条控制尺寸",2.6)
    failed=apply(p,"#dimApply")
    assert failed["decision"]["blocks"]
    snap(p,"12","缺少控制尺寸，暂停导出",4)
    for _ in range(6):
        if p.locator("#resolveIssue").inner_text()=="恢复标注":break
        p.locator("#nextIssue").click()
    p.locator("#findIssue").click()
    snap(p,"13","定位缺失尺寸，回到对应孔壁",3.4)
    m=apply(p,"#resolveIssue")
    assert not m["decision"]["blocks"]
    snap(p,"14","恢复标注，重新计算检查结果",3.5)
    with p.expect_response("**/api/export") as done:p.locator("#export").click()
    receipt=done.value.json()
    assert done.value.ok,receipt
    p.locator('#modal').wait_for()
    snap(p,"15","导出工程审阅稿，保留可追溯记录",4.1)
    p.locator('#modal #close').click()
    pick(p,uid)
    snap(p,"16","沿用本次 DXF，转到 AutoCAD 2023",3.2)
    path=Path(receipt['folder'])
    receipt['target']=uid
    (dest/'export.json').write_text(json.dumps(receipt,ensure_ascii=False),encoding='utf8')
    for src in path.glob('*.*'):
        if src.is_file():shutil.copyfile(src,dest/src.name)
with sync_playwright() as pw:
    shell=max((Path.home()/"AppData/Local/ms-playwright").glob("chromium_headless_shell-*/**/chrome-headless-shell.exe"))
    browser=pw.chromium.launch(headless=True,executable_path=str(shell),args=["--enable-unsafe-swiftshader"])
    p=browser.new_page(viewport=dict(width=1600 if record else 1440,height=900),device_scale_factor=1.2 if record else 1)
    p.on("pageerror",lambda error:print("PAGE ERROR",str(error)[:160],flush=True))
    try:
        p.goto(url)
        settled(p)
        if record:movie(p)
        else:checks(p)
    except Exception:
        p.screenshot(path=dest/"error.png")
        raise
    finally:
        browser.close()
        (dest/"trace.json").write_text(json.dumps(trace,ensure_ascii=False,indent=2),encoding="utf8")
    if not record:assert len([q for q in trace if q.get('ok')])==10
