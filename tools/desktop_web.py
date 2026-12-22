"""Stage a web-to-desktop trial via real file inputs on an isolated AXIS loopback server."""
from playwright.sync_api import sync_playwright,expect
from pathlib import Path
import json,os,sys,re,shutil,hashlib,time

ROOT=Path(__file__).resolve().parents[1]
assert re.fullmatch("[a-zA-Z0-9.-]+",sys.argv[1])
BASE=ROOT/"out"/sys.argv[1]
URL="http://127.0.0.1:"+os.environ["AXIS_PORT"]+"/?sample=ax"
cases={"REF-slot":".cache/originals/slot.step","REF-shaft":".cache/originals/shaft.step",
       "REF-box":".cache/originals/box.step","REF-boss":".cache/originals/boss.step",
       "REF-dense":".cache/originals/dense.step","BOX905":"out/public-step-20261222/sources/BOX905.step",
       "BOX907":"out/public-step-20261222/sources/BOX907.step",
       "FTC10-B":"out/public-step-20261222/sources/FTC10-B.step",
       "FTC10-B-Z":"out/public-step-20261222/sources/FTC10-B.step","AX-160":"samples/AX-160.step",
       "gt-small":"samples/gt (1).step","gt":"samples/gt.step"}


if os.environ.get("AXIS_INPUT_MANIFEST"):
    rows=json.loads(Path(os.environ["AXIS_INPUT_MANIFEST"]).read_bytes())
    cases={name.replace("_","-"):path for name,path,*_ in rows if not name.startswith("repeat-")}

def ready(page):
    page.locator("#busy").wait_for(state="hidden",timeout=260000)
    expect(page.locator("#export")).to_be_enabled(timeout=50000)
    page.wait_for_timeout(220)


