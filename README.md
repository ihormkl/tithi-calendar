# Shaucha Panchang

Vedic hygiene calendar: for every day it finds the **tithi at sunrise** (udaya tithi) and the
**weekday that begins at sunrise**, rates the day with a pluggable rule set, and computes the
usable daylight window. Output: CSV, a rolling archive, and a static web page.

## Quick start

```bash
uv sync            # or: pip install -e . pytest
python main.py                         # 60 days from today, every preset in presets/
python main.py --presets hindu         # only some presets
python main.py --days 120 --profile    # also prints where the time went
open web/index.html                    # works from disk, no server needed
```

First run downloads `de421.bsp` (~17 MB) into `data/`. Location comes from the env vars
`LOCATION_LAT`, `LOCATION_LON`, `LOCATION_TZ` (default Warsaw).

Outputs: `output/calendar_<preset>.csv` (one row per day), `output/tithi_timeline.csv` (one row per tithi),
`archive/<preset>_<lat>_<lon>.csv` and `web/index.html`.

## Layout

| Path | Purpose |
|---|---|
| `main.py` | CLI wiring only |
| `presets/*.toml` | **Rule sets as data**: `hindu.toml`, `buddhist.toml`, your own |
| `shaucha/astro.py` | Moon-Sun elongation, exact tithi boundaries (Newton solver), ephemeris adapter |
| `shaucha/sun.py` | Sunrise/sunset for a date range (skyfield, kernel loaded once) |
| `shaucha/builder.py` | `compute_day_facts` (astronomy, once) -> `rate_days` (per preset); `build_tithi_timeline` |
| `shaucha/rules/` | `loader.py` (TOML -> rule set), `conditions.py` (the `when = {...}` language), `base.py` |
| `shaucha/archive.py` | Rolling archive |
| `shaucha/perf.py` | Timing instrumentation |
| `shaucha/coverage.py` | Ephemeris date-range guard |
| `shaucha/export.py`, `web/template.html` | Static frontend |
| `tests/` | `pytest`; real-ephemeris tests skip themselves if the libraries/kernel are missing; `test_frontend.py` needs Playwright and skips otherwise |

## Output columns

