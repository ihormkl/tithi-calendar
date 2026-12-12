from datetime import date, datetime

import pandas as pd

from shaucha.astro import TithiEngine
from shaucha.builder import COLUMN_ORDER, build_calendar, build_tithi_timeline, compute_day_facts, rate_days, skipped_between
from shaucha.config import Location
from shaucha.perf import REGISTRY
from shaucha.rules import get_ruleset

from .fakes import FixedSun, MeeusEphemeris

HINDU_SHAUCHA, BUDDHIST_UPOSATHA = get_ruleset("hindu"), get_ruleset("buddhist")
LOC = Location()
ENGINE = TithiEngine(MeeusEphemeris())


def make(ruleset=HINDU_SHAUCHA, days=60, start=date(2026, 10, 26)):
    return build_calendar(start=start, days=days, location=LOC, ruleset=ruleset, engine=ENGINE, sun=FixedSun())


def test_skipped_between():
    assert skipped_between(5, 6) == []
    assert skipped_between(5, 5) == []          # vriddhi: repeated tithi is not a skip
    assert skipped_between(5, 7) == [6]
    assert skipped_between(29, 1) == [30]       # wraps 29 -> (30) -> 1
    assert skipped_between(30, 2) == [1]


def test_one_row_per_day_and_original_columns_in_order():
    df = make()
    assert len(df) == 60 and df["date"].is_unique
    original = ["tithi_number", "tithi_phase", "tithi_start", "tithi_end", "udaya_sunrise",
                "following_sunset", "tithi_favorable", "weekday", "weekday_status",
                "overall_rating", "auspicious_time"]
    cols = [c for c in df.columns if c in original]
    assert cols == original
    assert list(df.columns[:len(COLUMN_ORDER)]) == [c for c in COLUMN_ORDER if c in df.columns]


def test_first_day_matches_project_csv_row():
    row = make(days=3).iloc[0]
    assert row["date"] == "2026-10-26" and row["weekday"] == "Monday"
    assert row["tithi_number"] == 16 and row["tithi_phase"] == "Krishna"
    assert row["weekday_status"] == "NEUTRAL" and row["tithi_favorable"] == False  # noqa: E712
    assert row["overall_rating"] == "UNFAVORABLE"       # CSV in the repo is stale: it says NEUTRAL_OR_AVOID


def test_tithi_advance_invariant_vriddhi_kshaya_accounting():
    df = make(days=120)
    nums = df["tithi_number"].tolist()
    advance = sum((b - a) % 30 for a, b in zip(nums, nums[1:]))
    skipped = int(df["skipped_tithis"].iloc[1:].notna().sum())
    # each day advances 1 tithi, +1 per kshaya, -1 per vriddhi
    assert advance == (len(df) - 1) + skipped - int(df["tithi_repeated"].iloc[1:].sum())
    assert all((b - a) % 30 in (0, 1, 2) for a, b in zip(nums, nums[1:]))
    assert skipped >= 1 and int(df["tithi_repeated"].sum()) >= 1      # 4 months always contain both kinds


def test_repeated_flag_and_skip_list_agree_with_numbers():
    df = make(days=120)
    for i in range(1, len(df)):
        a, b = df.iloc[i - 1]["tithi_number"], df.iloc[i]["tithi_number"]
        assert bool(df.iloc[i]["tithi_repeated"]) == (a == b)
        assert pd.notna(df.iloc[i]["skipped_tithis"]) == ((b - a) % 30 == 2)


def test_auspicious_window_only_for_usable_ratings_and_inside_daylight():
    df = make()
    usable = {r.label for r in HINDU_SHAUCHA.ratings if r.usable}
    for _, r in df.iterrows():
        if r["overall_rating"] not in usable:
            assert pd.isna(r["auspicious_time"])
        elif pd.notna(r["auspicious_time"]):
            a, b = r["auspicious_time"].split(" - ")
            assert a >= r["udaya_sunrise"][11:] and b <= r["following_sunset"][11:] and a < b
    assert df["auspicious_time"].notna().any()


def test_tithi_contains_sunrise():
    for _, r in make().iterrows():
        assert r["tithi_start"] <= r["udaya_sunrise"] <= r["tithi_end"]


def test_buddhist_ruleset_columns():
    df = make(BUDDHIST_UPOSATHA, days=30)
    assert "tags" in df.columns and "tithi_favorable" not in df.columns
    assert set(df["overall_rating"]) <= {"UPOSATHA", "ORDINARY"}
    assert (df["ruleset"] == "buddhist").all()


def test_dst_change_days_are_handled():
    df = make(days=3, start=date(2026, 10, 24))        # Warsaw leaves DST on 2026-10-25
    assert len(df) == 3 and df["udaya_sunrise"].str[11:16].eq("06:20").all()


