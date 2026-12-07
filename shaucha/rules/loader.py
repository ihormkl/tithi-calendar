"""Load rule sets from TOML files (``presets/*.toml``).

A preset is data, so you can add or edit one without touching Python. Layout (see presets/):

    [preset]
    name = "hindu"                 # file names, CLI, archive; lowercase letters, digits, - and _
    title = "Hindu shaucha"        # page heading
    label = "Hindu"                # short name on the preset switch (optional)
    default_rating = "UNFAVORABLE" # used when no [[rules]] entry matches

    [sets]                         # optional named lists, referenced as "@name"
    ideal_days = ["wed", "fri"]

    [ratings.GOOD]                 # one table per rating label
    score = 3                      # higher = better (sorting, legend order)
    usable = true                  # true -> compute the sunrise..sunset window clipped to the tithi
    tone = "good"                  # best | good | fair | poor | bad | info | plain
    description = "..."

    [[rules]]                      # ordered, FIRST match wins
    rating = "GOOD"
    when = { weekday = "@ideal_days", paksha = "shukla" }

    [[tags]]                       # every matching tag is added to the day
    name = "Full moon"
    when = { tithi = 15 }

    [[columns]]                    # extra CSV columns
    name = "tithi_favorable"       #   boolean from a condition
    when = { tithi = 3 }

    [[columns]]
    name = "weekday_status"        #   or a label from ordered cases
    cases = [ { when = { weekday = "wed" }, value = "IDEAL" } ]
    default = "OTHER"              #   (optional)

Condition language: see conditions.py.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any, Callable

from ..config import PRESETS_DIR
from .base import (DayContext, Predicate, PredicateRuleSet, Rating, RESERVED_COLUMNS, Rule, RuleSet, Tag)
from .conditions import PresetError, compile_condition

TONES = ("best", "good", "fair", "poor", "bad", "info", "plain")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


def default_presets_dir() -> Path:
    return Path(PRESETS_DIR)


def _table(value: Any, where: str) -> dict:
    if not isinstance(value, dict):
        raise PresetError(f"{where}: expected a table")
    return value


def _only_keys(table: dict, allowed: tuple[str, ...], where: str) -> None:
    unknown = [k for k in table if k not in allowed]
    if unknown:
        raise PresetError(f"{where}: unknown key(s) {', '.join(map(repr, unknown))} (allowed: {', '.join(allowed)})")


def _string(table: dict, key: str, where: str, required: bool = True, default: str | None = None) -> str | None:
    if key not in table:
        if required:
            raise PresetError(f"{where}: missing '{key}'")
        return default
    if not isinstance(table[key], str) or not table[key].strip():
        raise PresetError(f"{where}.{key}: expected a non-empty string")
    return table[key]


def parse_preset(text: str, source: str = "<preset>") -> PredicateRuleSet:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise PresetError(f"{source}: invalid TOML: {exc}") from None
    try:
        return _build(data)
    except PresetError as exc:
        raise PresetError(f"{source}: {exc}") from None


def load_preset(path: Path | str) -> PredicateRuleSet:
    path = Path(path)
    return parse_preset(path.read_text(encoding="utf-8"), str(path))


def load_presets(directory: Path | str | None = None) -> dict[str, RuleSet]:
    """All ``*.toml`` presets in a directory, keyed by preset name (sorted)."""
    directory = Path(directory) if directory else default_presets_dir()
    if not directory.is_dir():
        raise PresetError(f"presets directory not found: {directory}")
    out: dict[str, RuleSet] = {}
    for path in sorted(directory.glob("*.toml")):
        rs = load_preset(path)
        if rs.name in out:
            raise PresetError(f"{path}: duplicate preset name {rs.name!r}")
        out[rs.name] = rs
    if not out:
        raise PresetError(f"no *.toml presets in {directory}")
    return out


def get_ruleset(name: str, directory: Path | str | None = None) -> RuleSet:
    presets = load_presets(directory)
    try:
        return presets[name]
    except KeyError:
        raise PresetError(f"unknown preset {name!r}; available: {', '.join(presets)}") from None


# ---------------------------------------------------------------------------------------------

def _build(data: dict) -> PredicateRuleSet:
    _only_keys(data, ("preset", "sets", "ratings", "rules", "tags", "columns"), "top level")
    meta = _table(data.get("preset", {}), "[preset]")
    _only_keys(meta, ("name", "title", "label", "default_rating"), "[preset]")
    name = _string(meta, "name", "[preset]")
    if not NAME_RE.match(name):
        raise PresetError("[preset].name: use lowercase letters, digits, '-' and '_'")
    title = _string(meta, "title", "[preset]")
    label = _string(meta, "label", "[preset]", required=False)

    sets = _table(data.get("sets", {}), "[sets]")

    ratings: dict[str, Rating] = {}
    for label_, spec in _table(data.get("ratings", {}), "[ratings]").items():
        where = f"[ratings.{label_}]"
        spec = _table(spec, where)
        _only_keys(spec, ("score", "usable", "tone", "description"), where)
        score, usable, tone = spec.get("score"), spec.get("usable", False), spec.get("tone", "plain")
        if isinstance(score, bool) or not isinstance(score, int):
            raise PresetError(f"{where}.score: expected a whole number")
        if not isinstance(usable, bool):
            raise PresetError(f"{where}.usable: expected true or false")
        if tone not in TONES:
            raise PresetError(f"{where}.tone: {tone!r} is not one of {', '.join(TONES)}")
        ratings[label_] = Rating(label_, score, usable, tone, str(spec.get("description", "")))
    if not ratings:
        raise PresetError("[ratings]: define at least one rating")
    scores = [r.score for r in ratings.values()]
    if len(set(scores)) != len(scores):
        raise PresetError("[ratings]: scores must be unique so the ordering is unambiguous")

    default = _string(meta, "default_rating", "[preset]")
    if default not in ratings:
        raise PresetError(f"[preset].default_rating: {default!r} is not defined under [ratings]")

    rules: list[Rule] = []
    for i, spec in enumerate(data.get("rules", [])):
        where = f"[[rules]] #{i + 1}"
        spec = _table(spec, where)
        _only_keys(spec, ("rating", "when"), where)
        rating = _string(spec, "rating", where)
        if rating not in ratings:
            raise PresetError(f"{where}.rating: {rating!r} is not defined under [ratings]")
        if "when" not in spec:
            raise PresetError(f"{where}: missing 'when'")
        rules.append(Rule(compile_condition(spec["when"], sets, f"{where}.when"), ratings[rating]))

    tags: list[Tag] = []
    for i, spec in enumerate(data.get("tags", [])):
        where = f"[[tags]] #{i + 1}"
        spec = _table(spec, where)
        _only_keys(spec, ("name", "when", "description"), where)
        if "when" not in spec:
            raise PresetError(f"{where}: missing 'when'")
        tags.append(Tag(_string(spec, "name", where), compile_condition(spec["when"], sets, f"{where}.when"),
                        str(spec.get("description", ""))))

    columns = _columns(data.get("columns", []), sets)

    def details(ctx: DayContext) -> dict[str, Any]:
        return {col: fn(ctx) for col, fn in columns}

    return PredicateRuleSet(name, title, rules, ratings[default], details, tags, label,
                            extra_ratings=tuple(ratings.values()))


def _columns(specs: list, sets: dict) -> list[tuple[str, Callable[[DayContext], Any]]]:
    out: list[tuple[str, Callable[[DayContext], Any]]] = []
    seen: set[str] = set()
    for i, spec in enumerate(specs):
        where = f"[[columns]] #{i + 1}"
        spec = _table(spec, where)
        _only_keys(spec, ("name", "when", "cases", "default"), where)
        name = _string(spec, "name", where)
        if name in RESERVED_COLUMNS or name in seen:
            raise PresetError(f"{where}.name: {name!r} is reserved or duplicated")
        seen.add(name)
        if ("when" in spec) == ("cases" in spec):
            raise PresetError(f"{where}: give either 'when' (true/false column) or 'cases' (label column)")
        if "when" in spec:
            pred = compile_condition(spec["when"], sets, f"{where}.when")
            out.append((name, lambda ctx, pred=pred: bool(pred(ctx))))
            continue
        cases = spec["cases"]
        if not isinstance(cases, list) or not cases:
            raise PresetError(f"{where}.cases: expected a non-empty list")
        compiled: list[tuple[Predicate, Any]] = []
        for j, case in enumerate(cases):
            cw = f"{where}.cases[{j}]"
            case = _table(case, cw)
            _only_keys(case, ("when", "value"), cw)
            if "when" not in case or "value" not in case:
                raise PresetError(f"{cw}: needs 'when' and 'value'")
            compiled.append((compile_condition(case["when"], sets, f"{cw}.when"), case["value"]))
        fallback = spec.get("default")

        def label_column(ctx, compiled=compiled, fallback=fallback):
            for pred, value in compiled:
                if pred(ctx):
                    return value
            return fallback

        out.append((name, label_column))
    return out