`calendar_<preset>.csv`: `date`, `tithi_number`, `tithi_phase`, `tithi_start`, `tithi_end`, `udaya_sunrise`,
`following_sunset`, `tithi_favorable`, `weekday`, `weekday_status`, `overall_rating`, `auspicious_time`, `tags`,
`tithi_name`, `tithi_repeated` (vriddhi: same tithi as yesterday's sunrise), `skipped_tithis`
(kshaya: began and ended between sunrises), `rating_score`, `ruleset`. Columns such as `tithi_favorable` and
`weekday_status` come from the preset's `[[columns]]`, so other presets can have other columns.

`tithi_timeline.csv`: `tithi_number`, `tithi_name`, `tithi_phase`, `tithi_start`, `tithi_end`, `duration_hours`,
`udaya_dates` (dates whose sunrise falls inside; two dates = vriddhi), `kshaya` (no sunrise inside).
It starts at local midnight of the first day and runs to midnight after the last, so the first/last tithi
usually begin before / end after that range.

## Presets (TOML)

A preset is a file in `presets/`; drop in a new `*.toml` (or point `--presets-dir` / `SHAUCHA_PRESETS_DIR`
elsewhere) and it appears as a CSV, an archive and a switch on the page. Start from `presets/buddhist.toml`.

```toml
[preset]
name = "mine"                  # file names, CLI, archive
label = "Mine"                 # switch label (optional)
title = "My observance days"
default_rating = "ORDINARY"    # when no rule matches

[sets]                         # named lists, used as "@name"
quarter = [8, 23]

[ratings.SPECIAL]              # score must be unique per preset
score = 1
usable = false                 # true -> also compute a sunrise..sunset window clipped to the tithi
tone = "info"                  # best | good | fair | poor | bad | info | plain (plain = no label/colour)
description = "Special day"

[ratings.ORDINARY]
score = 0
tone = "plain"

[[rules]]                      # ordered, FIRST match decides the rating
rating = "SPECIAL"
when = { tithi = "@quarter", weekday = ["sat", "sun"] }

[[tags]]                       # unlike rules, EVERY matching tag is added
name = "Eve of full moon"
when = { next_tithi = 15 }

[[columns]]                    # optional extra CSV columns
name = "is_full_moon"
when = { tithi = 15 }
```

Conditions (`when`): keys in one table are AND-ed. `tithi` (1-30), `tithi_in_paksha` (1-15, both fortnights),
`paksha` (`"shukla"`/`"krishna"`), `weekday` (`"mon"`..`"sun"`), `prev_tithi`, `next_tithi`,
`skipped` (a kshaya tithi was skipped before today's sunrise), `repeated` (vriddhi), and `all` / `any` / `not` /
`always` for combinations. Values accept a number, a list or `"@set"`. Mistakes produce a message naming the
file, the rule and the key. `presets/hindu.toml` shows rules, sets, ratings and columns together.

Tithi numbers: 1-15 Shukla (15 = full moon), 16-30 Krishna (30 = new moon). Days are tagged by the tithi at
sunrise, so a calendar that computes lunar days differently (Thai, Sinhala, Tibetan Phugpa ...) can differ by a day.

`tests/test_rules.py` pins `hindu.toml` to a verbatim copy of the original `if/elif` logic - if you change
the Hindu rules on purpose, update that test.

## Web page

One self-contained file. Switch presets at the top. Under every week a bar shows the tithis in time order
(one column = one day, 00:00-24:00): the exact start and end of each tithi, a small tick for every sunrise,
hatching for a skipped (kshaya) tithi, arrows where a tithi continues into the next week. Click a bar to select
the day under the pointer; the side panel lists every tithi of that day with its times.

#### Full moon peak

The exact moment of the full moon (Moon exactly opposite the Sun, elongation 180 degrees) is the **end of Purnima
(tithi 15)**, so it is not a separate calculation. The calendar shows it as a small circle with the time in the day's
cell, as a circle on the tithi bar at that instant, and as "Full moon (peak)" in the day panel. In the tithi list the
Purnima row is tagged "full moon peak", and the card shows the next one. (The new moon peak is the end of tithi 30.)

### Tithi list (live)

`web/index.html#list` (or the "Tithi list" button) answers "which tithi is it now, when did it start, when does it
end, when do the next ones begin". A card shows the current tithi with a per-second countdown and progress bar,
the next two starts, and a "Copy answer" button that puts a ready sentence on the clipboard. Below, a table of
tithis in time order with the current row highlighted; at the exact moment a tithi ends the highlight moves
to the next row and the window slides on its own. "Show all" expands the whole calculated range.
The card also shows the next **full moon peak** with a countdown.
The clock follows the time zone of the calculation (`LOCATION_TZ`), not the browser's.

For screenshots or testing you can pin the clock: `web/index.html?now=2026-12-09 14:07:00#list` (wall time in
that zone; it keeps ticking from there). The range comes from `--days`; outside it the card says so.

## Phone page for listening (`listen.html`) - iPhone / GitHub Pages

A large-button page that **says** the tithi aloud in Ukrainian: *"Сьогодні двадцятий тітхі. Почався у п'ятницю,
одинадцятого грудня, о п'ятій годині одинадцять хвилин. Закінчиться у суботу, ..."*. It opens on the tithi that is
running right now; **Попередній / Наступний** step through all tithis in order (..., 29, 30, 1, 2, ...) and speak
immediately; **Слухати** repeats; **Повернутися до сьогодні** appears once you have stepped away. For other tithis the
words change accordingly ("Почнеться", "Закінчився"). When the running tithi ends, the screen moves on by itself (silently).

* **Voice and language**: the phone's own speech synthesis (Web Speech API). The page uses the first language that
  has a voice on the phone: Ukrainian, then Russian, then Polish - and then switches **everything** to it (buttons,
  labels and the spoken phrase), so a Russian voice never reads Ukrainian words. A short Ukrainian note for the
  person holding the phone explains why ("Українського голосу немає, тому все російською..."). Install the Ukrainian
  voice: Settings -> Accessibility -> Spoken Content -> Voices -> Ukrainian. Speech only starts after a tap (iOS rule).
  `?lang=ru` / `?lang=pl` / `?lang=uk` force a language (and require a voice for it).
* **Offline**: after the first visit a service worker keeps the page; it refreshes itself when online.
* **Languages**: Ukrainian, Russian and Polish packs (`UK`, `RU`, `PL` in `web/listen_template.html`): names of
  numbers, case endings, dates, times, button texts. To add one, write a pack with the same keys and add it to `LANGS`.
  The grammar of the Russian and Polish packs is pinned by tests (`tests/test_listen.py`), but only a native ear can
  judge the result: tell me what sounds wrong.
* **Testing**: `listen.html?now=2026-12-09 14:07:00` pins the clock.

### Publishing (once) and the weekly refresh

1. Repository **Settings -> Pages -> Build and deployment -> Source: GitHub Actions**.
2. Push to `main` (or run the "Build and publish" workflow by hand). `.github/workflows/pages.yml` then builds
   14 days back and 120 days ahead, **checks** the data (`scripts/check_site.py`; a bad build is not deployed, the old
   site stays online) and publishes `index.html` and `listen.html`.
3. It repeats **every Monday**. The site is at `https://<user>.github.io/<repo>/listen.html`.
4. On the iPhone, open that address in **Safari** -> Share -> **Add to Home Screen**.

Notes: GitHub pauses scheduled workflows in a repository with no activity for 60 days (it sends a notice; re-enable
under Actions, or push any commit). The data window (120 days) leaves time for that. Another place: edit the
`LOCATION_*` variables at the top of `pages.yml`.

## Rolling archive

`archive/<preset>_<lat>_<lon>.csv` (one per preset), updated on every run: past days are **frozen**, today and future days are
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