def exercise(browser,code,file):
    target=BASE/"cases"/code
    if (target/"web.json").exists():
        return
    target.mkdir(exist_ok=True,parents=True)
    page=browser.new_page(viewport=dict(width=1630,height=982))
    page.set_default_timeout(35000)
    problems=[]
    def error(message):
        problems.append(str(message))
        print(code,"page error",str(message)[:240],flush=True)
    page.on("pageerror",error)
    page.on("console",lambda m:print(code,m.text[:240],flush=True) if m.type=="error" else None)
    page.on("response",lambda r:print(code,r.status,r.url.split("/")[-1][:100],flush=True)
            if r.status>=400 and "/api/" in r.url else None)
    page.goto(URL)
    page.locator("#paper svg").wait_for(state="attached",timeout=220000)
    ready(page)
    t=time.perf_counter()
    try:
        with page.expect_response("**/api/preview",timeout=270000) as result:
            page.locator("#file").set_input_files(file)
        ready(page)
        if code.endswith("-Z"):
            page.locator("#settings").click()
            page.locator("#axis").select_option("Z")
            with page.expect_response("**/api/preview",timeout=270000) as result:
                page.locator("#prefs button").click()
            ready(page)
        assert result.value.ok
        shown=int(page.locator("#count").inner_text().split()[0])
        assert page.locator("#engNav").is_visible()
        assert shown>0 and page.locator("#paper svg").count()
        assert page.locator("#mesh").evaluate("c=>c.getContext('webgl2')!==null && c.width>100")
        page.locator("[data-tab=tree]").click()
        page.screenshot(path=str(target/"model.png"))
        page.locator("[data-tab=views]").click()
        expect(page.locator("#engPanel")).to_contain_text("当前主视")
        page.locator("[data-tab=dims]").click()
        if page.locator("#dimList button[data-dim^=D]").count():
            page.locator("#dimList button[data-dim^=D]").first.click()
            expect(page.locator("#paper text.eng-focus").first).to_be_visible()
        page.screenshot(path=str(target/"dimension.png"))
        if code in ("gt","gt-small") and page.locator("#dimFilter option[value=covered]").count():
            page.locator("#dimFilter").select_option("covered")
            page.locator("#dimList button").first.click()
            expect(page.locator("#dimEditor")).to_contain_text("已记录同一几何值")
            page.screenshot(path=str(target/"proof.png"))
            page.locator("#dimFilter").select_option("")
            if code=="gt-small":
                page.locator('#dimList button[data-dim="PH004D"]').click()
                expect(page.locator("#dimEditor")).to_contain_text("关联面")
                assert "整体" not in page.locator("#dimEditor").inner_text()
                page.screenshot(path=str(target/"bore.png"))
        page.locator("[data-tab=qa]").click()
        expect(page.locator("#priority")).to_contain_text("加工覆盖")
        if code=="gt-small":
            match=page.locator("#checkList button").filter(has_text="定义点共投影")
            expect(match).to_have_count(1)
            match.first.evaluate("(b)=>b.closest('details').open=true")
            match.first.click()
            expect(page.locator("#paper text.eng-focus").first).to_be_visible()
            page.screenshot(path=str(target/"projection-review.png"))
        page.screenshot(path=str(target/"quality.png"))
        with page.expect_response("**/api/export",timeout=120000) as saved:
            page.locator("#export").click()
        payload=saved.value.json()
        assert payload["dims"]==shown and payload["engineering"]
        folder=Path(payload["folder"])
        assert folder.is_relative_to(ROOT/".cache/client")
        for name in ("sheet.dxf","sheet.pdf","sheet.svg","holes.csv","engineering.json","sheet.ok","decision.json"):
            shutil.copyfile(folder/name,target/name)
        exported=json.loads((target/"engineering.json").read_bytes())
        assert len(exported["views"])>=3 and exported["features"] and exported["quality"]
        if exported["native"] and "witness" in exported["native"][0]:
            page.locator("#modal #close").click()
            expect(page.locator("#modal")).to_be_hidden()
            page.locator("[data-tab=dims]").click()
            page.locator("#dimFilter").select_option("")
            checks=[]
            for dim in exported["native"]:
                witness=dim["witness"]
                if not (dim["id"].startswith("P") or witness.get("sectionProof")):
                    continue
                ident=dim["id"]
                entry=page.locator(f'#dimList button[data-dim="{ident}"]')
                assert entry.get_attribute("data-feature")==dim["fid"]
                entry.click()
                glyph=page.locator(f'#paper text.eng-focus[data-dim="{ident}"]')
                expect(glyph.first).to_be_visible()
                assert glyph.first.get_attribute("data-fid")==dim["fid"]
                faces=page.locator("#dimEvidence button[data-face]")
                available={int(s) for s in faces.evaluate_all("xs=>xs.map(b=>b.dataset.face)")}
                assert witness["faces"] and set(witness["faces"])<=available
                if len(witness["faces"])<=2:
                    for face in witness["faces"]:
                        page.locator(f'#dimEvidence button[data-face="{face}"]').first.click()
                page.locator("#showWitness").click()
                checks.append([ident,dim["fid"],witness["faces"]])
                if witness.get("sectionProof") or dim["id"] in ("PH004D","P1N4"):
                    page.screenshot(path=str(target/(ident+".png")))
            (target/"inspected.json").write_text(json.dumps(checks),encoding="utf-8")
        meta=dict(axis=page.locator("#projection").inner_text().split("主视")[-1].split("/")[0].strip(),
                  dims=shown,quality=exported["quality"])
        assert not problems,problems
        record=dict(code=code,axis=meta["axis"],source=file.name,sha256=hashlib.sha256(file.read_bytes()).hexdigest(),
                    dimensions=meta["dims"],quality=meta["quality"]["summary"],pages=payload["pages"],
                    dxf=hashlib.sha256((target/"sheet.dxf").read_bytes()).hexdigest(),seconds=round(time.perf_counter()-t,2))
        (target/"web.json").write_text(json.dumps(record,indent=2,ensure_ascii=False),encoding="utf-8")
        print("DESK_WEB",code,meta["axis"],meta["dims"],flush=True)
    except Exception:
        page.screenshot(path=str(target/"failed.png"))
        raise
    finally:
        page.close()


with sync_playwright() as api:
    shells=list((Path.home()/"AppData/Local/ms-playwright").glob("chromium_headless_shell-*/**/chrome-headless-shell.exe"))
    browser=api.chromium.launch(headless=True,executable_path=str(max(shells)) if shells else None,
                                args=["--enable-unsafe-swiftshader"])
    failed=[]
    try:
        for code,file in cases.items():
            if len(sys.argv)<3 or code in sys.argv[2:]:
                try:exercise(browser,code,ROOT/file)
                except Exception as e:
                    print("FAILED",code,str(e)[:160],flush=True)
                    failed.append(code)
        if failed:raise SystemExit(str(failed))
    finally:
        browser.close()
