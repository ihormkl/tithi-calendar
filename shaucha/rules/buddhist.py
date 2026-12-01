"""Buddhist uposatha matrix - a deliberately small skeleton.

Theravada observance days fall on the full moon, new moon and the two quarter moons.
Here they are approximated by the tithi at sunrise (8, 15, 23, 30). Real Buddhist calendars
(Thai, Sinhala, Burmese ...) use their own lunar-day computations, so treat this as a starting
point. I did not encode hygiene-specific rules: there is no single canonical Buddhist matrix
for them. Add predicates here when you decide which tradition you follow.
"""

from __future__ import annotations

from .base import DayContext, PredicateRuleSet, Rating, Rule, tithi_in

UPOSATHA = Rating("UPOSATHA", 1, True, "info", "Observance day (new, first-quarter, full or last-quarter moon)")
ORDINARY = Rating("ORDINARY", 0, False, "plain", "Regular day")

_UPOSATHA_TITHIS = {8: "First quarter moon", 15: "Full moon", 23: "Last quarter moon", 30: "New moon"}


def _details(ctx: DayContext) -> dict:
    return {"uposatha": _UPOSATHA_TITHIS.get(ctx.tithi)}


BUDDHIST_UPOSATHA = PredicateRuleSet(
    name="buddhist",
    title="Buddhist uposatha days",
    rules=[Rule(tithi_in(*_UPOSATHA_TITHIS), UPOSATHA)],
    default=ORDINARY,
    details=_details,
)
