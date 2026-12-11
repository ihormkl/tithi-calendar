"""web/listen_template.html: Ukrainian phrases, speech and navigation. Needs Playwright + a browser (skipped otherwise).
The browser's speechSynthesis is replaced by a recorder, so nothing is actually spoken."""

import json
from datetime import date
from urllib.parse import quote

import pytest

pytest.importorskip("playwright")

from shaucha.astro import TithiEngine  # noqa: E402
from shaucha.builder import build_tithi_timeline  # noqa: E402
from shaucha.config import Location  # noqa: E402
from shaucha.export import render_listen  # noqa: E402

from .fakes import FixedSun, MeeusEphemeris  # noqa: E402

LOC = Location()
NOW = "2026-12-09 14:07:00"
UK_VOICE = {"name": "Lesya", "lang": "uk-UA"}
RU_VOICE = {"name": "Milena", "lang": "ru-RU"}
PL_VOICE = {"name": "Zosia", "lang": "pl-PL"}


def make_page(tmp_path):
    tl = build_tithi_timeline(start=date(2026, 10, 26), days=75, location=LOC,
                              engine=TithiEngine(MeeusEphemeris()), sun=FixedSun())
    return render_listen(tl, LOC, tmp_path / "listen.html")


def fake_speech(voices):
    return f"""(() => {{
      window.__spoken = []; window.__cancels = 0; const voices = {json.dumps(voices)};
      window.SpeechSynthesisUtterance = function (t) {{ this.text = t; this.lang = ""; this.voice = null; this.rate = 1; }};
      Object.defineProperty(window, "speechSynthesis", {{ configurable: true, value: {{ speaking: false, pending: false,
        getVoices: () => voices, cancel() {{ window.__cancels++; }},
        speak(u) {{ window.__spoken.push({{ text: u.text, lang: u.lang, voice: u.voice && u.voice.name, rate: u.rate }}); }} }} }});
    }})();"""


def open_page(tmp_path, voices=None, now=NOW, no_speech=False):
    from playwright.sync_api import sync_playwright

    f = make_page(tmp_path)
    pw = sync_playwright().start()
    try:
        browser = pw.chromium.launch()
    except Exception as exc:
        pw.stop()
        pytest.skip(f"no Playwright browser: {exc}")
    page = browser.new_page(viewport={"width": 375, "height": 667})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    if no_speech:
        page.add_init_script("Object.defineProperty(window, 'speechSynthesis', { value: undefined, configurable: true });")
    elif voices is not None:
        page.add_init_script(fake_speech(voices))
    page.goto(f.as_uri() + (f"?now={quote(now)}" if now else ""))
    page.wait_for_selector("#num")
    return pw, browser, page, errors


def spoken(page):
    return [u for u in page.evaluate("window.__spoken") if u["text"]]       # ignore the silent warm-up utterance


def sentence(page, n, s, e, kind="past"):
    return page.evaluate("([n, s, e, k]) => UK.sentence(n, s, e, k)", [n, s, e, kind])


def p(wd, day, month, hour, minute):
    return {"wd": wd, "day": day, "month": month, "hour": hour, "minute": minute}


def test_requested_example_phrase(tmp_path):
    pw, browser, page, errors = open_page(tmp_path, [UK_VOICE])
    try:
        got = sentence(page, 20, p(5, 11, 12, 5, 11), p(6, 12, 12, 2, 32), "now")        # Fri 11 Dec 05:11 -> Sat 12 Dec 02:32
        assert got == ("Сьогодні двадцятий тітхі. Почався у п'ятницю, одинадцятого грудня, о п'ятій годині одинадцять хвилин. "
                       "Закінчиться у суботу, дванадцятого грудня, о другій годині тридцять дві хвилини.")
        assert errors == []
    finally:
        browser.close(); pw.stop()


def test_tenses_and_prefix(tmp_path):
    pw, browser, page, _ = open_page(tmp_path, [UK_VOICE])
    try:
        a, b = p(1, 2, 3, 8, 0), p(2, 3, 3, 9, 1)
        assert sentence(page, 21, a, b, "past").startswith("Двадцять перший тітхі. Почався у понеділок, другого березня, о восьмій годині рівно. Закінчився у вівторок")
        assert sentence(page, 22, a, b, "future").startswith("Двадцять другий тітхі. Почнеться ")
        assert " Закінчиться " in sentence(page, 22, a, b, "future")
        assert sentence(page, 30, a, b, "now").startswith("Сьогодні тридцятий тітхі.")
    finally:
        browser.close(); pw.stop()


