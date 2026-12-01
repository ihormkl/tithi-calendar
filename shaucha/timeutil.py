"""Julian Day <-> datetime helpers."""

from __future__ import annotations

from datetime import datetime, timezone, tzinfo

UNIX_EPOCH_JD = 2440587.5


def dt_to_jd(dt: datetime) -> float:
    """Timezone-aware datetime -> Julian Day (UT)."""
    if dt.tzinfo is None:
        raise ValueError("dt_to_jd needs a timezone-aware datetime")
    return dt.timestamp() / 86400.0 + UNIX_EPOCH_JD


def jd_to_dt(jd: float, tz: tzinfo = timezone.utc) -> datetime:
    """Julian Day (UT) -> aware datetime in ``tz``, rounded to the nearest second.

    (The old version truncated seconds and went through float hour fractions, which
    could be off by one second.)
    """
    seconds = round((jd - UNIX_EPOCH_JD) * 86400.0)
    return datetime.fromtimestamp(seconds, tz=tz)
