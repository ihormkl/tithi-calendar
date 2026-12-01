"""Solver tests on a stand-in ephemeris (run anywhere). Real-ephemeris checks: test_real_ephemeris.py."""

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from shaucha.astro import TithiEngine, wrap180
from shaucha.config import Location
from shaucha.sun import pair_sun_events
from shaucha.timeutil import dt_to_jd

from .fakes import MeeusEphemeris

ENGINE = TithiEngine(MeeusEphemeris())
START = dt_to_jd(datetime(2026, 10, 26, 6, 20, tzinfo=ZoneInfo("Europe/Warsaw")))


def test_wrap180():
    assert wrap180(190) == -170 and wrap180(-190) == 170 and wrap180(0) == 0


def test_boundary_roundtrip():
    span = ENGINE.tithi_bounds(START)
    assert span.start_jd < START < span.end_jd
    start_angle = (span.number - 1) * 12.0
    assert abs(wrap180(ENGINE.elongation(span.start_jd) - start_angle)) < 1e-5
    assert abs(wrap180(ENGINE.elongation(span.end_jd) - span.number * 12.0)) < 1e-5


def test_consecutive_tithis_tile_the_timeline_and_cycle_through_30():
    jd, spans = START, []
    for _ in range(31):
        span = ENGINE.tithi_bounds(jd + 0.01 if spans else jd)
        spans.append(span)
        jd = span.end_jd
    for a, b in zip(spans, spans[1:]):
        assert abs(a.end_jd - b.start_jd) < 1e-6            # no gaps / overlaps
        assert b.number == a.number % 30 + 1               # 29 -> 30 -> 1 wraps correctly
    for s in spans:
        hours = (s.end_jd - s.start_jd) * 24
        assert 18.0 < hours < 27.5                          # real tithis last ~19-26 h
    month = spans[30].start_jd - spans[0].start_jd          # 30 tithis = 1 synodic month
    assert 29.0 < month < 30.0


def test_wrap_tithi_30_to_1():
    # find a moment inside tithi 30 and check its end is the new moon (elongation 0/360)
    jd = START
    while ENGINE.tithi_at(jd) != 30:
        jd += 0.5
    span = ENGINE.tithi_bounds(jd)
    assert span.number == 30
    assert abs(wrap180(ENGINE.elongation(span.end_jd))) < 1e-5


def test_matches_reference_csv_within_model_error():
    # Reference: the project's own hygiene_calendar.csv, tithi 16 started 2026-10-26 05:11:48 Warsaw.
    # The stand-in ephemeris is only good to ~30 min, so this checks plausibility, not precision.
    span = ENGINE.tithi_bounds(START)
    assert span.number == 16
    ref = dt_to_jd(datetime(2026, 10, 26, 5, 11, 48, tzinfo=ZoneInfo("Europe/Warsaw")))
    assert abs(span.start_jd - ref) < 1.0 / 24            # within one hour


def test_pair_sun_events():
    tz = ZoneInfo("Asia/Tokyo")
    d = date(2026, 6, 1)
    raw = [
        (datetime(2026, 5, 31, 19, 0, tzinfo=timezone.utc).astimezone(tz), True),   # 04:00 JST on d (UTC prev day!)
        (datetime(2026, 6, 1, 10, 0, tzinfo=timezone.utc).astimezone(tz), False),
        (datetime(2026, 6, 1, 19, 0, tzinfo=timezone.utc).astimezone(tz), True),    # d+1 sunrise, no sunset after
    ]
    out = pair_sun_events(raw, d, d)
    assert list(out) == [d] and out[d].sunset is not None and out[d].sunrise.hour == 4
    out2 = pair_sun_events(raw, d, d.replace(day=2))
    assert out2[d.replace(day=2)].sunset is None
