"""The TOML loader and condition language."""

from datetime import date

import pytest

from shaucha.builder import COLUMN_ORDER
from shaucha.rules import DayContext, PresetError, load_presets, parse_preset
from shaucha.rules.base import RESERVED_COLUMNS

BASE = """
[preset]
name = "demo"
title = "Demo"
default_rating = "NONE"
[ratings.NONE]
score = 0
[ratings.HIT]
score = 1
tone = "good"
usable = true
"""


def ctx(tithi=1, weekday=0, **kw):
    return DayContext(date(2026, 1, 5 + weekday), weekday, tithi, **kw)


def rs(extra: str):
    return parse_preset(BASE + extra, "demo.toml")


def test_all_bundled_presets_load():
    presets = load_presets()
    assert {"hindu", "buddhist"} <= set(presets)
    for p in presets.values():
        assert p.title and p.label and p.ratings


def test_reserved_columns_match_builder():
    assert set(COLUMN_ORDER) - RESERVED_COLUMNS == {"tithi_favorable", "weekday_status"}


def test_conditions_and_sets():
    p = rs('''
[sets]
days = ["mon", "Wednesday"]
[[rules]]
rating = "HIT"
when = { weekday = "@days", tithi_in_paksha = [3, 5], not = { paksha = "krishna" } }
''')
    assert p.evaluate(ctx(3, 0)).rating.label == "HIT"
    assert p.evaluate(ctx(5, 2)).rating.label == "HIT"
    assert p.evaluate(ctx(18, 0)).rating.label == "NONE"       # Krishna Tritiya: excluded by "not"
    assert p.evaluate(ctx(3, 1)).rating.label == "NONE"        # Tuesday


def test_neighbour_conditions_all_any():
    p = rs('''
[[tags]]
name = "eve"
when = { next_tithi = [15, 30] }
[[tags]]
name = "kshaya or vriddhi"
when = { any = [ { skipped = 15 }, { repeated = true } ] }
''')
    assert p.evaluate(ctx(14, next_tithi=15)).tags == ("eve",)
    assert p.evaluate(ctx(16, skipped=(15,))).tags == ("kshaya or vriddhi",)
    assert p.evaluate(ctx(7, repeated=True)).tags == ("kshaya or vriddhi",)
    assert p.evaluate(ctx(7)).tags == ()
    assert p.evaluate(ctx(14, next_tithi=15, repeated=True)).tags == ("eve", "kshaya or vriddhi")   # tags accumulate


def test_columns_bool_and_cases():
    p = rs('''
[[columns]]
name = "is_full"
when = { tithi = 15 }
[[columns]]
name = "kind"
cases = [ { when = { tithi = 15 }, value = "full" }, { when = { tithi = 30 }, value = "new" } ]
default = "other"
''')
    assert p.evaluate(ctx(15)).details == {"is_full": True, "kind": "full"}
    assert p.evaluate(ctx(2)).details == {"is_full": False, "kind": "other"}


def test_first_rule_wins_and_extra_ratings_listed_in_legend():
    p = rs('''
[[rules]]
rating = "HIT"
when = { always = true }
''')
    assert p.evaluate(ctx(9)).rating.label == "HIT"
    assert [r.label for r in p.ratings] == ["HIT", "NONE"]


def _bad(extra, message, base=BASE):
    with pytest.raises(PresetError, match=message):
        parse_preset(base + extra, "demo.toml")


def test_helpful_errors():
    _bad('[[rules]]\nrating = "HIT"\nwhen = { tithi = 31 }', r"rules\]\] #1\.when\.tithi.*1\.\.30")
    _bad('[[rules]]\nrating = "NOPE"\nwhen = { tithi = 1 }', "NOPE.*not defined")
    _bad('[[rules]]\nrating = "HIT"\nwhen = { weekday = "funday" }', "unknown weekday")
    _bad('[[rules]]\nrating = "HIT"\nwhen = { tithi = "@missing" }', "unknown set '@missing'")
    _bad('[[rules]]\nrating = "HIT"\nwhen = { tithis = 3 }', "unknown condition 'tithis'")
    _bad('[[rules]]\nrating = "HIT"\nwhen = {}', "non-empty table")
    _bad('[[columns]]\nname = "overall_rating"\nwhen = { tithi = 1 }', "reserved")
    _bad('[ratings.X]\nscore = 0', "scores must be unique")
    _bad('[ratings.Z]\nscore = 5\ntone = "pink"', "tone")
    _bad('[[rulez]]', "unknown key")
    with pytest.raises(PresetError, match="invalid TOML"):
        parse_preset("[preset", "demo.toml")
    with pytest.raises(PresetError, match="default_rating"):
        parse_preset(BASE.replace('default_rating = "NONE"', 'default_rating = "MISSING"'), "demo.toml")
