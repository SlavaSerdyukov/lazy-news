"""Optional Chromium checks on both loopback entry points with fiction only."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from playwright.sync_api import sync_playwright
from tests.test_operations import running
from tests.test_reader import fixture


def contrast(page):
    ratios = page.evaluate("""() => {
      function luminance(rgb) {
        const [r,g,b] = rgb.match(/[0-9]+/g).map(n => n/255)
          .map(v => v <= .04045 ? v/12.92 : ((v+.055)/1.055)**2.4)
        return .2126*r + .7152*g + .0722*b + .05
      }
      return [...document.querySelectorAll('strong,select,button,h1,aside,p,small,time,span,figcaption,a,footer')]
        .map(el => {
          let bg = el
          while (getComputedStyle(bg).backgroundColor === 'rgba(0, 0, 0, 0)') bg = bg.parentElement
          const ratio = luminance(getComputedStyle(el).color) / luminance(getComputedStyle(bg).backgroundColor)
          return Math.max(ratio, 1/ratio)
        })
    }""")
    assert min(ratios) >= 4.5, ratios


def check(page, base):
    page.set_default_timeout(5000)
    page.goto(base)
    page.locator("article").first.wait_for()
    theme = page.get_by_role("combobox")
    color = lambda: page.evaluate("getComputedStyle(document.body).backgroundColor")
    light = color()
    contrast(page)
    assert theme.get_attribute("aria-label") == "Тема"
    assert theme.input_value() == "system"
    page.keyboard.press("Tab")
    assert theme.evaluate("e => e.matches(':focus-visible') && getComputedStyle(e).outlineWidth === '3px'")
    page.emulate_media(color_scheme="dark")
    page.wait_for_selector('html[data-theme="dark"]')
    dark = color()
    contrast(page)
    assert dark != light
    theme.select_option("light")
    assert color() == light
    page.get_by_text("EN", exact=True).click()
    assert theme.get_attribute("aria-label") == "Theme"
    assert theme.input_value() == "light"
    page.emulate_media(color_scheme="light")
    theme.select_option("dark")
    page.reload()
    page.locator("article").first.wait_for()
    assert color() == dark and theme.input_value() == "dark"
    assert page.evaluate("({...localStorage})") == {"lazy-news-theme": "dark"}
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.locator("header").evaluate("h => h.offsetHeight < 90")
    page.emulate_media(media="print")
    assert not theme.is_visible() and color() == "rgb(255, 255, 255)"
    page.emulate_media(media="screen")
    theme.select_option("system")
    assert color() == light and page.evaluate("localStorage.length") == 0
    page.add_init_script("Object.defineProperty(window,'localStorage',{get(){throw Error('blocked')}})")
    page.reload()
    theme.select_option("dark")
    assert color() == dark
    page.locator("article a").first.wait_for()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
        path = Path(folder) / "fixture.sqlite3"
        fixture(path)
        browser = pw.chromium.launch(executable_path=os.getenv("CHROME"))
        with running(path, "--rehearsal-db") as pilot, subprocess.Popen(
                [sys.executable, "app.py", "--port", "0"], stdout=subprocess.PIPE, text=True) as demo:
            try:
                for url in (demo.stdout.readline().strip(), pilot):
                    for width in (375, 1280):
                        page = browser.new_page(viewport=dict(width=width, height=812), color_scheme="light")
                        check(page, url)
                        page.close()
            finally:
                demo.terminate()
        browser.close()
