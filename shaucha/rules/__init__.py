from .base import DayContext, Predicate, Rating, RuleResult, RuleSet
from .buddhist import BUDDHIST_UPOSATHA
from .hindu import HINDU_SHAUCHA

RULESETS: dict[str, RuleSet] = {rs.name: rs for rs in (HINDU_SHAUCHA, BUDDHIST_UPOSATHA)}


def get_ruleset(name: str) -> RuleSet:
    try:
        return RULESETS[name]
    except KeyError:
        raise ValueError(f"unknown rule set {name!r}; available: {', '.join(sorted(RULESETS))}") from None


__all__ = ["DayContext", "Predicate", "Rating", "RuleResult", "RuleSet", "RULESETS", "get_ruleset",
           "HINDU_SHAUCHA", "BUDDHIST_UPOSATHA"]
