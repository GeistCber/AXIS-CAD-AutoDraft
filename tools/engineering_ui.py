"""Browser smoke test for the engineering inspector. Exports use a private workbench."""
import os
from pathlib import Path
import sys
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1]
URL="http://127.0.0.1:"+os.environ["AXIS_PORT"]+"/?sample=ax"
art=Path(os.environ["AXIS_TEST_ART"])/sys.argv[1]
art.mkdir(exist_ok=False,parents=True)


def ready(p):
    p.locator("#paper svg").wait_for(timeout=240000)
    p.locator("#busy").wait_for(state="hidden",timeout=240000)
    expect(p.locator("#export")).to_be_enabled(timeout=30000)
    p.wait_for_timeout(180)


def exercise(p):
    errors=[]
    p.on("pageerror",lambda e:errors.append(str(e)))
    p.goto(URL+"&learn=2")
    ready(p)
    expect(p.locator("#engPanel")).to_contain_text("工程出图练习")
    p.locator('[data-to=dims]').click()
    expect(p.locator('#dimEditor .focus')).to_be_visible()
    p.locator('[data-tab=guide]').click()
    p.screenshot(path=str(art/"practice.png"))
    assert p.locator("#mesh").evaluate("el=>el.width>100")
    p.locator('[data-tab=tree]').click()
    p.locator("#engPanel details summary").first.click()
    p.locator("#engPanel details").first.locator("button").first.click()
    expect(p.locator("#featureFocus")).to_contain_text("F0001")
    p.screenshot(path=str(art/"tree.png"))
    p.locator("#file").set_input_files(ROOT/".cache/originals/slot.step")
    expect(p.locator("#modelTitle")).to_contain_text("slot",timeout=240000)
    ready(p)
    card=p.locator("#engPanel details").filter(has_text="腰形槽").first
    card.locator("summary").click()
    card.locator("button").first.click()
    expect(p.locator("#paper text.eng-focus").first).to_be_visible()
    p.screenshot(path=str(art/"slot.png"))
    p.locator('[data-tab=views]').click()
    p.locator("#scoreViews").click()
    expect(p.locator("#scoreResults button")).to_have_count(3)
    expect(p.locator("#scoreResults button").first).to_contain_text("Z")
    p.locator("#sectionMode").select_option("local")
    with p.expect_response("**/api/preview") as response:
        p.locator("#setViews").click()
    assert response.value.ok
    ready(p)
    expect(p.locator("#sectionMode")).to_have_value("local")
    p.screenshot(path=str(art/"views.png"))
    def update(button):
        with p.expect_response("**/api/preview",timeout=45000) as res:
            p.locator(button).click()
        assert res.value.ok,res.value.text()[:150]
        ready(p)
        return res.value.json()["meta"]
    p.locator('[data-tab=rules]').click()
    p.locator("#modeChoice").select_option("detail")
    p.locator("#methodChoice").select_option("baseline")
    p.locator("#paperSuggest").click()
    expect(p.locator("#paperChoice")).to_have_value("A4")
    p.locator("#paperChoice").select_option("A2")
    p.locator("#projectionChoice").select_option("first")
    p.locator("#datumChoice").select_option("custom")
    for j in range(3):
        p.locator(".xyz").nth(j).fill(str(-10-j))
    p.locator("#engPanel details summary").click()
    p.locator("#loadPmi").click()
    expect(p.locator("#pmiResults")).to_contain_text("未读取到",timeout=120000)
    expect(p.locator("#n-material")).to_have_value("")
    p.locator("#n-material").fill("演示输入")
    m=update("#applyRules")
    assert m["datumInfo"]["origin"]==[-10,-11,-12] and m["notes"]["material"]=="演示输入"
    assert m["paper"]=="A2" and "detail" in m["views"] and "aligned" in m["views"]
    p.locator('[data-tab=dims]').click()
    p.locator("#dimSearch").fill("腰形槽长")
    p.locator("#dimList button").first.click()
    uid=p.locator("#dimList button").first.get_attribute("data-dim")
    pg=p.locator("#dimView option").last.get_attribute("value")
    p.locator("#dimView").select_option(pg)
    p.locator("#dimMove").fill("3")
    m=update("#dimApply")
    assert any(d["id"]==uid and d["offset"] and d["view"]==pg for d in m["plan"])
    p.screenshot(path=str(art/"dimensions.png"))
    p.locator("#dimHide").check()
    assert any(d["id"]==uid for d in update("#dimApply")["hiddenDims"])
    p.locator('[data-tab=qa]').click()
    p.locator("#checkList details button").first.click()
    p.screenshot(path=str(art/"quality.png"))
    p.locator("#checkList button[data-dim='"+uid+"']").first.click()
    p.locator("#jumpEdit").click()
    expect(p.locator('#dimHide')).to_be_checked()
    p.locator('[data-tab=rules]').click()
    assert not update("#automatic")["hiddenDims"]
    p.locator("#export").click()
    expect(p.locator(".receipt")).to_be_visible(timeout=30000)
    public=ROOT/"out/public-step-20261222/sources/FTC10-B.step"
    if public.is_file():
        p.locator("#close").click()
        with p.expect_response("**/api/preview",timeout=240000) as preview:
            p.locator("#file").set_input_files(public)
        assert preview.value.ok
        ready(p)
        p.locator('[data-tab=rules]').click()
        p.locator("#engPanel details summary").click()
        with p.expect_response("**/api/pmi",timeout=120000) as pm:
            p.locator("#loadPmi").click()
        assert pm.value.ok
        rows=pm.value.json()["rows"]
        assert any(r["kind"]=="Flatness" and r["value"]==.2 for r in rows)
        assert any(r["kind"]=="Size_Diameter" and r["value"]==6 and r["tolerance"]==[.15,.15] for r in rows)
        expect(p.locator("#pmiResults .pmi")).to_have_count(len(rows))
        expect(p.locator("#n-form")).to_have_value("")
        expect(p.locator("#n-tolerance")).to_have_value("")
        p.screenshot(path=str(art/"pmi.png"))
        print("Read",len(rows),"XCAF STEP attributes for review only")
    triple=ROOT/"out/compound-checked/stair-slot.step"
    if triple.exists():
        if p.locator("#modal").is_visible():
            p.locator("#close").click()
        p.locator("#file").set_input_files(triple)
        expect(p.locator("#modelTitle")).to_contain_text("stair-slot",timeout=120000)
        ready(p)
        p.locator('[data-tab=tree]').click()
        entry=p.locator("#engPanel details").filter(has_text="复合结构").first
        entry.locator("summary").click()
        expect(entry).to_contain_text("台阶槽")
        expect(entry.locator("button")).to_have_count(2)
        for i,level in enumerate(("5 mm","9 mm")):
            b=entry.locator("button").nth(i)
            expect(b).to_contain_text(level)
            b.click()
            expect(p.locator("#featureFocus")).to_contain_text(b.get_attribute("data-target"))
            expect(p.locator("#paper text.eng-focus").first).to_be_visible()
        p.screenshot(path=str(art/"compound.png"))
    assert not errors,errors
    print("STEP upload, feature tree, linked SVG, section choice, export OK")


with sync_playwright() as api:
    shells=list((Path.home()/"AppData/Local/ms-playwright").glob("chromium_headless_shell-*/**/chrome-headless-shell.exe"))
    browser=api.chromium.launch(headless=True,executable_path=str(max(shells)) if shells else None,
                               args=["--enable-unsafe-swiftshader","--disable-extensions"])
    page=browser.new_page(viewport=dict(width=1540,height=950))
    try:
        exercise(page)
    except Exception:
        page.screenshot(path=str(art/"failed.png"))
        print(page.locator("body").inner_text()[:450])
        raise
    finally:
        browser.close()
