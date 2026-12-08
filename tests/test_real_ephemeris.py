"""Needs the real libraries (pyswisseph; skyfield + de421.bsp for the optional sun test).
Skipped automatically when they are unavailable."""

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

swe = pytest.importorskip("swisseph")

from shaucha.astro import SwissEphemeris, TithiEngine, wrap180  # noqa: E402
from shaucha.timeutil import dt_to_jd, jd_to_dt  # noqa: E402

WARSAW = ZoneInfo("Europe/Warsaw")
ENGINE = TithiEngine(SwissEphemeris())


def _utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


def test_backend_is_known_and_covers_our_window():
    eph = SwissEphemeris()
    for year in (1900, 2000, 2026, 2050):
        assert eph.backend_in_use(dt_to_jd(_utc(year, 6, 1))) in {"SWIEPH", "MOSEPH", "JPLEPH"}


def test_known_new_and_full_moon():
    # New moon 2000-01-06 ~18:14 UTC, full moon 2000-01-21 ~04:40 UTC
    assert abs(wrap180(ENGINE.elongation(dt_to_jd(_utc(2000, 1, 6, 18, 14))))) < 0.15
    assert abs(wrap180(ENGINE.elongation(dt_to_jd(_utc(2000, 1, 21, 4, 40))) - 180)) < 0.15


def test_regression_against_project_csv():
    # Values from the project's hygiene_calendar.csv (Warsaw local time), tolerance 60 s.
    expected = {
        16: ("2026-10-26 05:11:48", "2026-10-27 02:32:08"),
        17: ("2026-10-27 02:32:08", "2026-10-27 23:37:22"),
        18: ("2026-10-27 23:37:22", "2026-10-28 20:37:14"),
    }
    jd = dt_to_jd(datetime(2026, 10, 26, 12, 0, tzinfo=WARSAW))
    for _ in range(3):
        span = ENGINE.tithi_bounds(jd)
        start, end = (datetime.strptime(s, "%Y-%m-%d %H:%M:%S").replace(tzinfo=WARSAW) for s in expected[span.number])
        assert abs((jd_to_dt(span.start_jd, WARSAW) - start).total_seconds()) < 60
        assert abs((jd_to_dt(span.end_jd, WARSAW) - end).total_seconds()) < 60
        jd = span.end_jd + 0.01


def test_skyfield_kernel_matches_coverage_constants():
    """What coverage.py promises: de421 works on both edges of covered_range(), and fails before its start.
    (Only public Skyfield behaviour is used. The end side is deliberately checked one-way only: Skyfield did
    not raise 5 days past our end date on the maintainer's machine, so the guard in coverage.py is the
    protection there, and it is conservative.)"""
    pytest.importorskip("skyfield")
    from shaucha.coverage import covered_range
    from skyfield.api import Loader
    from skyfield.errors import EphemerisRangeError

    if not Path("data/de421.bsp").exists():
        pytest.skip("data/de421.bsp not downloaded yet (run main.py once)")
    loader = Loader("data")
    ts, earth = loader.timescale(), loader("de421.bsp")["earth"]
    first, last = covered_range()
    for d in (first, last):                                   # edges of the range we claim are covered
        position = earth.at(ts.utc(d.year, d.month, d.day, 12)).position.au
        assert all(abs(c) < 2 for c in position)              # finite and plausible (earth is ~1 au from the Sun)
    before = first - timedelta(days=5)
    with pytest.raises(EphemerisRangeError):
        earth.at(ts.utc(before.year, before.month, before.day, 12))


def test_warsaw_sunrise_matches_project_csv():
    pytest.importorskip("skyfield")
    from shaucha.config import Location
    from shaucha.sun import SkyfieldSun

    if not Path("data/de421.bsp").exists():
        pytest.skip("data/de421.bsp not downloaded yet")
    ev = SkyfieldSun("data").events(date(2026, 10, 26), date(2026, 10, 26), Location())[date(2026, 10, 26)]
    ref = datetime(2026, 10, 26, 6, 20, 22, tzinfo=WARSAW)   # from the CSV
    assert abs((ev.sunrise - ref).total_seconds()) < 90
