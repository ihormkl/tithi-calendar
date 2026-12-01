# Shaucha Panchang

Vedic hygiene calendar: for every day it finds the **tithi at sunrise** (udaya tithi) and the
**weekday that begins at sunrise**, rates the day with a pluggable rule set, and computes the
usable daylight window. Output: CSV, a rolling archive, and a static web page.

## Quick start

```bash
uv sync            # or: pip install -e . pytest
python main.py                         # 60 days from today -> hygiene_calendar.csv, archive/, web/index.html
python main.py --days 120 --profile    # also prints where the time went
python main.py --ruleset buddhist --no-html
open web/index.html                    # works from disk, no server needed
```

First run downloads `de421.bsp` (~17 MB) into `data/`. Location comes from the same env vars as before:
`LOCATION_LAT`, `LOCATION_LON`, `LOCATION_TZ` (default Warsaw).

## Layout

| Path | Purpose |
|---|---|
| `main.py` | CLI wiring only |
| `shaucha/astro.py` | Moon-Sun elongation, exact tithi boundaries (Newton solver), ephemeris adapter |
| `shaucha/sun.py` | Sunrise/sunset for a date range (skyfield, kernel loaded once) |
| `shaucha/builder.py` | One row per civil day; vriddhi / kshaya detection |
| `shaucha/rules/` | Predicate toolkit + `hindu.py`, `buddhist.py` rule sets |
| `shaucha/archive.py` | Rolling archive |
| `shaucha/perf.py` | Timing instrumentation |
| `shaucha/coverage.py` | Ephemeris date-range guard |
| `shaucha/export.py`, `web/template.html` | Static frontend |
| `tests/` | `pytest`; real-ephemeris tests skip themselves if the libraries/kernel are missing |

## Output columns

The original 11 columns keep their names and order; new ones follow.
`date`, `tithi_number`, `tithi_phase`, `tithi_start`, `tithi_end`, `udaya_sunrise`, `following_sunset`,
`tithi_favorable`, `weekday`, `weekday_status`, `overall_rating`, `auspicious_time`, then
`tithi_name`, `tithi_repeated` (vriddhi: same tithi as yesterday's sunrise), `skipped_tithis`
(kshaya: began and ended between sunrises), `rating_score`, `ruleset`.
Rule-set specific columns (`tithi_favorable`, `weekday_status` for Hindu; `uposatha` for Buddhist) come from the rule set.

## Rule sets

A rule set is an ordered list of `(predicate, rating)`; the first match wins (`shaucha/rules/base.py`).
To tune the Hindu matrix edit the constants at the top of `rules/hindu.py` (favorable tithis, weekday groups,
scores). The sets are tradition-dependent (sources disagree about Ekadashi, Monday, Saturday), so they are data, not code.
`tests/test_rules.py` pins the Hindu set to a verbatim copy of the original `if/elif` logic - if you change the rules on
purpose, update that test.

To add a tradition: create `rules/<name>.py` building a `PredicateRuleSet`, register it in `rules/__init__.py`.
The Buddhist set is a skeleton (uposatha days only).

## Rolling archive

`archive/<ruleset>_<lat>_<lon>.csv`, updated on every run: past days are **frozen**, today and future days are
**refreshed**, days older than `--keep-days` (365) are pruned. Writes are atomic.

## Profiling

`--profile` prints a table sorted by total time; `--log-level DEBUG` logs each call. Use
`from shaucha.perf import timed, timed_fn` to instrument more code.

## Tests

```bash
pytest
```

`tests/test_real_ephemeris.py` needs pyswisseph (and skyfield + `data/de421.bsp` for two of its tests); it checks known
new/full moons, the project's own CSV values, the ephemeris backend and the kernel's date coverage.

## Not modelled (yet)

Nakshatra (needs sidereal longitude), Rahu Kala, Vishti/Bhadra karana, sankranti and eclipse days, and rating by
the tithi *at the time of the act* instead of at sunrise.
