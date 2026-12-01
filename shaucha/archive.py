"""Rolling archive (README #3).

One CSV per (rule set, location). On every run:

* days before ``today`` are *frozen*: if already archived they are never recomputed, so a later
  change of rules/ephemeris cannot silently rewrite history;
* days from ``today`` on are replaced by the fresh calculation (forecasts may be refined);
* days older than ``keep_past_days`` are pruned - the archive rolls forward.

Everything is stored as text (pandas ``string`` dtype) so a round trip through CSV never
changes a value; numeric/bool conversion is the consumer's job.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from .config import ARCHIVE_DIR, Location
from .perf import timed_fn

log = logging.getLogger(__name__)
KEY = ["ruleset", "date"]


@dataclass(frozen=True)
class ArchiveStats:
    added: int
    refreshed: int
    frozen: int
    pruned: int
    total: int


def archive_path(ruleset_name: str, location: Location, directory: Path = ARCHIVE_DIR) -> Path:
    return directory / f"{ruleset_name}_{location.slug}.csv"


class RollingArchive:
    def __init__(self, path: Path | str, keep_past_days: int = 365) -> None:
        self.path = Path(path)
        self.keep_past_days = keep_past_days

    def load(self) -> pd.DataFrame:
        if not self.path.exists():
            return pd.DataFrame()
        return pd.read_csv(self.path, dtype="string")

    @timed_fn("archive.update")
    def update(self, fresh: pd.DataFrame, today: date) -> tuple[pd.DataFrame, ArchiveStats]:
        fresh = fresh.astype("string")
        old = self.load()
        if old.empty:
            old = fresh.iloc[0:0]

        today_s = today.isoformat()
        cutoff_s = (today - timedelta(days=self.keep_past_days)).isoformat()

        # priority on key clashes: frozen past row (2) > fresh row (1) > stale future row (0)
        old = old.assign(_prio=(old["date"] < today_s).astype(int) * 2)
        fresh = fresh.assign(_prio=1)
        merged = (
            pd.concat([old, fresh], ignore_index=True)
            .sort_values("_prio", kind="stable")
            .drop_duplicates(KEY, keep="last")
        )
        pruned = int((merged["date"] < cutoff_s).sum())
        merged = merged[merged["date"] >= cutoff_s].sort_values(KEY, kind="stable").drop(columns="_prio")
        merged = merged[[c for c in fresh.columns if c != "_prio"] + [c for c in merged.columns if c not in fresh.columns]]

        old_keys = set(zip(old["ruleset"], old["date"]))
        fresh_keys = set(zip(fresh["ruleset"], fresh["date"]))
        frozen_keys = {k for k, p in zip(zip(old["ruleset"], old["date"]), old["_prio"]) if p == 2}
        stats = ArchiveStats(
            added=len(fresh_keys - old_keys),
            refreshed=len((fresh_keys & old_keys) - frozen_keys),
            frozen=len(frozen_keys),
            pruned=pruned,
            total=len(merged),
        )
        self._write_atomic(merged)
        log.info("archive %s: %s", self.path, stats)
        return merged, stats

    def _write_atomic(self, df: pd.DataFrame) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        df.to_csv(tmp, index=False, encoding="utf-8")
        os.replace(tmp, self.path)                  # atomic on POSIX and Windows
