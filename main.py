#!/usr/bin/env python3
"""Shaucha panchang CLI: build the hygiene calendar, archive it, render the web page.

    python main.py                       # 60 days from today -> CSV + archive + web/index.html
    python main.py --days 120 --profile  # also print where the time went
    python main.py --ruleset buddhist --no-html
"""

from __future__ import annotations

import argparse
import logging
from datetime import date, datetime
from pathlib import Path

from shaucha.archive import RollingArchive, archive_path
from shaucha.astro import SwissEphemeris, TithiEngine
from shaucha.builder import build_calendar
from shaucha.config import ARCHIVE_DIR, DATA_DIR, SWISSEPH_PATH, Location
from shaucha.export import render_html
from shaucha.perf import REGISTRY
from shaucha.rules import get_ruleset, load_presets
from shaucha.sun import SkyfieldSun

log = logging.getLogger("shaucha")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Vedic hygiene calendar (tithi + weekday at sunrise)")
    p.add_argument("--days", type=int, default=60, help="number of days to calculate (default 60)")
    p.add_argument("--start", type=date.fromisoformat, help="first day, YYYY-MM-DD (default: today, local)")
    p.add_argument("--ruleset", choices=sorted(load_presets()), default="hindu")
    p.add_argument("-o", "--output", type=Path, default=Path("hygiene_calendar.csv"))
    p.add_argument("--html", type=Path, default=Path("web/index.html"), help="static page to render")
    p.add_argument("--no-html", action="store_true")
    p.add_argument("--archive-dir", type=Path, default=ARCHIVE_DIR)
    p.add_argument("--no-archive", action="store_true")
    p.add_argument("--keep-days", type=int, default=365, help="archive retention of past days")
    p.add_argument("--profile", action="store_true", help="print timing table at the end")
    p.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    return p.parse_args(argv)


def run(argv: list[str] | None = None, *, engine: TithiEngine | None = None, sun=None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=args.log_level, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")

    location = Location.from_env()
    ruleset = get_ruleset(args.ruleset)
    engine = engine or TithiEngine(SwissEphemeris(SWISSEPH_PATH))
    sun = sun or SkyfieldSun(DATA_DIR)
    today = datetime.now(location.tz).date()
    start = args.start or today

    df = build_calendar(start=start, days=args.days, location=location, ruleset=ruleset, engine=engine, sun=sun)
    df.to_csv(args.output, index=False, encoding="utf-8")
    log.info("wrote %s (%d days, %s)", args.output, len(df), ruleset.name)

    if not args.no_archive:
        archive = RollingArchive(archive_path(ruleset.name, location, args.archive_dir), args.keep_days)
        archive.update(df, today=today)             # logs its own stats

    if not args.no_html:
        log.info("wrote %s", render_html(df, ruleset, location, args.html))

    if args.profile:
        print("\n" + REGISTRY.report())
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
