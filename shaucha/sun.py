"""Sunrise / sunset for a date range.

The old code created a skyfield timescale, re-read de421.bsp and searched one *UTC* day
for every candidate date. That was slow (kernel reloaded dozens of times) and wrong for
locations east of ~UTC+4 (sunrise falls on the previous UTC day). Here the kernel is
loaded once, the search runs over local-midnight boundaries, and one ``find_discrete``
call covers the whole range.

Horizon: skyfield's ``sunrise_sunset`` uses -0.8333 deg (upper limb + standard refraction),
the same convention as Drik panchang.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Protocol

from .config import Location
from .perf import timed_fn


@dataclass(frozen=True, slots=True)
class SunEvents:
    sunrise: datetime            # aware, local
    sunset: datetime | None      # aware, local; None if the sun does not set that day


class SunProvider(Protocol):
    def events(self, start: date, end: date, location: Location) -> dict[date, SunEvents]: ...


def pair_sun_events(raw: list[tuple[datetime, bool]], start: date, end: date) -> dict[date, SunEvents]:
    """``raw`` = chronologically sorted (local_datetime, is_sunrise). Each sunrise whose local
    date is within [start, end] is paired with the sunset that directly follows it."""
    out: dict[date, SunEvents] = {}
    for i, (stamp, is_rise) in enumerate(raw):
        if not is_rise or not (start <= stamp.date() <= end):
            continue
        following = raw[i + 1] if i + 1 < len(raw) else None
        sunset = following[0] if following and not following[1] else None
        out[stamp.date()] = SunEvents(stamp, sunset)
    return out


class SkyfieldSun:
    name = "skyfield"
    KERNEL = "de421.bsp"

    def __init__(self, data_dir: Path | str = "data") -> None:
        self._data_dir = Path(data_dir)
        self._ts = None
        self._eph = None

    def _load(self):
        if self._eph is None:
            from skyfield.api import Loader  # lazy: not needed by tests

            loader = Loader(str(self._data_dir))     # downloads the kernel on first use
            self._ts = loader.timescale()
            self._eph = loader(self.KERNEL)
        return self._ts, self._eph

    @timed_fn("sun.skyfield_events")
    def events(self, start: date, end: date, location: Location) -> dict[date, SunEvents]:
        from skyfield import almanac
        from skyfield.api import wgs84

        ts, eph = self._load()
        tz = location.tz

        def local_midnight(d: date):
            return ts.from_datetime(datetime.combine(d, time.min, tzinfo=tz).astimezone(timezone.utc))

        # +2 days so the final day's sunset is always inside the window
        t0, t1 = local_midnight(start), local_midnight(end + timedelta(days=2))
        topos = wgs84.latlon(location.lat, location.lon)
        times, kinds = almanac.find_discrete(t0, t1, almanac.sunrise_sunset(eph, topos))

        stamps = times.utc_datetime()
        if isinstance(stamps, datetime):
            stamps = [stamps]
        raw = [(s.astimezone(tz), bool(k == 1)) for s, k in zip(stamps, kinds)]
        return pair_sun_events(raw, start, end)
