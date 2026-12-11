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


def open_page(tmp_path, voices=None, now=NOW, no_speech=False, extra=""):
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
    page.goto(f.as_uri() + (f"?now={quote(now)}" if now else "?x=1") + extra)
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
    for voices, lang, word in (([PL_VOICE, RU_VOICE], "ru-RU", "російською"), ([PL_VOICE], "pl-PL", "польською")):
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


# ---------------------------------------------------------------------------------------------------------
# Russian and Polish packs: used (for everything, not only the phrase) when only such a voice is installed
# ---------------------------------------------------------------------------------------------------------

def say(page, pack, n, s, e, kind="past"):
    return page.evaluate("([pack, n, s, e, k]) => LANGS[pack].sentence(n, s, e, k)", [pack, n, s, e, kind])


def test_russian_phrase_and_forms(tmp_path):
    pw, browser, page, _ = open_page(tmp_path, [RU_VOICE])
    try:
        assert say(page, "ru", 20, p(5, 11, 12, 5, 11), p(6, 12, 12, 2, 32), "now") == (
            "Сегодня двадцатый титхи. Начался в пятницу, одиннадцатого декабря, в пять часов одиннадцать минут. "
            "Закончится в субботу, двенадцатого декабря, в два часа тридцать две минуты.")
        a = p(2, 2, 3, 8, 0)
        assert say(page, "ru", 21, a, a, "past").startswith("Двадцать первый титхи. Начался во вторник, второго марта, в восемь часов ровно. Закончился во вторник")
        assert say(page, "ru", 22, a, a, "future").startswith("Двадцать второй титхи. Начнётся ")
        ords = ["первый", "второй", "третий", "четвёртый", "пятый", "шестой", "седьмой", "восьмой", "девятый", "десятый", "одиннадцатый",
                "двенадцатый", "тринадцатый", "четырнадцатый", "пятнадцатый", "шестнадцатый", "семнадцатый", "восемнадцатый",
                "девятнадцатый", "двадцатый", "двадцать первый", "двадцать второй", "двадцать третий", "двадцать четвёртый",
                "двадцать пятый", "двадцать шестой", "двадцать седьмой", "двадцать восьмой", "двадцать девятый", "тридцатый"]
        for n, word in enumerate(ords, 1):
            assert say(page, "ru", n, a, a).startswith(word.capitalize() + " титхи."), n
        minutes = {0: "ровно", 1: "одна минута", 2: "две минуты", 4: "четыре минуты", 5: "пять минут", 11: "одиннадцать минут",
                   12: "двенадцать минут", 14: "четырнадцать минут", 20: "двадцать минут", 21: "двадцать одна минута",
                   22: "двадцать две минуты", 31: "тридцать одна минута", 41: "сорок одна минута", 44: "сорок четыре минуты",
                   59: "пятьдесят девять минут"}
        for m, word in minutes.items():
            assert f"в пять часов {word}." in say(page, "ru", 5, p(1, 1, 1, 5, m), p(1, 1, 1, 5, m)), m
        hours = {0: "в ноль часов", 1: "в час", 2: "в два часа", 4: "в четыре часа", 5: "в пять часов", 11: "в одиннадцать часов",
                 12: "в двенадцать часов", 14: "в четырнадцать часов", 20: "в двадцать часов", 21: "в двадцать один час",
                 22: "в двадцать два часа", 23: "в двадцать три часа"}
        for h, word in hours.items():
            assert f"{word} ровно." in say(page, "ru", 5, p(1, 1, 1, h, 0), p(1, 1, 1, h, 0)), h
        days = {1: "первого", 2: "второго", 3: "третьего", 4: "четвёртого", 7: "седьмого", 8: "восьмого", 20: "двадцатого",
                21: "двадцать первого", 22: "двадцать второго", 23: "двадцать третьего", 30: "тридцатого", 31: "тридцать первого"}
        for d, word in days.items():
            assert f", {word} января," in say(page, "ru", 5, p(1, d, 1, 5, 0), p(1, d, 1, 5, 0)), d
        months = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"]
        for i, word in enumerate(months, 1):
            assert f", первого {word}," in say(page, "ru", 5, p(1, 1, i, 5, 0), p(1, 1, i, 5, 0)), word
        weekdays = ["в воскресенье", "в понедельник", "во вторник", "в среду", "в четверг", "в пятницу", "в субботу"]
        for wd, word in enumerate(weekdays):
            assert f"Начался {word}," in say(page, "ru", 5, p(wd, 1, 1, 5, 0), p(wd, 1, 1, 5, 0)), word
    finally:
        browser.close(); pw.stop()


