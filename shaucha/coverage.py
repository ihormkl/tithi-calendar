"""Ephemeris time-range guard (README #2).

Skyfield's de421.bsp only covers JD 2414864.5 .. 2471184.5, i.e. 1899-07-29 .. 2053-10-09.
Outside that range skyfield raises a low-level error deep in the call stack; we fail early
with a clear message instead. (Swiss Ephemeris falls back to Moshier, which spans
-3000..+3000, so the binding limit is de421.)
"""

from __future__ import annotations

from datetime import date, timedelta, timezone

from .timeutil import jd_to_dt

DE421_JD_RANGE = (2414864.5, 2471184.5)


class EphemerisRangeError(ValueError):
    pass


def covered_range() -> tuple[date, date]:
    """First and last *fully* covered UTC calendar dates (a day or two of safety each side)."""
    first = jd_to_dt(DE421_JD_RANGE[0], timezone.utc).date() + timedelta(days=1)
    last = jd_to_dt(DE421_JD_RANGE[1], timezone.utc).date() - timedelta(days=2)
    return first, last


def ensure_covered(start: date, end: date) -> None:
    first, last = covered_range()
    if start < first or end > last:
        raise EphemerisRangeError(
            f"Requested {start}..{end} is outside the de421 coverage {first}..{last}. "
            "Use a longer kernel (e.g. de440s.bsp for 1849-2150) and update coverage.py."
        )
