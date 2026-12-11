"""Static frontend export.

Renders web/template.html into one self-contained HTML file with every preset's calendar and the
tithi timeline embedded as JSON, so it opens from disk (file://) with no server and no fetch()/CORS
problems.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

import pandas as pd

from .config import Location
from .perf import timed_fn
from .rules import RuleSet

PLACEHOLDER = "/*__DATA__*/null"
TEMPLATE = Path(__file__).resolve().parent.parent / "web" / "template.html"
LISTEN_TEMPLATE = Path(__file__).resolve().parent.parent / "web" / "listen_template.html"


def _records(df: pd.DataFrame) -> list[dict]:
    # to_json handles NaN -> null and numpy scalars; round-trip gives plain JSON types
    return json.loads(df.to_json(orient="records"))


def build_payload(presets: Sequence[tuple[RuleSet, pd.DataFrame]], timeline: pd.DataFrame | None,
                  location: Location) -> dict:
    return {
        "meta": {
            "timezone": location.tz_name,
            "lat": location.lat,
            "lon": location.lon,
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        },
        "presets": [
            {
                "name": rs.name,
                "label": rs.label,
                "title": rs.title,
                "ratings": [{"label": r.label, "score": r.score, "usable": r.usable, "tone": r.tone,
                             "description": r.description} for r in rs.ratings],
                "tags": [{"name": t.name, "description": t.description} for t in rs.tags],
                "days": _records(df),
            }
            for rs, df in presets
        ],
        "tithis": _records(timeline) if timeline is not None else [],
    }


@timed_fn("export.render_page")
def render_page(presets: Sequence[tuple[RuleSet, pd.DataFrame]], timeline: pd.DataFrame | None,
                location: Location, out_path: Path | str, template: Path = TEMPLATE) -> Path:
    if not presets:
        raise ValueError("render_page needs at least one preset")
    html = template.read_text(encoding="utf-8")
    if PLACEHOLDER not in html:
        raise ValueError(f"{template} is missing the {PLACEHOLDER!r} placeholder")
    data = json.dumps(build_payload(presets, timeline, location), ensure_ascii=False).replace("</", "<\\/")
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html.replace(PLACEHOLDER, data, 1), encoding="utf-8")
    return out



def build_listen_payload(timeline: pd.DataFrame, location: Location) -> dict:
    """Minimal data for the audio page: the tithis in order, local wall-clock start/end."""
    return {
        "meta": {
            "timezone": location.tz_name,
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "first": str(timeline["tithi_start"].iloc[0]) if len(timeline) else None,
            "last": str(timeline["tithi_end"].iloc[-1]) if len(timeline) else None,
        },
        "tithis": [{"n": int(r.tithi_number), "name": r.tithi_name, "s": r.tithi_start, "e": r.tithi_end}
                   for r in timeline.itertuples()],
    }


@timed_fn("export.render_listen")
def render_listen(timeline: pd.DataFrame, location: Location, out_path: Path | str,
                  template: Path = LISTEN_TEMPLATE) -> Path:
    """The phone page (web/listen_template.html) with the tithi timeline embedded."""
    if timeline is None or not len(timeline):
        raise ValueError("render_listen needs a non-empty tithi timeline")
    html = template.read_text(encoding="utf-8")
    if PLACEHOLDER not in html:
        raise ValueError(f"{template} is missing the {PLACEHOLDER!r} placeholder")
    data = json.dumps(build_listen_payload(timeline, location), ensure_ascii=False).replace("</", "<\\/")
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html.replace(PLACEHOLDER, data, 1), encoding="utf-8")
    return out