def test_polish_phrase_and_forms(tmp_path):
    pw, browser, page, _ = open_page(tmp_path, [PL_VOICE])
    try:
        assert say(page, "pl", 20, p(5, 11, 12, 5, 11), p(6, 12, 12, 2, 32), "now") == (
            "Dzisiaj jest dwudziesty tithi. Rozpoczął się w piątek, jedenastego grudnia, o piątej jedenaście. "
            "Zakończy się w sobotę, dwunastego grudnia, o drugiej trzydzieści dwa.")
        a = p(2, 2, 3, 8, 0)
        assert say(page, "pl", 21, a, a, "past").startswith("Dwudziesty pierwszy tithi. Rozpoczął się we wtorek, drugiego marca, o ósmej równo. Zakończył się we wtorek")
        assert say(page, "pl", 22, a, a, "future").startswith("Dwudziesty drugi tithi. Rozpocznie się ")
        ords = ["pierwszy", "drugi", "trzeci", "czwarty", "piąty", "szósty", "siódmy", "ósmy", "dziewiąty", "dziesiąty", "jedenasty",
                "dwunasty", "trzynasty", "czternasty", "piętnasty", "szesnasty", "siedemnasty", "osiemnasty", "dziewiętnasty",
                "dwudziesty", "dwudziesty pierwszy", "dwudziesty drugi", "dwudziesty trzeci", "dwudziesty czwarty", "dwudziesty piąty",
                "dwudziesty szósty", "dwudziesty siódmy", "dwudziesty ósmy", "dwudziesty dziewiąty", "trzydziesty"]
        for n, word in enumerate(ords, 1):
            assert say(page, "pl", n, a, a).startswith(word.capitalize() + " tithi."), n
        minutes = {0: "równo", 1: "zero jeden", 2: "zero dwa", 9: "zero dziewięć", 10: "dziesięć", 11: "jedenaście", 19: "dziewiętnaście",
                   20: "dwadzieścia", 21: "dwadzieścia jeden", 32: "trzydzieści dwa", 45: "czterdzieści pięć", 59: "pięćdziesiąt dziewięć"}
        for m, word in minutes.items():
            assert f"o piątej {word}." in say(page, "pl", 5, p(1, 1, 1, 5, m), p(1, 1, 1, 5, m)), m
        hours = {1: "o pierwszej", 2: "o drugiej", 3: "o trzeciej", 11: "o jedenastej", 12: "o dwunastej", 20: "o dwudziestej",
                 21: "o dwudziestej pierwszej", 22: "o dwudziestej drugiej", 23: "o dwudziestej trzeciej"}
        for h, word in hours.items():
            assert f"{word} równo." in say(page, "pl", 5, p(1, 1, 1, h, 0), p(1, 1, 1, h, 0)), h
        assert ", o północy." in say(page, "pl", 5, p(1, 1, 1, 0, 0), p(1, 1, 1, 0, 0))
        assert "o godzinie zero dziesięć." in say(page, "pl", 5, p(1, 1, 1, 0, 10), p(1, 1, 1, 0, 10))
        days = {1: "pierwszego", 2: "drugiego", 3: "trzeciego", 7: "siódmego", 8: "ósmego", 20: "dwudziestego",
                21: "dwudziestego pierwszego", 22: "dwudziestego drugiego", 23: "dwudziestego trzeciego", 30: "trzydziestego",
                31: "trzydziestego pierwszego"}
        for d, word in days.items():
            assert f", {word} stycznia," in say(page, "pl", 5, p(1, d, 1, 5, 0), p(1, d, 1, 5, 0)), d
        months = ["stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca", "sierpnia", "września", "października", "listopada", "grudnia"]
        for i, word in enumerate(months, 1):
            assert f", pierwszego {word}," in say(page, "pl", 5, p(1, 1, i, 5, 0), p(1, 1, i, 5, 0)), word
        weekdays = ["w niedzielę", "w poniedziałek", "we wtorek", "w środę", "w czwartek", "w piątek", "w sobotę"]
        for wd, word in enumerate(weekdays):
            assert f"Rozpoczął się {word}," in say(page, "pl", 5, p(wd, 1, 1, 5, 0), p(wd, 1, 1, 5, 0)), word
    finally:
        browser.close(); pw.stop()


