#!/usr/bin/env python3
"""Refuse to publish a phone page whose data is empty or does not cover today.

    python scripts/check_site.py web/listen.html --min-back 10 --min-forward 100

Used by the Pages workflow: a failed check stops the deploy, so the previous (working) version stays online.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo


def load_data(html: str) -> dict:
    m = re.search(r"const DATA = (\{.*?\});\nconst \$", html, re.S)
    if not m:
        raise ValueError("no embedded DATA found in the page")
    return json.loads(m.group(1).replace("<\\/", "</"))


def check(html: str, today: date, min_back: int = 10, min_forward: int = 100) -> list[str]:
    """Return a list of problems (empty = fine)."""
    try:
        data = load_data(html)
    except Exception as exc:                                  # noqa: BLE001 - report anything unparsable
        return [f"cannot read the embedded data: {exc}"]
    tithis = data.get("tithis") or []
    if not tithis:
        return ["the page contains no tithis"]
    problems = []
    fmt = "%Y-%m-%d %H:%M:%S"
    first, last = datetime.strptime(tithis[0]["s"], fmt).date(), datetime.strptime(tithis[-1]["e"], fmt).date()
    if first > today - timedelta(days=min_back):
        problems.append(f"data starts {first}, needs to reach back to {today - timedelta(days=min_back)}")
    if last < today + timedelta(days=min_forward):
        problems.append(f"data ends {last}, needs to reach {today + timedelta(days=min_forward)}")
    numbers = [t["n"] for t in tithis]
    if any(b != a % 30 + 1 for a, b in zip(numbers, numbers[1:])):
        problems.append("tithi numbers are not consecutive 1..30")
    ends_starts = [(a["e"], b["s"]) for a, b in zip(tithis, tithis[1:])]
    if any(abs((datetime.strptime(e, fmt) - datetime.strptime(s, fmt)).total_seconds()) > 2 for e, s in ends_starts):
        problems.append("there are gaps or overlaps between consecutive tithis")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("page", type=Path)
    ap.add_argument("--min-back", type=int, default=10)
    ap.add_argument("--min-forward", type=int, default=100)
    ap.add_argument("--tz", default="Europe/Warsaw")
    args = ap.parse_args(argv)
    today = datetime.now(ZoneInfo(args.tz)).date()
    problems = check(args.page.read_text(encoding="utf-8"), today, args.min_back, args.min_forward)
    for p in problems:
        print(f"CHECK FAILED: {p}", file=sys.stderr)
    if not problems:
        print(f"ok: {args.page} covers {args.min_back} days back and {args.min_forward} days ahead of {today}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
