from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from shaucha.coverage import EphemerisRangeError, covered_range, ensure_covered
from shaucha.perf import TimingRegistry, timed
from shaucha.timeutil import dt_to_jd, jd_to_dt
from shaucha.tithi import paksha, tithi_in_paksha, tithi_name


def test_jd_roundtrip_is_second_exact():
    tz = ZoneInfo("Europe/Warsaw")
    dt = datetime(2026, 10, 26, 6, 20, 22, tzinfo=tz)
    assert jd_to_dt(dt_to_jd(dt), tz) == dt


def test_jd_of_j2000():
    assert abs(dt_to_jd(datetime(2000, 1, 1, 12, tzinfo=timezone.utc)) - 2451545.0) < 1e-9


def test_tithi_names():
    assert tithi_name(1) == "Shukla Pratipada"
    assert tithi_name(15) == "Purnima"
    assert tithi_name(16) == "Krishna Pratipada"
    assert tithi_name(30) == "Amavasya"
    assert paksha(15) == "Shukla" and paksha(16) == "Krishna"
    assert tithi_in_paksha(28) == 13


def test_tithi_out_of_range():
    with pytest.raises(ValueError):
        tithi_name(31)


def test_coverage_window():
    first, last = covered_range()
    assert first == date(1899, 7, 30) and last == date(2053, 10, 7)
    ensure_covered(date(2026, 1, 1), date(2027, 1, 1))
    with pytest.raises(EphemerisRangeError):
        ensure_covered(date(1890, 1, 1), date(1890, 2, 1))
    with pytest.raises(EphemerisRangeError):
        ensure_covered(date(2053, 10, 1), date(2053, 10, 20))


def test_timing_registry_aggregates():
    reg = TimingRegistry()
    for _ in range(3):
        with timed("a", reg):
            pass
    with timed("b", reg):
        pass
    assert dict(reg.rows())["a"].count == 3
    assert "stage" in reg.report()
