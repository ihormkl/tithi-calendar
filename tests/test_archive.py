from datetime import date, timedelta

import pandas as pd

from shaucha.archive import RollingArchive, archive_path
from shaucha.config import Location


def frame(start: date, days: int, rating="GOOD", ruleset="hindu") -> pd.DataFrame:
    return pd.DataFrame({
        "date": [(start + timedelta(days=i)).isoformat() for i in range(days)],
        "tithi_number": [(i % 30) + 1 for i in range(days)],
        "overall_rating": rating,
        "ruleset": ruleset,
    })


def test_first_run_writes_everything(tmp_path):
    arc = RollingArchive(tmp_path / "a.csv")
    merged, stats = arc.update(frame(date(2026, 10, 26), 10), today=date(2026, 10, 26))
    assert (stats.added, stats.refreshed, stats.frozen, stats.total) == (10, 0, 0, 10)
    assert len(arc.load()) == 10
    assert not list(tmp_path.glob("*.tmp"))


def test_past_is_frozen_future_is_refreshed(tmp_path):
    arc = RollingArchive(tmp_path / "a.csv")
    arc.update(frame(date(2026, 10, 26), 10, rating="OLD"), today=date(2026, 10, 26))
    # 3 days later the engine "changes its mind" about everything
    merged, stats = arc.update(frame(date(2026, 10, 29), 10, rating="NEW"), today=date(2026, 10, 29))
    by_date = dict(zip(merged["date"], merged["overall_rating"]))
    assert by_date["2026-10-26"] == "OLD" and by_date["2026-10-28"] == "OLD"     # frozen history
    assert by_date["2026-10-29"] == "NEW" and by_date["2026-11-07"] == "NEW"     # refreshed + extended
    assert stats.frozen == 3 and stats.refreshed == 7 and stats.added == 3


def test_prunes_beyond_retention(tmp_path):
    arc = RollingArchive(tmp_path / "a.csv", keep_past_days=5)
    arc.update(frame(date(2026, 10, 1), 20), today=date(2026, 10, 1))
    merged, stats = arc.update(frame(date(2026, 10, 20), 5), today=date(2026, 10, 20))
    assert merged["date"].min() == "2026-10-15" and stats.pruned == 14


def test_rulesets_coexist_and_columns_union(tmp_path):
    arc = RollingArchive(tmp_path / "a.csv")
    arc.update(frame(date(2026, 10, 26), 3), today=date(2026, 10, 26))
    b = frame(date(2026, 10, 26), 3, ruleset="buddhist").assign(uposatha="Full moon")
    merged, _ = arc.update(b, today=date(2026, 10, 26))
    assert len(merged) == 6 and set(merged["ruleset"]) == {"hindu", "buddhist"}
    assert "uposatha" in merged.columns


def test_text_roundtrip_is_lossless(tmp_path):
    arc = RollingArchive(tmp_path / "a.csv")
    arc.update(frame(date(2026, 10, 26), 3), today=date(2026, 10, 26))
    assert arc.load()["tithi_number"].tolist() == ["1", "2", "3"]


def test_archive_path_is_per_ruleset_and_location(tmp_path):
    a = archive_path("hindu", Location(), tmp_path)
    b = archive_path("hindu", Location(lat=28.6, lon=77.2, tz_name="Asia/Kolkata"), tmp_path)
    assert a != b and a.name.startswith("hindu_")
