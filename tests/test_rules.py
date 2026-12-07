from datetime import date

import pytest

from shaucha.rules import DayContext, get_ruleset
from shaucha.rules.base import all_of, any_of, negate, paksha_is, tithi_in_paksha_in, weekday_in

HINDU_SHAUCHA, BUDDHIST_UPOSATHA = get_ruleset("hindu"), get_ruleset("buddhist")

# ---- verbatim copy of the rating logic in the original main.py ---------------------------
_ORIG_FAV = {2, 3, 5, 7, 10, 13, 17, 18, 20, 22, 25, 28}
_ORIG_WEEKDAY = {0: "NEUTRAL", 1: "AVOID", 2: "IDEAL", 3: "FORBIDDEN", 4: "IDEAL", 5: "NEUTRAL", 6: "AVOID"}


def original_rating(tithi_num: int, weekday: int) -> str:
    w_status, is_fav, is_shukla = _ORIG_WEEKDAY[weekday], tithi_num in _ORIG_FAV, tithi_num <= 15
    if w_status == "FORBIDDEN":
        return "FORBIDDEN"
    elif w_status == "AVOID":
        return "AVOID"
    elif w_status == "IDEAL" and is_fav and is_shukla:
        return "PERFECT"
    elif w_status == "IDEAL" and is_fav and not is_shukla:
        return "GOOD"
    elif w_status == "IDEAL" and not is_fav:
        return "ACCEPTABLE"
    elif w_status == "NEUTRAL" and is_fav and is_shukla:
        return "OPTIMAL"
    elif w_status == "NEUTRAL" and is_fav and not is_shukla:
        return "NEUTRAL"
    else:
        return "UNFAVORABLE"


def ctx(tithi: int, weekday: int) -> DayContext:
    return DayContext(date(2026, 1, 5 + weekday), weekday, tithi)   # 2026-01-05 is a Monday


def test_hindu_ruleset_equals_original_for_all_210_combinations():
    for tithi in range(1, 31):
        for weekday in range(7):
            got = HINDU_SHAUCHA.evaluate(ctx(tithi, weekday))
            assert got.rating.label == original_rating(tithi, weekday), (tithi, weekday)


def test_favorable_set_is_unchanged():
    got = {t for t in range(1, 31) if HINDU_SHAUCHA.evaluate(ctx(t, 0)).details["tithi_favorable"]}
    assert got == _ORIG_FAV


def test_weekday_status_column_is_unchanged():
    for wd in range(7):
        assert HINDU_SHAUCHA.evaluate(ctx(1, wd)).details["weekday_status"] == _ORIG_WEEKDAY[wd]


def test_hindu_details_columns():
    r = HINDU_SHAUCHA.evaluate(ctx(18, 2))       # Krishna Tritiya on Wednesday
    assert r.rating.label == "GOOD"
    assert r.details == {"tithi_favorable": True, "weekday_status": "IDEAL"}


def test_usable_ratings_match_original_auspicious_set():
    usable = {r.label for r in HINDU_SHAUCHA.ratings if r.usable}
    assert usable == {"PERFECT", "GOOD", "OPTIMAL", "ACCEPTABLE", "NEUTRAL"}


def test_scores_are_unique_and_ordered():
    scores = [r.score for r in HINDU_SHAUCHA.ratings]
    assert scores == sorted(scores, reverse=True) and len(set(scores)) == len(scores)


def test_buddhist_uposatha():
    labels = {t: BUDDHIST_UPOSATHA.evaluate(ctx(t, 0)).rating.label for t in range(1, 31)}
    assert {t for t, l in labels.items() if l == "UPOSATHA"} == {8, 15, 23, 30}
    assert BUDDHIST_UPOSATHA.evaluate(ctx(15, 0)).tags == ("Full moon uposatha",)
    assert BUDDHIST_UPOSATHA.evaluate(ctx(30, 0)).tags == ("New moon uposatha",)
    assert BUDDHIST_UPOSATHA.evaluate(ctx(3, 0)).tags == ()


def test_predicate_combinators():
    c = ctx(18, 2)
    assert all_of(weekday_in(2), paksha_is("Krishna"))(c)
    assert any_of(weekday_in(0), tithi_in_paksha_in(3))(c)
    assert not negate(paksha_is("Krishna"))(c)


def test_registry():
    assert get_ruleset("hindu").name == "hindu"
    with pytest.raises(ValueError):
        get_ruleset("nope")
