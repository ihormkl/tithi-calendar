"""Predicate toolkit + a first-match rule engine (README #1).

A *rule set* turns a ``DayContext`` (what the sky and calendar look like at sunrise)
into a ``Rating``. Rule sets are plain data: an ordered list of (predicate, rating) pairs.
The first predicate that matches wins, so precedence is explicit and readable.
Adding a tradition = writing a new module that builds a ``PredicateRuleSet``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable, Protocol

from ..tithi import paksha as _paksha
from ..tithi import tithi_in_paksha as _in_paksha


@dataclass(frozen=True, slots=True)
class DayContext:
    date: date
    weekday: int          # Monday = 0 ... Sunday = 6
    tithi: int            # tithi at sunrise (udaya tithi), 1..30
    prev_tithi: int | None = None      # udaya tithi of the previous day
    next_tithi: int | None = None      # udaya tithi of the next day
    skipped: tuple[int, ...] = ()      # kshaya: tithis that began and ended between yesterday's sunrise and today's
    repeated: bool = False             # vriddhi: same tithi as at yesterday's sunrise

    @property
    def paksha(self) -> str:
        return _paksha(self.tithi)

    @property
    def tithi_in_paksha(self) -> int:
        return _in_paksha(self.tithi)


Predicate = Callable[[DayContext], bool]


def all_of(*preds: Predicate) -> Predicate:
    return lambda ctx: all(p(ctx) for p in preds)


def any_of(*preds: Predicate) -> Predicate:
    return lambda ctx: any(p(ctx) for p in preds)


def negate(pred: Predicate) -> Predicate:
    return lambda ctx: not pred(ctx)


def always(_: DayContext) -> bool:
    return True


def tithi_in(*numbers: int) -> Predicate:
    """Absolute tithi numbers 1..30."""
    wanted = frozenset(numbers)
    return lambda ctx: ctx.tithi in wanted


def tithi_in_paksha_in(*numbers: int) -> Predicate:
    """Tithi number within its fortnight (1..15), whichever fortnight it is."""
    wanted = frozenset(numbers)
    return lambda ctx: ctx.tithi_in_paksha in wanted


def weekday_in(*days: int) -> Predicate:
    wanted = frozenset(days)
    return lambda ctx: ctx.weekday in wanted


def paksha_is(name: str) -> Predicate:
    return lambda ctx: ctx.paksha == name


def prev_tithi_in(*numbers: int) -> Predicate:
    wanted = frozenset(numbers)
    return lambda ctx: ctx.prev_tithi in wanted


def next_tithi_in(*numbers: int) -> Predicate:
    wanted = frozenset(numbers)
    return lambda ctx: ctx.next_tithi in wanted


def skipped_any(*numbers: int) -> Predicate:
    """True when at least one of these tithis was skipped (kshaya) before this sunrise."""
    wanted = frozenset(numbers)
    return lambda ctx: bool(wanted.intersection(ctx.skipped))


def is_repeated(flag: bool = True) -> Predicate:
    return lambda ctx: ctx.repeated == flag


@dataclass(frozen=True, slots=True)
class Rating:
    label: str                 # written to the CSV, e.g. "PERFECT"
    score: int                 # higher = better; makes ratings sortable/comparable
    usable: bool               # True -> an "auspicious_time" window is computed
    tone: str                  # presentation hint: best | good | fair | plain | info | poor | bad
    description: str = ""


@dataclass(frozen=True, slots=True)
class RuleResult:
    rating: Rating
    details: dict[str, Any] = field(default_factory=dict)   # extra CSV columns


class RuleSet(Protocol):
    name: str
    title: str

    @property
    def ratings(self) -> tuple[Rating, ...]: ...

    def evaluate(self, ctx: DayContext) -> RuleResult: ...


@dataclass(frozen=True, slots=True)
class Rule:
    when: Predicate
    rating: Rating


class PredicateRuleSet:
    def __init__(self, name: str, title: str, rules: list[Rule], default: Rating,
                 details: Callable[[DayContext], dict[str, Any]] = lambda ctx: {}) -> None:
        self.name, self.title = name, title
        self._rules, self._default, self._details = tuple(rules), default, details

    @property
    def ratings(self) -> tuple[Rating, ...]:
        seen: dict[str, Rating] = {r.rating.label: r.rating for r in self._rules}
        seen.setdefault(self._default.label, self._default)
        return tuple(sorted(seen.values(), key=lambda r: r.score, reverse=True))

    def evaluate(self, ctx: DayContext) -> RuleResult:
        for rule in self._rules:
            if rule.when(ctx):
                return RuleResult(rule.rating, self._details(ctx))
        return RuleResult(self._default, self._details(ctx))
