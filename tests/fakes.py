"""Test doubles. MeeusEphemeris uses the low-precision Astronomical Almanac formulas
(~0.3 deg for the Moon, i.e. tithi times are good to roughly 30 min): enough to
exercise solver/builder logic without Swiss Ephemeris files. It is NOT used in production."""

from __future__ import annotations

import math
from datetime import date, datetime, time, timedelta

from shaucha.astro import Positions
from shaucha.config import Location
from shaucha.sun import SunEvents


def _sin(deg: float) -> float:
    return math.sin(math.radians(deg))


class MeeusEphemeris:
    name = "meeus-lowprec"

    @staticmethod
    def _sun(jd: float) -> float:
        d = jd - 2451545.0
        g = 357.528 + 0.9856003 * d
        return (280.460 + 0.9856474 * d + 1.915 * _sin(g) + 0.020 * _sin(2 * g)) % 360

    @staticmethod
    def _moon(jd: float) -> float:
        t = (jd - 2451545.0) / 36525.0
        return (
            218.32 + 481267.881 * t
            + 6.29 * _sin(135.0 + 477198.87 * t)
            - 1.27 * _sin(259.3 - 413335.36 * t)
            + 0.66 * _sin(235.7 + 890534.22 * t)
            + 0.21 * _sin(269.9 + 954397.74 * t)
            - 0.19 * _sin(357.5 + 35999.05 * t)
            - 0.11 * _sin(186.5 + 966404.03 * t)
        ) % 360

    def positions(self, jd: float) -> Positions:
        h = 1e-3
        def speed(f):
            return ((f(jd + h) - f(jd - h) + 540) % 360 - 180) / (2 * h)
        return Positions(self._sun(jd), speed(self._sun), self._moon(jd), speed(self._moon))


class FixedSun:
    """Sunrise 06:20, sunset 16:20 local, every day. Enough for builder logic tests."""

    def events(self, start: date, end: date, location: Location) -> dict[date, SunEvents]:
        out, d = {}, start
        while d <= end:
            rise = datetime.combine(d, time(6, 20), tzinfo=location.tz)
            out[d] = SunEvents(rise, rise + timedelta(hours=10))
            d += timedelta(days=1)
        return out