def test_fallback_voice_switches_the_whole_page(tmp_path):
    cases = [
        ([RU_VOICE], "ru", "ru-RU", "▶ Слушать", "Следующий ▶", "Сегодня ", "Уже закончился"),
        ([PL_VOICE], "pl", "pl-PL", "▶ Słuchaj", "Następny ▶", "Dzisiaj jest ", "Już się zakończył"),
        ([PL_VOICE, RU_VOICE], "ru", "ru-RU", "▶ Слушать", "Следующий ▶", "Сегодня ", None),          # ru is preferred over pl
        ([RU_VOICE, UK_VOICE], "uk", "uk-UA", "▶ Слухати", "Наступний ▶", "Сьогодні ", None),         # a Ukrainian voice always wins
    ]
    for voices, code, locale, play, nxt, head, past in cases:
        pw, browser, page, errors = open_page(tmp_path, voices)
        try:
            page.click("#play")
            assert page.evaluate("document.documentElement.lang") == code
            assert page.inner_text("#play") == play and page.inner_text("#next") == nxt
            said = spoken(page)
            assert len(said) == 1 and said[0]["lang"] == locale and said[0]["text"].startswith(head), (code, said)
            assert page.inner_text("#spoken") == said[0]["text"]                         # what is shown is what is said
            assert page.locator("#status").is_visible() == (code != "uk")
            if code != "uk":
                assert "Українського голосу немає" in page.inner_text("#status")           # helper message stays Ukrainian
            page.click("#next")                                                         # navigation keeps speaking the fallback language
            assert spoken(page)[-1]["lang"] == locale and not spoken(page)[-1]["text"].startswith(head)
            if past:
                page.evaluate("idx = 0; render()")
                assert page.inner_text("#badge") == past
            assert errors == []
        finally:
            browser.close(); pw.stop()


def test_forced_language_ignores_other_voices(tmp_path):
    pw, browser, page, _ = open_page(tmp_path, [UK_VOICE, PL_VOICE], extra="&lang=pl")
    try:
        page.click("#play")
        said = spoken(page)[0]
        assert said["lang"] == "pl-PL" and said["voice"] == "Zosia" and said["text"].startswith("Dzisiaj jest ")
        assert page.locator("#status").is_hidden()
    finally:
        browser.close(); pw.stop()
    pw, browser, page, _ = open_page(tmp_path, [UK_VOICE], extra="&lang=ru")                 # forced, but no Russian voice
    try:
        assert "немає голосу" in page.inner_text("#status")
    finally:
        browser.close(); pw.stop()


def test_late_arriving_voice_switches_language(tmp_path):
    """iOS may list voices after the page opened; the page must adapt without a reload."""
    pw, browser, page, _ = open_page(tmp_path, [])
    try:
        assert page.inner_text("#play") == "▶ Слухати"
        page.evaluate("window.speechSynthesis.getVoices = () => [{ name: 'Milena', lang: 'ru-RU' }]; loadVoices()")
        assert page.inner_text("#play") == "▶ Слушать" and "російською" in page.inner_text("#status")
        page.evaluate("window.speechSynthesis.getVoices = () => [{ name: 'Lesya', lang: 'uk-UA' }, { name: 'Milena', lang: 'ru-RU' }]; loadVoices()")
        assert page.inner_text("#play") == "▶ Слухати" and page.locator("#status").is_hidden()
    finally:
        browser.close(); pw.stop()
