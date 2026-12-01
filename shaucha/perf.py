"""Lightweight timing instrumentation (README #4).

Usage:
    with timed("builder.sun_events"):
        ...

    @timed_fn()                # label defaults to "<module>.<function>"
    def heavy(): ...

    print(REGISTRY.report())   # sorted by total time -> the bottleneck is on top

Per-call timings go to the ``shaucha.perf`` logger at DEBUG level; the aggregated
table is what you normally want (``python main.py --profile``).
"""

from __future__ import annotations

import functools
import logging
import time
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Callable, Iterator, TypeVar

log = logging.getLogger("shaucha.perf")
F = TypeVar("F", bound=Callable)


@dataclass
class Stat:
    count: int = 0
    total: float = 0.0
    longest: float = 0.0


class TimingRegistry:
    def __init__(self) -> None:
        self._stats: dict[str, Stat] = {}

    def record(self, label: str, seconds: float) -> None:
        stat = self._stats.setdefault(label, Stat())
        stat.count += 1
        stat.total += seconds
        stat.longest = max(stat.longest, seconds)

    def reset(self) -> None:
        self._stats.clear()

    def rows(self) -> list[tuple[str, Stat]]:
        return sorted(self._stats.items(), key=lambda kv: kv[1].total, reverse=True)

    def report(self) -> str:
        if not self._stats:
            return "No timings recorded."
        width = max(len(label) for label in self._stats)
        lines = [f"{'stage':<{width}}  {'calls':>6}  {'total s':>9}  {'avg ms':>9}  {'max ms':>9}"]
        for label, s in self.rows():
            lines.append(
                f"{label:<{width}}  {s.count:>6}  {s.total:>9.3f}  "
                f"{s.total / s.count * 1000:>9.2f}  {s.longest * 1000:>9.2f}"
            )
        return "\n".join(lines)


REGISTRY = TimingRegistry()


@contextmanager
def timed(label: str, registry: TimingRegistry = REGISTRY) -> Iterator[None]:
    start = time.perf_counter()
    try:
        yield
    finally:
        elapsed = time.perf_counter() - start
        registry.record(label, elapsed)
        log.debug("%s took %.2f ms", label, elapsed * 1000)


def timed_fn(label: str | None = None) -> Callable[[F], F]:
    def decorator(fn: F) -> F:
        name = label or f"{fn.__module__.rsplit('.', 1)[-1]}.{fn.__qualname__}"

        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            with timed(name):
                return fn(*args, **kwargs)

        return wrapper  # type: ignore[return-value]

    return decorator
