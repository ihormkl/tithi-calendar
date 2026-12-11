#!/usr/bin/env python3
"""Shaucha panchang CLI: build the calendars, the tithi timeline, the archive and the web page.

    python main.py                           # 60 days from today, every preset in presets/
    python main.py --presets hindu           # only some presets
    python main.py --days 120 --profile      # also print where the time went
    python main.py --presets-dir ~/my-presets --no-html
"""

from __future__ import annotations

import argparse
import logging
from datetime import date, datetime
from pathlib import Path

from shaucha.archive import RollingArchive, archive_path
from shaucha.astro import SwissEphemeris, TithiEngine
from shaucha.builder import build_tithi_timeline, compute_day_facts, rate_days
from shaucha.config import ARCHIVE_DIR, DATA_DIR, SWISSEPH_PATH, Location, PRESETS_DIR
from shaucha.export import render_listen, render_page
from shaucha.perf import REGISTRY
from shaucha.rules import PresetError, load_presets
from shaucha.sun import SkyfieldSun

log = logging.getLogger("shaucha")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Vedic hygiene calendar (tithi + weekday at sunrise)")
    p.add_argument("--days", type=int, default=60, help="number of days to calculate (default 60)")
    p.add_argument("--start", type=date.fromisoformat, help="first day, YYYY-MM-DD (default: today, local)")
    p.add_argument("--presets", nargs="+", metavar="NAME", help="preset names to use (default: all in the presets dir)")
    p.add_argument("--presets-dir", type=Path, default=PRESETS_DIR, help="folder with *.toml presets")
    p.add_argument("--output-dir", type=Path, default=Path("output"),
                   help="calendar_<preset>.csv and tithi_timeline.csv go here")
    p.add_argument("--html", type=Path, default=Path("web/index.html"), help="static page to render")
    p.add_argument("--no-html", action="store_true")
    p.add_argument("--listen", type=Path, default=Path("web/listen.html"), help="phone page with spoken tithis")
    p.add_argument("--no-listen", action="store_true")
    p.add_argument("--archive-dir", type=Path, default=ARCHIVE_DIR)
    p.add_argument("--no-archive", action="store_true")
    p.add_argument("--keep-days", type=int, default=365, help="archive retention of past days")
    p.add_argument("--profile", action="store_true", help="print timing table at the end")
    p.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    return p.parse_args(argv)


def select_presets(names: list[str] | None, directory: Path) -> list:
    available = load_presets(directory)
    if not names:
        return list(available.values())
    unknown = [n for n in names if n not in available]
    if unknown:
        raise PresetError(f"unknown preset(s) {', '.join(unknown)}; available: {', '.join(available)}")
    return [available[n] for n in names]


def run(argv: list[str] | None = None, *, engine: TithiEngine | None = None, sun=None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=args.log_level, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")

    location = Location.from_env()
    try:
        presets = select_presets(args.presets, args.presets_dir)
    except PresetError as exc:
        log.error("%s", exc)
        return 2
    engine = engine or TithiEngine(SwissEphemeris(SWISSEPH_PATH))
    sun = sun or SkyfieldSun(DATA_DIR)
    today = datetime.now(location.tz).date()
    start = args.start or today
    args.output_dir.mkdir(parents=True, exist_ok=True)

    facts = compute_day_facts(start=start, days=args.days, location=location, engine=engine, sun=sun)
    frames = []
    for ruleset in presets:                        # astronomy is shared, only the rating differs
        df = rate_days(facts, location=location, ruleset=ruleset)
        out = args.output_dir / f"calendar_{ruleset.name}.csv"
        df.to_csv(out, index=False, encoding="utf-8")
        log.info("wrote %s (%d days, %s)", out, len(df), ruleset.name)
        if not args.no_archive:
            RollingArchive(archive_path(ruleset.name, location, args.archive_dir), args.keep_days).update(df, today=today)
        frames.append((ruleset, df))

    timeline = build_tithi_timeline(start=start, days=args.days, location=location, engine=engine, sun=sun)
    out = args.output_dir / "tithi_timeline.csv"
    timeline.to_csv(out, index=False, encoding="utf-8")
    log.info("wrote %s (%d tithis)", out, len(timeline))

    if not args.no_html:
        log.info("wrote %s", render_page(frames, timeline, location, args.html))

    if not args.no_listen:
        log.info("wrote %s", render_listen(timeline, location, args.listen))

    if args.profile:
        print("\n" + REGISTRY.report())
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
