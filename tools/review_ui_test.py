"""Exercise both local review pages without a web server, including linked evidence."""
from playwright.sync_api import sync_playwright
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import url2pathname
import json

base=Path('out/acceptance').resolve()
def wait_images():
    p.wait_for_function("Array.from(document.images).every(i=>i.complete&&i.naturalWidth>0)")
def size():
    return p.evaluate("document.documentElement.scrollWidth")
def sources():
    return p.locator("a[href]").evaluate_all("(a)=>a.map(t=>t.href)")
def verify(href):
    loc=urlsplit(href)
    assert loc.scheme=='file',href
    f=Path(url2pathname(loc.path))
    assert f.is_file() and f.stat().st_size>0,f

def test_screen(w,h):
    p.set_viewport_size(dict(width=w,height=h))
    p.goto((base/'index.html').as_uri())
    p.wait_for_selector("#list button.active")
    wait_images()
    assert '204' in text('#heading') and p.input_value('#page0')=='7' and p.input_value('#page1')=='3'
    assert size()<=w
    p.screenshot(path=base/('gt-'+str(w)+'.png'))
    for s in ('#mark0','#mark1'):
        assert p.is_visible(s)
        info=p.locator(s).evaluate("e=>{const b=e.getBoundingClientRect(),r=e.parentElement.getBoundingClientRect();return [b.x-r.x,b.y-r.y,r.right-b.right,r.bottom-b.bottom]}")
        assert min(info)>-1,info
    assert p.locator('#list button').count()==7
    if w==1280:
        for i in range(7):
            p.locator('#list button').nth(i).click()
            wait_images()
            assert '表列' in text('#status0') and '图面' in text('#status1')
            for k in (0,1):
                assert p.locator('#mark'+str(k)).evaluate("""e=>{const a=e.getBoundingClientRect(),b=e.parentNode.getBoundingClientRect();
                return a.x>=b.x&&a.y>=b.y&&a.right<=b.right&&a.bottom<=b.bottom}""")
        p.locator('#list button').first.click()
        p.locator('#paper1').hover()
        p.mouse.wheel(0,-160)
        p.wait_for_function("document.getElementById('ratio').textContent!=='420%'")
        p.mouse.down()
        p.mouse.move(940,382,steps=4)
        p.mouse.up()
        p.click('#focus')
        assert text('#ratio')=='420%'
    p.click('#evidence summary')
    links.update(sources())
    p.click('#overview')
    assert p.input_value('#page0')==p.input_value('#page1')=='1'
    p.click('#focus')
    p.click('#next')
    assert '204' not in text('#heading')
    p.click('#prev')
    p.click('#sheet')
    assert text('#ratio')=='100%'
    p.click('#in')
    assert text('#ratio')=='130%'
    p.select_option('#filter','全量记录')
    p.fill('#query','D61D3D860E')
    assert p.locator('#list button').count()==1
    p.fill('#query','qq-question')
    assert not p.is_visible('#compare')
    p.click('#gt-small')
    wait_images()
    assert p.locator('#list button').count()==9
    p.screenshot(path=base/('small-'+str(w)+'.png'))
    assert size()<=w and p.locator('#mark1').is_visible() and not p.locator('#mark0').is_visible()
    links.update(sources())
    assert p.locator('#anchor0').is_visible()
    p.select_option('#filter','待核与待排')
    assert p.locator('#list button').count()==71
    p.select_option('#page0','4')
    assert p.input_value('#page0')=='4'
    p.goto((base/'regression.html').as_uri())
    p.wait_for_selector('[data-ix="0"]')
    assert size()<=w and text('#total')=='377 项'
    p.screenshot(path=base/('report-'+str(w)+'.png'))
    p.select_option('#state','blocked')
    assert text('#total')=='27 项'
    assert p.locator('#issue').is_visible()
    p.fill('#issue','F0')
    assert 'F0' in text('#notes')
    p.select_option('#state','timeout')
    assert '65 s' in text('#detail')
    p.click('#clear')
    p.select_option('#risk','desk')
    assert text('#total')=='9 项'
    p.fill('#search','REF-counter')
    assert '重开局部' in text('#detail')
    links.update(sources())
    p.click('#clear')
    p.select_option('#batch','extra')
    assert text('#total')=='23 项'
    p.click('#mobile')
    p.select_option('#screen',str(w))
    p.select_option('#case','skew')
    wait_images()
    assert size()<=w
    p.screenshot(path=base/('shots-'+str(w)+'.png'))
    return dict(width=w,height=h,ok=True)

text=lambda s:p.locator(s).inner_text()
errors=[];links=set();results=[]
with sync_playwright() as pw:
    exe=max((Path.home()/'AppData/Local/ms-playwright').glob('chromium_headless_shell-*/**/chrome-headless-shell.exe'))
    browser=pw.chromium.launch(headless=True,executable_path=str(exe),args=['--disable-gpu'])
    p=browser.new_page()
    p.set_default_timeout(5400)
    p.on("pageerror",lambda ex:errors.append(str(ex)))
    try:
        for w,h in [(1280,720),(1366,768),(1440,900),(1920,1080),(390,844)]:
            results.append(test_screen(w,h));print(w,'ok',flush=True)
        p.goto((base/'regression.html').as_uri())
        for x in json.loads((base/'cases.json').read_bytes()):
            if x['old']:links.add(x['old'])
            folder=base.parent/'public-step-v3.final/cases'/x['name']
            for f in ['test.json']+(['sheet.pdf','decision.json']if x['dims']else[]):
                assert (folder/f).is_file(),folder/f
            if x.get("desk"):
                n=x["desk"]
                for f in ['immediate.png','reopen-detail.png','reopen-native.tsv',x['dwg']]:
                    assert (base.parent/'desktop-r5/out'/n/f).is_file(),(n,f)
        for href in links:verify(href)
        assert not errors,errors
        (base/'offline-ui.json').write_text(json.dumps(dict(results=results,links=len(links),errors=errors)),encoding='utf8')
    except Exception:
        print(errors)
        p.screenshot(path=base/'ui-failed.png')
        raise
    finally:browser.close()
