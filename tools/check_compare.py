"""Validate the packaged comparison via Chromium file:// with no HTTP server."""
import argparse
from pathlib import Path
from playwright.sync_api import sync_playwright, expect


def test(folder):
    with sync_playwright() as api:
        shells=list((Path.home()/"AppData/Local/ms-playwright").glob("chromium_headless_shell-*/**/chrome-headless-shell.exe"))
        browser=api.chromium.launch(headless=True,executable_path=str(max(shells)) if shells else None)
        page=browser.new_page(viewport={"width":1560,"height":1060})
        errors=[]
        page.on("pageerror",lambda e: errors.append(str(e)))
        page.on("requestfailed",lambda req: errors.append(req.url))
        page.goto((folder/"index.html").resolve().as_uri())
        expect(page.locator("#count")).to_have_text("91 / 91")
        expect(page.locator("#case")).to_have_value("REF-slot")
        page.wait_for_function("document.images.length===2 && Array.from(document.images).every(i=>i.complete && i.naturalWidth>0)")
        expect(page.locator("#history tr")).to_have_count(5)
        expect(page.locator("#after select").last).to_have_value("1")
        if not (folder/"inspection.png").exists():
            page.screenshot(path=str(folder/"inspection.png"),full_page=True)
        page.locator("#zoom").fill("225")
        expect(page.locator("#reset")).to_have_text("225%")
        page.locator("#reset").click()
        page.locator("#scope").select_option("1.1")
        expect(page.locator("#count")).to_have_text("88 / 91")
        page.locator("#issue").select_option("真值漏项")
        assert int(page.locator("#count").inner_text().split()[0])>0
        page.locator("#scope").select_option("2.0")
        expect(page.locator("#count")).to_have_text("0 / 91")
        page.locator("#issue").select_option("")
        page.locator("#type").select_option("轴类")
        page.locator("#search").fill("REF-shaft")
        expect(page.locator("#case")).to_have_value("REF-shaft")
        page.locator("#type").select_option("")
        page.locator("#search").fill("gt.step")
        expect(page.locator("#case")).to_have_value("gt")
        page.locator("#after select").last.select_option("2")
        page.wait_for_function("document.images.length===2 && Array.from(document.images).every(i=>i.complete && i.naturalWidth>0)")
        page.locator("#search").fill("FTC08-T")
        expect(page.locator("#after .stage")).to_contain_text("实体")
        assert not [e for e in errors if not str(e).startswith("file:")],errors
        browser.close()
        print("Chromium loaded both SVGs, version, issue, type, search, page and zoom checks passed")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("folder",type=Path,default=Path("out/compare-product"),nargs="?")
    test(parser.parse_args().folder)
