"""Condition language for TOML presets: ``when = { ... }`` tables -> predicates.

Keys in one table are AND-ed. Values may reference a named list from ``[sets]`` as ``"@name"``.

    tithi            1..30 or a list           udaya tithi (absolute number)
    tithi_in_paksha  1..15 or a list           number within the fortnight (both fortnights match)
    paksha           "shukla" | "krishna"
    weekday          "mon".."sun" (or full names), or a list
    prev_tithi       like tithi, for yesterday's udaya tithi
    next_tithi       like tithi, for tomorrow's udaya tithi
    skipped          tithi number(s) that were skipped (kshaya) before today's sunrise
    repeated         true/false                today's tithi is the same as yesterday's (vriddhi)
    all / any        list of conditions
    not              one condition
    always           true
"""

from __future__ import annotations

from typing import Any, Mapping

from .base import (Predicate, all_of, always, any_of, is_repeated, negate, next_tithi_in, paksha_is,
                   prev_tithi_in, skipped_any, tithi_in, tithi_in_paksha_in, weekday_in)


class PresetError(ValueError):
    """A preset file is invalid. The message says where."""


WEEKDAYS = {
    "mon": 0, "monday": 0, "tue": 1, "tuesday": 1, "wed": 2, "wednesday": 2, "thu": 3, "thursday": 3,
    "fri": 4, "friday": 4, "sat": 5, "saturday": 5, "sun": 6, "sunday": 6,
}
KNOWN_KEYS = ("tithi", "tithi_in_paksha", "paksha", "weekday", "prev_tithi", "next_tithi", "skipped",
              "repeated", "all", "any", "not", "always")


def _resolve(value: Any, sets: Mapping[str, Any], where: str) -> Any:
    if isinstance(value, str) and value.startswith("@"):
        name = value[1:]
        if name not in sets:
            raise PresetError(f"{where}: unknown set '@{name}' (defined sets: {', '.join(sets) or 'none'})")
        return sets[name]
    return value


def _ints(raw: Any, sets: Mapping[str, Any], where: str, lo: int, hi: int) -> list[int]:
    values = _resolve(raw, sets, where)
    values = list(values) if isinstance(values, (list, tuple)) else [values]
    out = []
    for v in values:
        if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
            raise PresetError(f"{where}: expected whole numbers {lo}..{hi}, got {v!r}")
        out.append(v)
    if not out:
        raise PresetError(f"{where}: list is empty")
    return out


def weekday_numbers(raw: Any, sets: Mapping[str, Any], where: str) -> list[int]:
    values = _resolve(raw, sets, where)
    values = list(values) if isinstance(values, (list, tuple)) else [values]
    out = []
    for v in values:
        key = v.strip().lower() if isinstance(v, str) else v
        if key not in WEEKDAYS:
            raise PresetError(f"{where}: unknown weekday {v!r} (use mon, tue, wed, thu, fri, sat, sun)")
        out.append(WEEKDAYS[key])
    if not out:
        raise PresetError(f"{where}: list is empty")
    return out


def compile_condition(spec: Any, sets: Mapping[str, Any], where: str = "when") -> Predicate:
    if not isinstance(spec, dict) or not spec:
        raise PresetError(f"{where}: a condition is a non-empty table such as {{ tithi = 15 }} "
                          f"(use {{ always = true }} for a catch-all)")
    preds: list[Predicate] = []
    for key, raw in spec.items():
        w = f"{where}.{key}"
        if key == "tithi":
            preds.append(tithi_in(*_ints(raw, sets, w, 1, 30)))
        elif key == "tithi_in_paksha":
            preds.append(tithi_in_paksha_in(*_ints(raw, sets, w, 1, 15)))
        elif key == "prev_tithi":
            preds.append(prev_tithi_in(*_ints(raw, sets, w, 1, 30)))
        elif key == "next_tithi":
            preds.append(next_tithi_in(*_ints(raw, sets, w, 1, 30)))
        elif key == "skipped":
            preds.append(skipped_any(*_ints(raw, sets, w, 1, 30)))
        elif key == "weekday":
            preds.append(weekday_in(*weekday_numbers(raw, sets, w)))
        elif key == "paksha":
            name = _resolve(raw, sets, w)
            if not isinstance(name, str) or name.lower() not in ("shukla", "krishna"):
                raise PresetError(f"{w}: expected \"shukla\" or \"krishna\", got {name!r}")
            preds.append(paksha_is(name.capitalize()))
        elif key == "repeated":
            if not isinstance(raw, bool):
                raise PresetError(f"{w}: expected true or false")
            preds.append(is_repeated(raw))
        elif key == "always":
            if not isinstance(raw, bool):
                raise PresetError(f"{w}: expected true or false")
            preds.append(always if raw else negate(always))
        elif key in ("all", "any"):
            if not isinstance(raw, list) or not raw:
                raise PresetError(f"{w}: expected a non-empty list of conditions")
            parts = [compile_condition(item, sets, f"{w}[{i}]") for i, item in enumerate(raw)]
            preds.append(all_of(*parts) if key == "all" else any_of(*parts))
        elif key == "not":
            preds.append(negate(compile_condition(raw, sets, w)))
        else:
            raise PresetError(f"{where}: unknown condition '{key}' (known: {', '.join(KNOWN_KEYS)})")
    return preds[0] if len(preds) == 1 else all_of(*preds)