def test_timing_stages_recorded():
    REGISTRY.reset()
    make(days=5)
    labels = dict(REGISTRY.rows())
    assert labels["builder.tithi_bounds"].count == 7      # 5 days + 1 look-behind + 1 look-ahead day
    assert "builder.build_calendar" in labels


def test_day_facts_neighbours_vriddhi_kshaya():
    facts = compute_day_facts(start=date(2026, 10, 26), days=120, location=LOC, engine=ENGINE, sun=FixedSun())
    assert len(facts) == 120
    for a, b in zip(facts, facts[1:]):
        assert a.next_tithi == b.span.number and b.prev_tithi == a.span.number
        assert b.repeated == (a.span.number == b.span.number)
        assert (len(b.skipped) == 1) == ((b.span.number - a.span.number) % 30 == 2)
    assert any(f.repeated for f in facts) and any(f.skipped for f in facts)


def test_rules_receive_neighbour_context():
    seen = []

    class Spy:
        name, title, ratings, tags = "spy", "Spy", (), ()

        def evaluate(self, ctx):
            seen.append(ctx)
            return HINDU_SHAUCHA.evaluate(ctx)

    facts = compute_day_facts(start=date(2026, 10, 26), days=10, location=LOC, engine=ENGINE, sun=FixedSun())
    rate_days(facts, location=LOC, ruleset=Spy())
    assert [c.next_tithi for c in seen[:-1]] == [c.tithi for c in seen[1:]]
    assert seen[0].prev_tithi is not None and seen[-1].next_tithi is not None


def test_two_presets_share_facts():
    facts = compute_day_facts(start=date(2026, 10, 26), days=20, location=LOC, engine=ENGINE, sun=FixedSun())
    a = rate_days(facts, location=LOC, ruleset=HINDU_SHAUCHA)
    b = rate_days(facts, location=LOC, ruleset=BUDDHIST_UPOSATHA)
    assert a["tithi_number"].tolist() == b["tithi_number"].tolist()
    assert set(a["ruleset"]) == {"hindu"} and set(b["ruleset"]) == {"buddhist"}


def timeline(days=60, start=date(2026, 10, 26)):
    return build_tithi_timeline(start=start, days=days, location=LOC, engine=ENGINE, sun=FixedSun())


def test_timeline_is_contiguous_and_covers_range():
    tl = timeline()
    fmt = "%Y-%m-%d %H:%M:%S"
    starts = [datetime.strptime(x, fmt) for x in tl["tithi_start"]]
    ends = [datetime.strptime(x, fmt) for x in tl["tithi_end"]]
    assert starts[0] <= datetime(2026, 10, 26) and ends[-1] >= datetime(2026, 12, 25)
    for a, b in zip(ends, starts[1:]):
        assert abs((a - b).total_seconds()) <= 1                 # no gaps / overlaps
    nums = tl["tithi_number"].tolist()
    assert all(b == a % 30 + 1 for a, b in zip(nums, nums[1:]))   # every tithi, in order, incl. kshaya ones
    assert tl["duration_hours"].between(18, 27.5).all()


def test_timeline_agrees_with_calendar():
    df, tl = make(days=60), timeline(days=60)
    owner = {}
    for _, r in tl.iterrows():
        for d in (r["udaya_dates"].split(", ") if isinstance(r["udaya_dates"], str) else []):
            owner[d] = r
    for _, day in df.iterrows():
        assert owner[day["date"]]["tithi_number"] == day["tithi_number"]
    # a kshaya row is exactly a tithi that some later day lists as skipped
    kshaya_names = set(tl.loc[tl["kshaya"], "tithi_name"])
    for _, day in df.iloc[1:].iterrows():
        if isinstance(day["skipped_tithis"], str):
            assert day["skipped_tithis"] in kshaya_names
    assert tl["kshaya"].any()
    assert (tl["udaya_dates"].dropna().str.count(",") >= 1).any()        # a vriddhi tithi owns two dates


def test_full_moon_peak_is_the_end_of_purnima():
    """The frontend shows the end of tithi 15 as the full moon peak: there the Moon is exactly opposite the Sun."""
    from shaucha.astro import wrap180
    from shaucha.timeutil import dt_to_jd

    tl = timeline(days=70)
    purnimas = tl[tl["tithi_number"] == 15]
    assert len(purnimas) >= 2
    for _, row in purnimas.iterrows():
        end = datetime.strptime(row["tithi_end"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=LOC.tz)
        assert abs(wrap180(ENGINE.elongation(dt_to_jd(end)) - 180.0)) < 0.001
    new_moons = tl[tl["tithi_number"] == 30]
    for _, row in new_moons.iterrows():                          # and the end of tithi 30 is the new moon
        end = datetime.strptime(row["tithi_end"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=LOC.tz)
        assert abs(wrap180(ENGINE.elongation(dt_to_jd(end)))) < 0.001
