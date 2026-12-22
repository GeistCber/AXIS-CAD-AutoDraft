"""Check the release gallery completely offline, including its real drawing links."""
import argparse
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import url2pathname

from playwright.sync_api import expect, sync_playwright


def target(url, root):
    link = urlsplit(url)
    assert link.scheme == 'file' and not link.netloc, url
    file = Path(url2pathname(link.path)).resolve()
    assert file.is_relative_to(root) and file.is_file() and file.stat().st_size, file
    return file


def test(root, shot=None):
    errors = []
    with sync_playwright() as api:
        shells = list((Path.home() / 'AppData/Local/ms-playwright').glob(
            'chromium_headless_shell-*/**/chrome-headless-shell.exe'))
        browser = api.chromium.launch(headless=True, executable_path=str(max(shells)) if shells else None)
        page = browser.new_page(viewport={'width': 1500, 'height': 1024})
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('requestfailed', lambda req: errors.append(req.url))
        page.goto((root / '验证总览.html').as_uri())
        expect(page.locator('#stats strong')).to_have_text(['90 / 91', '2170', '90', '145 / 145', '2496', '12'])
        parts = page.locator('#cases button')
        views = page.locator('#views button')
        expect(parts).to_have_count(12)
        expect(views).to_have_count(7)
        expect(page.locator('#cases [aria-pressed=true]')).to_have_attribute('data-key', 'gt-small')
        page.wait_for_function('document.querySelector("#screen").naturalWidth>0')
        if shot and not shot.exists():
            page.screenshot(path=str(shot), full_page=True)
        links = {}
        pictures = set()
        for i in range(parts.count()):
            b = parts.nth(i)
            b.click()
            key = b.get_attribute('data-key')
            expect(b).to_have_attribute('aria-pressed', 'true')
            for j in range(views.count()):
                view = views.nth(j)
                view.click()
                expect(view).to_have_attribute('aria-pressed', 'true')
                page.locator('#screen').evaluate('img=>img.decode()')
                photo = target(page.locator('#picture').evaluate('e=>e.href'), root)
                assert photo.parent.name == key and photo.stem == view.get_attribute('data-key'), photo
                assert photo == target(page.locator('#screen').evaluate('e=>e.src'), root)
                pictures.add(photo)
            for href in page.locator('a[href]').evaluate_all('aa=>aa.map(a=>a.href)'):
                if not href.startswith('http://127.0.0.1:18573/'):
                    target(href, root)
            for ext in ('pdf', 'dwg'):
                path = target(page.locator('#'+ext).evaluate('e=>e.href'), root)
                assert path.parent.name == key and path.suffix == '.'+ext
                with path.open('rb') as f:
                    assert f.read(4) == {'pdf': b'%PDF', 'dwg': b'AC10'}[ext], path
            links[key] = page.locator('#compare').evaluate('e=>e.href')
        assert len(pictures) == 84 and len(links) == 12
        for width in (390, 820, 1366):
            page.set_viewport_size(dict(width=width, height=880))
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
        page.locator('#compare').click()
        for code, url in reversed(list(links.items())):
            if page.url != url:
                page.goto(url)
            expect(page.locator('#case')).to_have_value(code)
            page.wait_for_function('document.images.length===2 && Array.from(document.images).every(i=>i.complete && i.naturalWidth>0)')
        page.goto((root / '实操手册.html').as_uri())
        expect(page.locator('#course details')).to_have_count(20)
        page.locator('#ax-expand').click()
        expect(page.locator('#course details[open]')).to_have_count(20)
        page.locator('#ax-fold').click()
        expect(page.locator('#course details[open]')).to_have_count(0)
        for href in page.locator('a[href]').evaluate_all('aa=>aa.map(a=>a.href)'):
            if href.startswith('file:'):
                if urlsplit(href).path.endswith('/'):
                    assert Path(url2pathname(urlsplit(href).path)).is_dir(), href
                else:
                    target(href, root)
        assert not errors, errors
        browser.close()
        print('12 cases, 84 screenshots, 24 PDF/DWG links, 12 side-by-side comparisons, 3 viewport widths OK.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path, default=Path.cwd(), nargs='?')
    parser.add_argument('--shot', type=Path)
    args = parser.parse_args()
    assert __debug__
    test(args.root.resolve(), args.shot)
