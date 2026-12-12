"""Browser tests of web/template.html (the live tithi list). Skipped unless Playwright + a browser exist:

    pip install playwright && playwright install chromium
"""

from datetime import date
from urllib.parse import quote

import pytest

pytest.importorskip("playwright")

from shaucha.astro import TithiEngine  # noqa: E402
from shaucha.builder import build_calendar, build_tithi_timeline  # noqa: E402
from shaucha.config import Location  # noqa: E402
from shaucha.export import render_page  # noqa: E402
from shaucha.rules import get_ruleset  # noqa: E402

from .fakes import FixedSun, MeeusEphemeris  # noqa: E402

LOC = Location()


def page_file(tmp_path):
    engine, hindu = TithiEngine(MeeusEphemeris()), get_ruleset("hindu")
    start, days = date(2026, 10, 26), 75
    df = build_calendar(start=start, days=days, location=LOC, ruleset=hindu, engine=engine, sun=FixedSun())
    tl = build_tithi_timeline(start=start, days=days, location=LOC, engine=engine, sun=FixedSun())
    return render_page([(hindu, df)], tl, LOC, tmp_path / "index.html")


def browser_page(tmp_path):
    from playwright.sync_api import sync_playwright

    pw = sync_playwright().start()
    try:
        browser = pw.chromium.launch()
    except Exception as exc:                       # browsers not installed
        pw.stop()
        pytest.skip(f"no Playwright browser: {exc}")
    return pw, browser, browser.new_page()


def url(path, now=None, hash_="#list"):
    q = f"?now={quote(now)}" if now else ""
    return f"{path.as_uri()}{q}{hash_}"


def test_list_highlights_current_tithi_and_clock_runs(tmp_path):
    f = page_file(tmp_path)
    pw, browser, pg = browser_page(tmp_path)
    try:
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(url(f, "2026-12-09 14:07:00"))
        pg.wait_for_selector("tr.cur")
        assert pg.locator("tr.cur").count() == 1, "exactly one highlighted row"
        assert pg.locator("#tbody tr").count() == 12, "12 rows by default"
        assert pg.locator("tr.cur .nowbadge").count() == 1
        # the highlighted row really contains "now"
        assert pg.evaluate("TITHIS[cur].s <= nowWall() && nowWall() < TITHIS[cur].e")
        before = pg.inner_text("#clock")
        pg.wait_for_timeout(1300)
        assert pg.inner_text("#clock") != before, "clock should tick every second"
        assert "Now (" in pg.evaluate("answerText()")
        assert errors == []
    finally:
        browser.close(); pw.stop()


def test_highlight_moves_by_itself_at_the_boundary(tmp_path):
    f = page_file(tmp_path)
    pw, browser, pg = browser_page(tmp_path)
    try:
        pg.goto(url(f, "2026-12-09 14:07:00"))
        pg.wait_for_selector("tr.cur")
        end = pg.evaluate("TITHIS[cur].e")
        pin = pg.evaluate(f"toStamp({end} - 1.5/86400)")                           # 1.5 s before the tithi ends
        pg.goto(url(f, pin))
        pg.wait_for_selector("tr.cur")
        first = pg.evaluate("cur")
        pg.wait_for_function(f"cur === {first + 1}", timeout=4000)                 # moved without any interaction
        assert pg.locator("tr.cur").count() == 1
        assert pg.evaluate("TITHIS[cur].s <= nowWall()")
    finally:
        browser.close(); pw.stop()


def test_outside_range_and_show_all_and_routing(tmp_path):
    f = page_file(tmp_path)
    pw, browser, pg = browser_page(tmp_path)
    try:
        pg.goto(url(f, "2030-01-01 12:00:00"))
        pg.wait_for_selector("#nowbody")
        assert "outside the calculated range" in pg.inner_text("#nowbody")
        assert pg.locator("tr.cur").count() == 0
        pg.goto(url(f, "2026-12-09 14:07:00"))
        pg.wait_for_selector("tr.cur")
        pg.click("#showall")
        assert pg.locator("#tbody tr").count() == pg.evaluate("TITHIS.length"), "show all lists every tithi"
        pg.goto(url(f, hash_=""))                                                  # default view is the calendar
        pg.wait_for_selector(".cell")
        assert pg.locator("#view-list").is_hidden(), "calendar is the default view"
        pg.click("#views button[data-v=list]")
        pg.wait_for_function("!document.getElementById('view-list').hidden")      # hashchange is asynchronous
        assert pg.locator("#view-cal").is_hidden()
    finally:
        browser.close(); pw.stop()


def test_list_has_no_when_column_and_marks_the_full_moon(tmp_path):
    f = page_file(tmp_path)
    pw, browser, pg = browser_page(tmp_path)
    try:
        # sit just before a Purnima so that its row and the "next full moon" line are on screen
        pg.goto(url(f, "2026-12-09 14:07:00"))
        pg.wait_for_selector("tr.cur")
        headers = pg.locator("thead th").all_inner_texts()
        assert "When" not in headers and headers[:3] == ["Tithi", "Begins", "Ends"], headers
        assert pg.locator("td.when").count() == 0
        pg.click("#showall")
        purnimas = pg.evaluate("TITHIS.filter(t => t.tithi_number === 15).length")
        assert pg.locator(".fmtag").count() == purnimas >= 2
        row = pg.locator("tr", has=pg.locator(".fmtag")).first
        assert "full moon peak" in row.inner_text()
        nxt = pg.evaluate("FULL.find(f => f.t > nowWall()).stamp")
        assert "Next full moon (peak)" in pg.inner_text("#nowbody")
        assert nxt[11:16] in pg.inner_text("#nowbody")                            # its time is shown
        assert "(in " in pg.locator("#nowbody .now-next div").last.inner_text()    # with a live countdown
    finally:
        browser.close(); pw.stop()


def test_calendar_shows_full_moon_peak_in_cell_strip_and_panel(tmp_path):
    f = page_file(tmp_path)
    pw, browser, pg = browser_page(tmp_path)
    try:
        pg.goto(url(f, hash_=""))
        pg.wait_for_selector(".cell")
        stamp = pg.evaluate("FULL[1].stamp")                                       # a full moon well inside the data
        date_, hhmm = stamp[:10], stamp[11:16]
        pg.evaluate(f"mi = months.indexOf('{date_[:7]}'); renderGrid()")
        cell = pg.locator(f'.cell[data-date="{date_}"]')
        assert cell.locator(".peak").count() == 1 and cell.locator(".pt").inner_text() == hhmm
        assert f"full moon at {hhmm}" in cell.get_attribute("aria-label")
        assert pg.locator(".cell .peak").count() == pg.evaluate(f"FULL.filter(f => f.date.startsWith('{date_[:7]}')).length")
        assert pg.locator(".strip .fm").count() >= 1                                # the peak is also marked on the tithi bar
        cell.click()
        assert "Full moon (peak)" in pg.inner_text("#sheet") and hhmm in pg.inner_text("#sheet")
        other = pg.locator(".cell:not(:has(.peak))").first                          # a day without a peak has no such row
        other.click()
        assert "Full moon (peak)" not in pg.inner_text("#sheet")
    finally:
        browser.close(); pw.stop()
