"""Day-centric calendar builder.

One row per civil day, rated by the tithi in force at that day's sunrise (udaya tithi) and the
weekday that begins at sunrise - the standard panchang convention. Compared with the old
tithi-per-row output this handles the two cases where tithis and days disagree:

* vriddhi - a long tithi spans two sunrises: both days carry it (``tithi_repeated`` = True).
  The old code only ever emitted the first day.
* kshaya  - a short tithi starts and ends between two sunrises: no day carries it. It is listed
  in ``skipped_tithis`` on the next day instead of producing a row full of empty values.

Two stages, so that several rule sets can share the (expensive) astronomy:

1. ``compute_day_facts`` - sunrise/sunset, tithi span, neighbours, vriddhi/kshaya; done once.
2. ``rate_days``         - applies one rule set to those facts; done once per preset.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

import pandas as pd

from .astro import TithiEngine, TithiSpan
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
    "auspicious_time", "tags", "tithi_name", "tithi_repeated", "skipped_tithis", "rating_score", "ruleset",
]


@dataclass(frozen=True, slots=True)
class DayFacts:
    """Everything astronomical about one civil day, independent of any rule set."""
    date: date
    sunrise: datetime
    sunset: datetime | None
    span: TithiSpan                 # the udaya tithi with its exact start/end
    prev_tithi: int | None
    next_tithi: int | None
    skipped: tuple[int, ...]        # kshaya tithis since the previous sunrise
    repeated: bool                  # vriddhi: same tithi as at the previous sunrise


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


@timed_fn("builder.day_facts")
def compute_day_facts(*, start: date, days: int, location: Location,
                      engine: TithiEngine, sun: SunProvider) -> list[DayFacts]:
    if days < 1:
        raise ValueError("days must be >= 1")
    end = start + timedelta(days=days - 1)
    first, last = start - timedelta(days=1), end + timedelta(days=1)   # neighbours for day 1 and day N
    ensure_covered(first, last + timedelta(days=2))

    with timed("builder.sun_events"):
        events = sun.events(first, last, location)

    spans: dict[date, TithiSpan] = {}
    d = first
    while d <= last:
        ev = events.get(d)
        if ev is None:
            log.warning("no sunrise computed for %s (polar day/night?) - skipping", d)
        else:
            with timed("builder.tithi_bounds"):
                spans[d] = engine.tithi_bounds(dt_to_jd(ev.sunrise))
        d += timedelta(days=1)

    facts: list[DayFacts] = []
    for i in range(days):
        d = start + timedelta(days=i)
        span = spans.get(d)
        if span is None:
            continue
        prev, nxt = spans.get(d - timedelta(days=1)), spans.get(d + timedelta(days=1))
        prev_n = prev.number if prev else None
        skipped = tuple(skipped_between(prev_n, span.number)) if prev_n is not None else ()
        facts.append(DayFacts(d, events[d].sunrise, events[d].sunset, span, prev_n,
                              nxt.number if nxt else None, skipped, prev_n == span.number))
    return facts


@timed_fn("builder.rate_days")
def rate_days(facts: list[DayFacts], *, location: Location, ruleset: RuleSet) -> pd.DataFrame:
    rows = []
    for f in facts:
        with timed("builder.rate_day"):
            rows.append(_row(f, location, ruleset))
    df = pd.DataFrame(rows)
    ordered = [c for c in COLUMN_ORDER if c in df.columns] + [c for c in df.columns if c not in COLUMN_ORDER]
    return df[ordered]


@timed_fn("builder.build_calendar")
def build_calendar(*, start: date, days: int, location: Location, ruleset: RuleSet,
                   engine: TithiEngine, sun: SunProvider) -> pd.DataFrame:
    """Convenience: facts + rating for a single rule set."""
    facts = compute_day_facts(start=start, days=days, location=location, engine=engine, sun=sun)
    return rate_days(facts, location=location, ruleset=ruleset)


def _row(f: DayFacts, location: Location, ruleset: RuleSet) -> dict:
    tz = location.tz
    t_start, t_end = jd_to_dt(f.span.start_jd, tz), jd_to_dt(f.span.end_jd, tz)
    ctx = DayContext(f.date, f.date.weekday(), f.span.number, f.prev_tithi, f.next_tithi, f.skipped, f.repeated)
    result = ruleset.evaluate(ctx)
    rating = result.rating

    window = None
    if rating.usable and f.sunset:
        a, b = max(f.sunrise, t_start), min(f.sunset, t_end)
        if a < b:
            window = f"{a.strftime('%H:%M:%S')} - {b.strftime('%H:%M:%S')}"

    row = {
        "date": f.date.isoformat(),
        "tithi_number": f.span.number,
        "tithi_phase": paksha(f.span.number),
        "tithi_start": t_start.strftime(TS_FORMAT),
        "tithi_end": t_end.strftime(TS_FORMAT),
        "udaya_sunrise": f.sunrise.strftime(TS_FORMAT),
        "following_sunset": f.sunset.strftime(TS_FORMAT) if f.sunset else None,
        "weekday": WEEKDAY_NAMES[f.date.weekday()],
        "overall_rating": rating.label,
        "auspicious_time": window,
        "tags": "; ".join(result.tags) or None,
        "tithi_name": tithi_name(f.span.number),
        "tithi_repeated": f.repeated,
        "skipped_tithis": ", ".join(tithi_name(n) for n in f.skipped) or None,
        "rating_score": rating.score,
        "ruleset": ruleset.name,
    }
    row.update(result.details)                      # e.g. tithi_favorable, weekday_status
    return row


# ---- tithi timeline ("rolling tithi CSV") ---------------------------------------------------

TIMELINE_COLUMNS = ["tithi_number", "tithi_name", "tithi_phase", "tithi_start", "tithi_end",
                    "duration_hours", "udaya_dates", "kshaya"]


@timed_fn("builder.tithi_timeline")
def build_tithi_timeline(*, start: date, days: int, location: Location,
                         engine: TithiEngine, sun: SunProvider) -> pd.DataFrame:
    """Consecutive tithis covering local midnight of ``start`` up to local midnight after the last day.

    One row per tithi (not per day): exact start/end, the dates whose sunrise falls inside it
    (``udaya_dates``: two dates = vriddhi) and ``kshaya`` = True when no sunrise falls inside.
    The first and last rows usually begin before / end after the range, that is intended.
    """
    if days < 1:
        raise ValueError("days must be >= 1")
    tz = location.tz
    end = start + timedelta(days=days - 1)
    ensure_covered(start - timedelta(days=1), end + timedelta(days=3))
    t0 = datetime.combine(start, time.min, tzinfo=tz)
    t1 = datetime.combine(end + timedelta(days=1), time.min, tzinfo=tz)

    with timed("builder.timeline_sun_events"):
        events = sun.events(start - timedelta(days=1), end + timedelta(days=1), location)
    sunrises = sorted(ev.sunrise for ev in events.values())

    rows = []
    jd, jd_end = dt_to_jd(t0), dt_to_jd(t1)
    while True:
        with timed("builder.timeline_tithi_bounds"):
            span = engine.tithi_bounds(jd)
        t_start, t_end = jd_to_dt(span.start_jd, tz), jd_to_dt(span.end_jd, tz)
        udaya = [sr.date().isoformat() for sr in sunrises if t_start <= sr < t_end]
        rows.append({
            "tithi_number": span.number,
            "tithi_name": tithi_name(span.number),
            "tithi_phase": paksha(span.number),
            "tithi_start": t_start.strftime(TS_FORMAT),
            "tithi_end": t_end.strftime(TS_FORMAT),
            "duration_hours": round((span.end_jd - span.start_jd) * 24.0, 2),
            "udaya_dates": ", ".join(udaya) or None,
            "kshaya": not udaya,
        })
        if span.end_jd >= jd_end:
            return pd.DataFrame(rows, columns=TIMELINE_COLUMNS)
        jd = span.end_jd + 0.01          # 14 min into the next tithi (tithis last >= ~19 h)
