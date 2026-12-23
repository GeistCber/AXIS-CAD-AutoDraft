"""Smoke-test the local front page with native H.264 support in a fresh Edge profile."""
from playwright.sync_api import sync_playwright
from pathlib import Path
import json
from urllib.parse import urlsplit
from urllib.request import url2pathname
base=Path('out/acceptance')
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='msedge',headless=True,args=['--disable-gpu','--disable-background-networking'])
    page=browser.new_page(viewport={'width':1366,'height':768})
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.set_default_timeout(9000)
    page.goto(Path('本轮验收.html').resolve().as_uri())
    page.wait_for_function("document.querySelector('video').readyState>=1")
    info=page.locator('video').evaluate("v=>[v.videoWidth,v.videoHeight,v.duration]")
    assert info[:2]==[1920,1080] and abs(info[2]-1843/24)<.01
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    page.screenshot(path=base/'showcase.png')
    for href in page.locator('a[href]').evaluate_all('a=>a.map(t=>t.href)'):
        assert Path(url2pathname(urlsplit(href).path)).is_file()
    starts=[]
    for button in page.locator('[data-start]').all():
        s=float(button.get_attribute('data-start'))
        button.click()
        page.wait_for_function("""s=>{const v=document.querySelector('video');
           return !v.seeking&&!v.paused&&v.readyState>=2&&v.currentTime>s+.1&&v.currentTime<s+3}""",arg=s)
        assert 'on'in(button.get_attribute('class')or'')
        starts.append(s)
    page.locator('video').evaluate('v=>v.currentTime=v.duration-1')
    page.wait_for_function('document.querySelector("video").ended')
    page.set_viewport_size({'width':390,'height':844})
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    assert len(starts)==6 and not errors
    (base/'edge-playback.json').write_text(json.dumps(dict(info=info,starts=starts,errors=errors,ended=True)),encoding='utf8')
    print('Edge H.264',info,starts,'ended')
    browser.close()
