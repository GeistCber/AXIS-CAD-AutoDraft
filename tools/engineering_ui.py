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
    p.goto(URL)
    ready(p)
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
    p.locator("#paperChoice").select_option("A2")
    p.locator("#projectionChoice").select_option("first")
    p.locator("#datumChoice").select_option("custom")
    for j in range(3):
        p.locator(".xyz").nth(j).fill(str(-10-j))
    p.locator("#engPanel details summary").click()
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
    p.locator('[data-tab=rules]').click()
    assert not update("#automatic")["hiddenDims"]
    p.locator("#export").click()
    expect(p.locator(".receipt")).to_be_visible(timeout=30000)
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
