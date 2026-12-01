"""Day-centric calendar builder.

One row per civil day, rated by the tithi in force at that day's sunrise (udaya tithi) and the
weekday that begins at sunrise - the standard panchang convention. Compared with the old
tithi-per-row output this handles the two cases where tithis and days disagree:

* vriddhi - a long tithi spans two sunrises: both days carry it (``tithi_repeated`` = True).
  The old code only ever emitted the first day.
* kshaya  - a short tithi starts and ends between two sunrises: no day carries it. It is listed
  in ``skipped_tithis`` on the next day instead of producing a row full of empty values.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta

import pandas as pd

from .astro import TithiEngine
from .config import Location
from .coverage import ensure_covered
from .perf import timed, timed_fn
from .rules import DayContext, RuleSet
from .sun import SunProvider
from .tithi import paksha, tithi_name
from .timeutil import dt_to_jd, jd_to_dt

log = logging.getLogger(__name__)

WEEKDAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
TS_FORMAT = "%Y-%m-%d %H:%M:%S"

# Original 11 columns first (same names, same order), new ones after.
COLUMN_ORDER = [
    "date", "tithi_number", "tithi_phase", "tithi_start", "tithi_end", "udaya_sunrise",
    "following_sunset", "tithi_favorable", "weekday", "weekday_status", "overall_rating",
    "auspicious_time", "tithi_name", "tithi_repeated", "skipped_tithis", "rating_score", "ruleset",
]


def skipped_between(previous: int, current: int) -> list[int]:
    """Tithis that began and ended between two consecutive sunrises (kshaya tithis).
    Same tithi on both days (vriddhi) or the normal next tithi -> nothing was skipped."""
    if current in (previous, previous % 30 + 1):
        return []
    skipped, n = [], previous % 30 + 1
    while n != current and len(skipped) < 3:        # at most 1 is physically possible; guard anyway
        skipped.append(n)
        n = n % 30 + 1
    return skipped


@timed_fn("builder.build_calendar")
def build_calendar(*, start: date, days: int, location: Location, ruleset: RuleSet,
                   engine: TithiEngine, sun: SunProvider) -> pd.DataFrame:
    if days < 1:
        raise ValueError("days must be >= 1")
    end = start + timedelta(days=days - 1)
    first = start - timedelta(days=1)               # one extra day so day 1 knows what came before
    ensure_covered(first, end + timedelta(days=2))

    with timed("builder.sun_events"):
        events = sun.events(first, end, location)

    tz, rows = location.tz, []
    previous: int | None = None
    d = first
    while d <= end:
        ev = events.get(d)
        if ev is None:
            log.warning("no sunrise computed for %s (polar day/night?) - skipping", d)
            previous = None
        else:
            with timed("builder.tithi_bounds"):
                span = engine.tithi_bounds(dt_to_jd(ev.sunrise))
            if d >= start:
                with timed("builder.rate_day"):
                    rows.append(_row(d, ev, span, previous, location, ruleset))
            previous = span.number
        d += timedelta(days=1)

    df = pd.DataFrame(rows)
    ordered = [c for c in COLUMN_ORDER if c in df.columns] + [c for c in df.columns if c not in COLUMN_ORDER]
    return df[ordered]


def _row(d, ev, span, previous, location, ruleset) -> dict:
    tz = location.tz
    t_start, t_end = jd_to_dt(span.start_jd, tz), jd_to_dt(span.end_jd, tz)
    result = ruleset.evaluate(DayContext(d, d.weekday(), span.number))
    rating = result.rating

    window = None
    if rating.usable and ev.sunset:
        a, b = max(ev.sunrise, t_start), min(ev.sunset, t_end)
        if a < b:
            window = f"{a.strftime('%H:%M:%S')} - {b.strftime('%H:%M:%S')}"

    skipped = skipped_between(previous, span.number) if previous is not None else []
    row = {
        "date": d.isoformat(),
        "tithi_number": span.number,
        "tithi_phase": paksha(span.number),
        "tithi_start": t_start.strftime(TS_FORMAT),
        "tithi_end": t_end.strftime(TS_FORMAT),
        "udaya_sunrise": ev.sunrise.strftime(TS_FORMAT),
        "following_sunset": ev.sunset.strftime(TS_FORMAT) if ev.sunset else None,
        "weekday": WEEKDAY_NAMES[d.weekday()],
        "overall_rating": rating.label,
        "auspicious_time": window,
        "tithi_name": tithi_name(span.number),
        "tithi_repeated": previous == span.number,
        "skipped_tithis": ", ".join(tithi_name(n) for n in skipped) or None,
        "rating_score": rating.score,
        "ruleset": ruleset.name,
    }
    row.update(result.details)                      # e.g. tithi_favorable, weekday_status
    return row
