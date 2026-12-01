"""Hindu shaucha (kshaura: hair, beard, nails) matrix - a faithful port of the original main.py logic.

The tithi and weekday sets are *tradition-dependent* (sources differ, notably on Ekadashi,
Monday and Saturday). They are defined as constants right here so they are easy to change.
"""

from __future__ import annotations

from .base import (DayContext, PredicateRuleSet, Rating, Rule, all_of, negate, paksha_is,
                   tithi_in, weekday_in)

# Dwitiya, Tritiya, Panchami, Saptami, Dashami, Trayodashi - in both fortnights (n and n + 15)
_FAVORABLE_IN_PAKSHA = (2, 3, 5, 7, 10, 13)
FAVORABLE_TITHIS = frozenset(n + off for n in _FAVORABLE_IN_PAKSHA for off in (0, 15))
assert FAVORABLE_TITHIS == {2, 3, 5, 7, 10, 13, 17, 18, 20, 22, 25, 28}   # same as the original set

# Python weekday(): Monday = 0
IDEAL_DAYS = (2, 4)          # Wednesday, Friday
NEUTRAL_DAYS = (0, 5)        # Monday, Saturday
AVOID_DAYS = (1, 6)          # Tuesday, Sunday
FORBIDDEN_DAYS = (3,)        # Thursday

WEEKDAY_STATUS = {
    **{d: "IDEAL" for d in IDEAL_DAYS},
    **{d: "NEUTRAL" for d in NEUTRAL_DAYS},
    **{d: "AVOID" for d in AVOID_DAYS},
    **{d: "FORBIDDEN" for d in FORBIDDEN_DAYS},
}

# Scores define an explicit ordering the old string labels lacked. OPTIMAL > GOOD is an
# assumption (the old code never ranked them) - adjust here if you disagree.
PERFECT = Rating("PERFECT", 5, True, "best", "Ideal weekday, favorable tithi, waxing fortnight")
OPTIMAL = Rating("OPTIMAL", 4, True, "best", "Neutral weekday, favorable tithi, waxing fortnight")
GOOD = Rating("GOOD", 3, True, "good", "Ideal weekday, favorable tithi, waning fortnight")
ACCEPTABLE = Rating("ACCEPTABLE", 2, True, "fair", "Ideal weekday, tithi not on the favorable list")
NEUTRAL = Rating("NEUTRAL", 1, True, "fair", "Neutral weekday, favorable tithi, waning fortnight")
UNFAVORABLE = Rating("UNFAVORABLE", 0, False, "poor", "Neutral weekday and tithi not favorable")
AVOID = Rating("AVOID", -1, False, "poor", "Tuesday or Sunday")
FORBIDDEN = Rating("FORBIDDEN", -2, False, "bad", "Thursday")

_fav = tithi_in(*FAVORABLE_TITHIS)
_ideal, _neutral = weekday_in(*IDEAL_DAYS), weekday_in(*NEUTRAL_DAYS)
_shukla = paksha_is("Shukla")
_krishna = negate(_shukla)


def _details(ctx: DayContext) -> dict:
    return {"tithi_favorable": ctx.tithi in FAVORABLE_TITHIS, "weekday_status": WEEKDAY_STATUS[ctx.weekday]}


HINDU_SHAUCHA = PredicateRuleSet(
    name="hindu",
    title="Hindu shaucha (haircut, shaving, nails)",
    rules=[                                        # first match wins
        Rule(weekday_in(*FORBIDDEN_DAYS), FORBIDDEN),
        Rule(weekday_in(*AVOID_DAYS), AVOID),
        Rule(all_of(_ideal, _fav, _shukla), PERFECT),
        Rule(all_of(_ideal, _fav, _krishna), GOOD),
        Rule(_ideal, ACCEPTABLE),                  # ideal weekday, tithi not favorable
        Rule(all_of(_neutral, _fav, _shukla), OPTIMAL),
        Rule(all_of(_neutral, _fav, _krishna), NEUTRAL),
    ],
    default=UNFAVORABLE,                           # neutral weekday + unfavorable tithi
    details=_details,
)