def test_all_ordinals_1_to_30(tmp_path):
    expected = ["перший", "другий", "третій", "четвертий", "п'ятий", "шостий", "сьомий", "восьмий", "дев'ятий", "десятий",
                "одинадцятий", "дванадцятий", "тринадцятий", "чотирнадцятий", "п'ятнадцятий", "шістнадцятий", "сімнадцятий",
                "вісімнадцятий", "дев'ятнадцятий", "двадцятий", "двадцять перший", "двадцять другий", "двадцять третій",
                "двадцять четвертий", "двадцять п'ятий", "двадцять шостий", "двадцять сьомий", "двадцять восьмий",
                "двадцять дев'ятий", "тридцятий"]
    pw, browser, page, _ = open_page(tmp_path, [UK_VOICE])
    try:
        a = p(1, 1, 1, 1, 1)
        for n, word in enumerate(expected, 1):
            assert sentence(page, n, a, a, "past").startswith(word.capitalize() + " тітхі."), n
    finally:
        browser.close(); pw.stop()


def test_minutes_hours_days_months_weekdays(tmp_path):
    minutes = {0: "рівно", 1: "одна хвилина", 2: "дві хвилини", 4: "чотири хвилини", 5: "п'ять хвилин", 11: "одинадцять хвилин",
               12: "дванадцять хвилин", 14: "чотирнадцять хвилин", 20: "двадцять хвилин", 21: "двадцять одна хвилина",
               22: "двадцять дві хвилини", 25: "двадцять п'ять хвилин", 31: "тридцять одна хвилина", 40: "сорок хвилин",
               41: "сорок одна хвилина", 44: "сорок чотири хвилини", 50: "п'ятдесят хвилин", 59: "п'ятдесят дев'ять хвилин"}
    hours = {0: "о нульовій", 1: "о першій", 2: "о другій", 3: "о третій", 5: "о п'ятій", 11: "об одинадцятій", 12: "о дванадцятій",
             20: "о двадцятій", 21: "о двадцять першій", 23: "о двадцять третій"}
    days = {1: "першого", 2: "другого", 3: "третього", 10: "десятого", 20: "двадцятого", 21: "двадцять першого",
            22: "двадцять другого", 23: "двадцять третього", 30: "тридцятого", 31: "тридцять першого"}
    months = ["січня", "лютого", "березня", "квітня", "травня", "червня", "липня", "серпня", "вересня", "жовтня", "листопада", "грудня"]
    weekdays = ["неділю", "понеділок", "вівторок", "середу", "четвер", "п'ятницю", "суботу"]     # JS getUTCDay order
    pw, browser, page, _ = open_page(tmp_path, [UK_VOICE])
    try:
        for m, word in minutes.items():
            assert f"о п'ятій годині {word}." in sentence(page, 5, p(1, 1, 1, 5, m), p(1, 1, 1, 5, m), "past"), m
        for h, word in hours.items():
            assert f"{word} годині рівно." in sentence(page, 5, p(1, 1, 1, h, 0), p(1, 1, 1, h, 0), "past"), h
        for d, word in days.items():
            assert f", {word} січня," in sentence(page, 5, p(1, d, 1, 5, 0), p(1, d, 1, 5, 0), "past"), d
        for i, word in enumerate(months, 1):
            assert f", першого {word}," in sentence(page, 5, p(1, 1, i, 5, 0), p(1, 1, i, 5, 0), "past"), word
        for wd, word in enumerate(weekdays):
            assert f"Почався у {word}," in sentence(page, 5, p(wd, 1, 1, 5, 0), p(wd, 1, 1, 5, 0), "past"), word
    finally:
        browser.close(); pw.stop()


def test_play_speaks_current_tithi_with_ukrainian_voice(tmp_path):
    pw, browser, page, errors = open_page(tmp_path, [PL_VOICE, UK_VOICE, RU_VOICE])
    try:
        page.click("#play")
        said = spoken(page)
        assert len(said) == 1 and said[0]["voice"] == "Lesya" and said[0]["lang"] == "uk-UA" and said[0]["rate"] == 0.9
        n = int(page.inner_text("#num"))
        assert said[0]["text"].startswith("Сьогодні ") and " тітхі. Почався у " in said[0]["text"]
        assert page.inner_text("#badge").startswith("Сьогодні")
        assert page.locator("#status").is_hidden() and page.locator("#today").is_hidden()
        assert 1 <= n <= 30 and errors == []
    finally:
        browser.close(); pw.stop()


