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
    assert 'delivery-voice' in page.locator('video').get_attribute('src')
    def decoded_audio():
        return page.locator('video').evaluate('v=>[v.muted, v.volume, v.webkitAudioDecodedByteCount]')
    starts=[]
    pcm=[]
    for button in page.locator('[data-start]').all():
        s=float(button.get_attribute('data-start'))
        button.click()
        page.wait_for_function("""s=>{const v=document.querySelector('video');
           return !v.seeking&&!v.paused&&v.readyState>=2&&v.currentTime>s+.1&&v.currentTime<s+3}""",arg=s)
        assert 'on'in(button.get_attribute('class')or'')
        starts.append(s)
        audio=decoded_audio()
        assert audio[0] is False and audio[1]>0 and audio[2]>0,audio
        pcm.append(audio[2])
    page.locator('video').evaluate('v=>v.currentTime=v.duration-1')
    page.wait_for_function('document.querySelector("video").ended')
    page.set_viewport_size({'width':390,'height':844})
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    assert len(starts)==6 and not errors and all(x<y for x,y in zip(pcm,pcm[1:]))
    page.goto((base/'coverage.html').resolve().as_uri())
    for w,h in [(390,844),(1280,720),(1366,768)]:
        page.set_viewport_size(dict(width=w,height=h))
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        assert page.locator('tbody tr').count()==7
        if w>1000:
            assert page.locator('tbody tr').last.evaluate('e=>e.getBoundingClientRect().bottom<=innerHeight')
        page.screenshot(path=base/f'coverage-{w}.png')
    for href in page.locator('a[href]').evaluate_all('a=>a.map(t=>t.href)'):
        assert Path(url2pathname(urlsplit(href).path)).is_file(),href
    page.locator('#tabs button',has_text='待核').click()
    assert page.locator('tbody tr').count()==80
    page.select_option('#part','gt-small')
    assert page.locator('tbody tr').count()==71
    page.fill('#q','共存区间')
    assert page.locator('tbody tr').count()==3
    expected=page.locator('tbody a').first.get_attribute('href').split('/')[-1]
    page.locator('tbody a').first.click()
    page.wait_for_function("u=>document.getElementById('info')?.textContent.includes(u)",arg=expected)
    page.locator('#evidence summary').click()
    assert expected in page.inner_text('#info') and '共存区间' in page.inner_text('#info')
    page.goto((base/'coverage.html').resolve().as_uri())
    page.locator('#tabs button',has_text='原生尺寸').click()
    page.select_option('#part','')
    assert page.locator('tbody tr').count()==134
    page.fill('#q','DBE6EF5971')
    assert page.locator('tbody tr').count()==1
    assert '35.491' in page.locator('tbody').inner_text()
    page.locator('tbody a').first.click()
    page.wait_for_function('document.getElementById("info")?.textContent.includes("DBE6EF5971")')
    assert page.input_value('#page1')=='6'
    page.goto((base.parent/'gt-private-final'/'作品演示.mp4').resolve().as_uri())
    page.wait_for_selector('video')
    page.locator('video').evaluate("v=>v.play()")
    page.wait_for_function('document.querySelector("video").currentTime>.55')
    second=decoded_audio()
    assert not second[0] and second[1]>0 and second[2]>0 and not errors,second
    (base/'edge-voice-playback.json').write_text(json.dumps(dict(info=info,starts=starts,errors=errors,ended=True,audioBytes=pcm,privateAudio=second)),encoding='utf8')
    print('Edge H.264',info,starts,'ended')
    browser.close()
