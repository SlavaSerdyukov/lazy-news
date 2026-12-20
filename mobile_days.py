"""Optional Chromium smoke using the actual disposable rehearsal launcher."""
from datetime import date, timedelta
import os
import re
import signal
import subprocess

from playwright.sync_api import sync_playwright


def check(page, base):
    page.set_default_timeout(5000)
    page.goto(base)
    page.locator("article img").wait_for()
    today = page.locator("section > time").inner_text().split()[-1]
    earlier = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
    source = page.locator("article nav a").first
    original = source.get_attribute("href")
    theme = page.locator("#theme")
    theme.select_option("dark")
    page.get_by_role("button", name="Вчера").press("Enter")
    page.get_by_text("Вымысел · " + earlier, exact=True).wait_for()
    assert source.get_attribute("href") != original
    assert not page.locator("figure img, figure a").count()
    page.get_by_text("EN", exact=True).click()
    page.get_by_text("Fiction · " + earlier, exact=True).wait_for()
    assert theme.input_value() == "dark"
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    current = page.get_by_role("button", name="Today", exact=True)
    prior = page.get_by_role("button", name="Yesterday", exact=True)
    current.click()
    page.locator("article img").wait_for()
    assert source.get_attribute("href") == original
    # Deliver the prior response only after returning to Today.
    pending = []
    page.route("**/api/yesterday", lambda route: pending.append(route), times=1)
    with page.expect_request("**/api/yesterday"):
        prior.click()
    current.click()
    page.get_by_text("Fiction · " + today, exact=True).wait_for()
    with page.expect_response("**/api/yesterday"):
        pending[0].continue_()
    page.wait_for_load_state("networkidle")
    assert page.locator("article img").is_visible()
    assert current.get_attribute("aria-pressed") == "true"
    page.route("**/api/pilot", lambda route: route.fulfill(status=503))
    page.reload()
    page.get_by_text("Выпуск недоступен").wait_for()
    assert not page.locator("article").count()
    page.get_by_role("button", name="Вчера").click()
    page.get_by_text("Вымысел · " + earlier, exact=True).wait_for()
    page.get_by_role("button", name="Сегодня").click()
    page.get_by_text("Выпуск недоступен").wait_for()
    assert not page.locator("article").count()


if __name__ == "__main__":
    with sync_playwright() as pw, subprocess.Popen(
            ["sh", "reader.sh", "rehearse", "--port", "0"], stdout=subprocess.PIPE, text=True) as proc:
        try:
            base = next(line.strip() for line in proc.stdout if re.fullmatch(r"http://127\.0\.0\.1:\d+/", line.strip()))
            browser = pw.chromium.launch(executable_path=os.getenv("CHROME"))
            for width in (320, 375):
                page = browser.new_page(viewport=dict(width=width, height=812), is_mobile=True)
                check(page, base)
                page.close()
            browser.close()
        finally:
            proc.send_signal(signal.SIGINT)