def test_next_and_previous_speak_immediately_and_wrap_30_to_1(tmp_path):
    pw, browser, page, _ = open_page(tmp_path, [UK_VOICE])
    try:
        n0 = int(page.inner_text("#num"))
        page.click("#next")
        assert int(page.inner_text("#num")) == n0 % 30 + 1
        first = spoken(page)[-1]["text"]
        assert not first.startswith("Сьогодні") and " Почнеться " in first and first.endswith(".")
        assert page.locator("#today").is_visible()
        page.click("#prev"); page.click("#prev")
        assert int(page.inner_text("#num")) == (n0 - 2) % 30 + 1                   # +1 -1 -1 = one step back (1 -> 30 wraps)
        assert " Закінчився " in spoken(page)[-1]["text"]
        assert len(spoken(page)) == 3                                           # one utterance per tap, nothing else
        # wrap-around: jump to a tithi 30 and press next -> 1
        page.evaluate("idx = T.findIndex((t, i) => t.n === 30 && i > 0 && i < T.length - 1); render()")
        page.click("#next")
        assert page.inner_text("#num") == "1"
        page.click("#today")
        assert page.inner_text("#badge").startswith("Сьогодні") and page.locator("#today").is_hidden()
        assert spoken(page)[-1]["text"].startswith("Сьогодні ")
    finally:
        browser.close(); pw.stop()


def test_edges_of_the_data_are_spoken(tmp_path):
    pw, browser, page, _ = open_page(tmp_path, [UK_VOICE])
    try:
        page.evaluate("idx = T.length - 1; render()")
        page.click("#next")
        assert "Далі даних немає" in spoken(page)[-1]["text"] and page.inner_text("#num") == str(page.evaluate("T[T.length - 1].n"))
        page.evaluate("idx = 0; render()")
        page.click("#prev")
        assert "Раніше даних немає" in spoken(page)[-1]["text"]
    finally:
        browser.close(); pw.stop()


def test_voice_fallback_order_and_warnings(tmp_path):
    for voices, lang, word in (([PL_VOICE, RU_VOICE], "ru-RU", "російський"), ([PL_VOICE], "pl-PL", "польський")):
        pw, browser, page, _ = open_page(tmp_path, voices)
        try:
            page.click("#play")
            assert spoken(page)[0]["lang"] == lang
            assert word in page.inner_text("#status") and page.locator("#status").is_visible()
            assert "Українського голосу немає" in page.inner_text("#status")
        finally:
            browser.close(); pw.stop()
    pw, browser, page, _ = open_page(tmp_path, [{"name": "English", "lang": "en-US"}])      # only unrelated voices
    try:
        page.click("#play")
        assert page.inner_text("#status") == "Озвучення недоступне на цьому пристрої. Тут немає жодного голосу."
    finally:
        browser.close(); pw.stop()


def test_empty_voice_list_still_speaks_and_missing_api_is_reported(tmp_path):
    pw, browser, page, _ = open_page(tmp_path, [])                    # iOS may report no voices at first
    try:
        page.click("#play")
        assert spoken(page)[0]["lang"] == "uk-UA" and page.locator("#status").is_hidden()
    finally:
        browser.close(); pw.stop()
    pw, browser, page, errors = open_page(tmp_path, no_speech=True)
    try:
        page.click("#play"); page.click("#next")
        assert page.locator("#status").is_visible() and "недоступне" in page.inner_text("#status") and errors == []
    finally:
        browser.close(); pw.stop()


def test_follows_the_clock_silently_at_the_boundary(tmp_path):
    pw, browser, page, _ = open_page(tmp_path, [UK_VOICE])
    try:
        end = page.evaluate("T[currentIndex()].e")
        pin = page.evaluate(f"new Date(({end} - 1.5/86400) * 86400000).toISOString().slice(0, 19).replace('T', ' ')")
        page.goto(page.url.split("?")[0] + f"?now={quote(pin)}")
        page.wait_for_selector("#num")
        before = int(page.inner_text("#num"))
        page.wait_for_function(f"document.getElementById('num').textContent !== '{before}'", timeout=4000)
        assert int(page.inner_text("#num")) == before % 30 + 1
        assert spoken(page) == [] and page.inner_text("#badge").startswith("Сьогодні")
    finally:
        browser.close(); pw.stop()


def test_outside_the_data_range_is_reported(tmp_path):
    pw, browser, page, _ = open_page(tmp_path, [UK_VOICE], now="2030-01-01 12:00:00")
    try:
        assert "поза межами даних" in page.inner_text("#status") and page.locator("#today").is_hidden()
        assert page.inner_text("#badge") == "Вже закінчився"                       # shows the last tithi, as a past one
        page.click("#play")
        assert " Закінчився " in spoken(page)[0]["text"] and not spoken(page)[0]["text"].startswith("Сьогодні")
    finally:
        browser.close(); pw.stop()
