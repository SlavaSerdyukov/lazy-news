"""Optional browser test against running app."""
import os
from playwright.sync_api import sync_playwright

base = 'http://127.0.0.1:8080'
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv('CHROME'))
    page = browser.new_page(viewport=dict(width=375, height=812), is_mobile=True, has_touch=True)
    page.goto(base)
    page.get_by_text("На этом всё").wait_for()
    assert page.locator("figcaption").all_inner_texts() == ["Иллюстрация · не фото события"] * 3
    page.screenshot(path="mobile.png")
    page.get_by_text('EN', exact=True).tap()
    page.get_by_text('End of briefing').wait_for()
    assert page.locator("figcaption").all_inner_texts() == ["Illustration · not a news photograph"] * 3
    assert page.locator('article').count() == 3
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    page.locator('article a').first.tap()
    page.get_by_text('FICTION', exact=False).wait_for()
    page.go_back()
    page.get_by_text('RU', exact=True).tap()
    page.get_by_text('На этом всё').wait_for()
    payload = '<img src=x onerror=alert(1)>'
    def inject(route):
        data = route.fetch().json()
        data['events'][0]['summary'] = payload
        route.fulfill(json=data)
    page.route('**/api/day*', inject)
    page.get_by_text('EN', exact=True).tap()
    page.get_by_text(payload).wait_for()
    assert not page.locator('img').count()
    browser.close()
