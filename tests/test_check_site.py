import importlib.util
from datetime import date, timedelta
from pathlib import Path

from shaucha.astro import TithiEngine
from shaucha.builder import build_tithi_timeline
from shaucha.config import Location
from shaucha.export import render_listen

from .fakes import FixedSun, MeeusEphemeris

spec = importlib.util.spec_from_file_location("check_site", Path(__file__).resolve().parent.parent / "scripts" / "check_site.py")
check_site = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_site)

TODAY = date(2026, 12, 9)


def page(tmp_path, start, days):
    tl = build_tithi_timeline(start=start, days=days, location=Location(), engine=TithiEngine(MeeusEphemeris()), sun=FixedSun())
    return render_listen(tl, Location(), tmp_path / "listen.html").read_text(encoding="utf-8")


def test_the_weekly_window_passes(tmp_path):
    html = page(tmp_path, TODAY - timedelta(days=14), 135)                 # exactly what the workflow builds
    assert check_site.check(html, TODAY) == []


def test_stale_or_short_data_is_rejected(tmp_path):
    stale = page(tmp_path, TODAY - timedelta(days=200), 135)               # ends ~65 days before today + 100 needed
    assert any("ends" in p for p in check_site.check(stale, TODAY))
    short = page(tmp_path, TODAY - timedelta(days=14), 60)
    assert any("ends" in p for p in check_site.check(short, TODAY))
    late = page(tmp_path, TODAY - timedelta(days=2), 135)                  # does not reach back 10 days
    assert any("starts" in p for p in check_site.check(late, TODAY))


def test_broken_pages_are_rejected():
    assert check_site.check("<html>nothing here</html>", TODAY)
    assert check_site.check('const DATA = {"tithis": []};\nconst $ = 1;', TODAY) == ["the page contains no tithis"]
    gap = ('const DATA = {"tithis": [{"n": 1, "s": "2026-11-01 00:00:00", "e": "2026-11-02 00:00:00"},'
           '{"n": 2, "s": "2026-11-02 05:00:00", "e": "2027-06-01 00:00:00"}]};\nconst $ = 1;')
    assert any("gaps" in p for p in check_site.check(gap, TODAY))
    skip = gap.replace('"n": 2', '"n": 5').replace("05:00:00", "00:00:00")
    assert any("consecutive" in p for p in check_site.check(skip, TODAY))
