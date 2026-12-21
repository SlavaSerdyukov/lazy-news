"""Optional touch browser smoke against the actual loopback pilot service."""
import os
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

from lazy_news import intake
from tests.test_operations import running
from tests.test_reader import fixture
from tools.theme_smoke import contrast


def fallback(page, source):
    label = ("Иллюстрация · не фото события" if page.locator("html").get_attribute("lang") == "ru"
             else "Illustration · not a news photograph")
    assert page.locator("figcaption").inner_text() == label
    assert page.locator("figure .orbit[aria-hidden=true]").is_visible()
    assert not page.locator("figure a, figure img, figure b").count()
    assert page.locator("article a").first.get_attribute("href") == source
    for theme in ("light", "dark"):
        page.locator("#theme").select_option(theme)
        contrast(page)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def webb_preview(page, lang):
    # Render a detached fictional card only. Never change the signed reader mode.
    from unittest.mock import patch
    from tests.test_webb import CLOCK, fiction
    with patch("lazy_news.intake.now", return_value=CLOCK):
        row = fiction()
    item = {k: row[k] for k in ("ru", "en", "author", "credit", "published", "license", "status")}
    item.update(source=row["url"], verified=row["reviewed"][:10], event=row["story"]["event"], assisted=False)
    result = page.evaluate("""item => {
      const article = card(item, false)
      for (const change of [{image:{}}, {credit:'ESA'}, {source:item.source+'?x'}, {status:'reported'}]) {
        let denied = false
        try { card({...item, ...change}, false) } catch { denied = true }
        if (!denied) throw Error('unexpected Webb scope')
      }
      return [article.querySelector('strong').textContent, article.querySelector('p').textContent,
              article.querySelector('figcaption').textContent, article.querySelectorAll('figure a, img').length,
              ...Array.from(article.querySelectorAll('nav a'), a => a.href)]
    }""", item)
    caption = "Иллюстрация · не фото события" if lang == "ru" else "Illustration · not a news photograph"
    assert result == ["ESA/Webb", row[lang], caption, 0, row["url"], row["license"]]


