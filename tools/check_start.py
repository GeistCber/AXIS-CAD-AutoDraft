"""Check a clean local installation using the real launcher and a disposable browser."""
import argparse
import json
from pathlib import Path
import subprocess
import time
from urllib.request import build_opener, ProxyHandler
from urllib.error import URLError
from playwright.sync_api import sync_playwright,expect


def exercise(root):
    url="http://127.0.0.1:18573/"
    http=build_opener(ProxyHandler({}))
    def health():
        try:
            with http.open(url+"api/health",timeout=2) as response:
                return json.load(response)
        except URLError:
            return None
    assert not health(),"Existing workbench on port 18573 must be left intact"
    exe=root/"bin/Release/Axis.Start.exe"
    child=subprocess.Popen([str(exe),"--headless"],cwd=root,creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        for _ in range(80):
            time.sleep(.25)
            assert child.poll() is None,"The workbench stopped during startup"
            status=health()
            if status:
                break
        assert status and Path(status["root"]).resolve()==root
        subprocess.run([str(root/"Start.cmd"),"--headless"],cwd=root,check=True,timeout=22,creationflags=subprocess.CREATE_NO_WINDOW)
        with sync_playwright() as api:
            shells=list((Path.home()/"AppData/Local/ms-playwright").glob("chromium_headless_shell-*/**/chrome-headless-shell.exe"))
            browser=api.chromium.launch(headless=True,executable_path=str(max(shells)) if shells else None,
                                        args=["--enable-unsafe-swiftshader"])
            page=browser.new_page(viewport=dict(width=1560,height=960))
            errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.goto(url)
            expect(page.locator("#paper svg")).to_be_visible(timeout=120000)
            expect(page.locator("#samples")).to_have_value("ax")
            expect(page.locator("#export")).to_be_enabled()
            expect(page.locator("#count")).to_contain_text("30")
            assert page.locator("#mesh").evaluate("c=>c.width>0 && c.getContext('webgl2')!==null")
            page.locator('[data-tab=guide]').click()
            expect(page.locator("#engPanel")).to_contain_text("工程出图练习")
            assert not errors,errors
            browser.close()
            print("Clean home, AX-160, 30 native definitions, live WebGL, teaching and launcher reuse OK.")
    finally:
        if child.poll() is None:
            # This process was created above. The service monitors its launcher.
            child.terminate()
            child.wait(timeout=10)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    exercise(parser.parse_args().root.resolve())