def smoke(page, path, base):
    page.set_default_timeout(9500)
    outside = []
    page.on("request", lambda req: outside.append(req.url) if not req.url.startswith(base + "/") else None)
    page.goto(base)
    page.get_by_text("Выпуск недоступен").wait_for()
    assert page.locator("article").count() == 0
    row = fixture(path)
    page.get_by_text(row["ru"]).wait_for()
    fallback(page, row["url"])
    webb_preview(page, "ru")
    # Exercise all three fixed motifs using the same fictional card.
    assert page.evaluate("""() => {
      const item = snapshot.cards[0]
      return [{}, {event:'example-story'}, {metric:'prices'}].map(fields => {
        const el = card({...item, ...fields}, true).querySelector('figure div')
        return el.className
      })
    }""") == ["orbit", "terrain", "exchange"]
    page.get_by_text("С помощью ИИ", exact=False).wait_for()
    page.get_by_text("EN", exact=True).tap()
    page.get_by_text(row["en"]).wait_for()
    fallback(page, row["url"])
    webb_preview(page, "en")
    page.get_by_text("Fiction ·", exact=False).wait_for()
    page.get_by_text("Limited sources", exact=False).wait_for()
    page.get_by_text("Abridged and translated · AI-assisted").wait_for()
    page.get_by_text("Fictional Desk · Example Writer").wait_for()
    assert page.locator("article time").inner_text().endswith(row["published"])
    assert page.locator("a").first.get_attribute("href") == row["url"]
    assert page.locator("a").last.get_attribute("href") == row["license"]
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not page.locator("img").count()
    page.screenshot(path="mobile.png")

    from lazy_news import assets
    native = os.getenv("TEST_JPEG") == "1"
    if native:
        from tests.test_jpeg import jpeg, declaration
        raw = jpeg(240, 120)
        review = declaration(row, raw)
    else:
        from tests.test_assets import metadata, png
        raw, review = png(), metadata(row)
    with intake.database(path) as db:
        digest = assets.approve(db, 1, review, raw)
    page.get_by_text("Fictional Desk / Example Artist", exact=True).wait_for()
    page.get_by_text("JPEG → PNG · half size" if native else "PNG · uncropped", exact=False).wait_for()
    image = page.locator("figure img")
    assert not page.locator("figure div").count()
    assert "Illustration" not in page.locator("figcaption").inner_text()
    assert image.get_attribute("alt") == "Synthetic blue gradient"
    assert image.get_attribute("src") == "/media/" + digest
    assert image.evaluate("i => i.naturalWidth === 120 && i.naturalHeight === 60")
    assert page.locator("figcaption a").first.get_attribute("href") == "https://fixture.invalid/images/demo0001a/"
    assert page.locator("figcaption a").last.get_attribute("href") == row["license"]
    page.get_by_text("RU", exact=True).tap()
    page.get_by_text("Fictional Desk / Example Artist", exact=True).wait_for()
    assert image.get_attribute("alt") == "Тестовый синий градиент"
    page.get_by_text("JPEG → PNG · уменьшено вдвое · без обрезки" if native else "PNG · без обрезки", exact=False).wait_for()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path="mobile.png")
    def mismatched_image(route):
        data = route.fetch().json()
        data["cards"][0]["image"]["page"] = "https://fixture.invalid/images/demo0002a/"
        route.fulfill(json=data)

    requested = []
    page.on("request", lambda req: requested.append(req.url) if "/media/" in req.url else None)
    page.route("**/api/pilot", mismatched_image)
    page.reload()
    page.get_by_text("Иллюстрация · не фото события").wait_for()
    assert not requested
    assert not page.locator("figure a").count()
    page.unroute("**/api/pilot", mismatched_image)
    page.get_by_text("Fictional Desk / Example Artist", exact=True).wait_for()
    with intake.database(path) as db:
        assets.revoke(db, digest)
    page.get_by_text("Иллюстрация · не фото события").wait_for()
    fallback(page, row["url"])
    page.get_by_text("EN", exact=True).tap()
    fallback(page, row["url"])
    page.get_by_text("RU", exact=True).tap()
    assert page.get_by_text(row["ru"]).is_visible()

    def injected(route):
        data = route.fetch().json()
        data["cards"][0]["ru"] = '<img src="https://example.invalid/" onerror="alert(1)">'
        route.fulfill(json=data)

    page.route("**/api/pilot", injected)
    page.reload()
    page.get_by_text('<img src=', exact=False).wait_for()
    assert not page.locator("img").count()
    page.unroute("**/api/pilot", injected)

    def unsafe(route):
        data = route.fetch().json()
        data["cards"][0]["source"] = "javascript:alert(1)"
        route.fulfill(json=data)

    page.route("**/api/pilot", unsafe)
    page.reload()
    page.get_by_text("Выпуск недоступен").wait_for()
    assert not page.locator("a").count()
    page.unroute("**/api/pilot", unsafe)
    page.get_by_text(row["ru"]).wait_for()
    with intake.database(path) as db:
        db.execute("UPDATE edition SET at_utc='2000-01-01 00:00:00'")
    page.get_by_text("Выпуск недоступен").wait_for()
    assert not page.locator("article").count()
    with intake.database(path) as db:
        intake.select(db, 1, [1])
    page.get_by_text(row["ru"]).wait_for()
    with intake.database(path) as db:
        intake.decide(db, 1, "revoke")
    page.get_by_text("Выпуск недоступен").wait_for()
    assert not page.locator("article").count()
    assert not outside


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROME"))
        page = browser.new_page(viewport=dict(width=375, height=812), is_mobile=True, has_touch=True)
        path = Path(folder) / "test.sqlite3"
        with running(path, "--rehearsal-db") as url:
            smoke(page, path, url.rstrip("/"))
        browser.close()
