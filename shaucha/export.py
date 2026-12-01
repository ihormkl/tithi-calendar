"""Static frontend export (README #5).

Renders web/template.html into one self-contained HTML file with the calendar embedded as JSON,
so it opens from disk (file://) with no server and no fetch()/CORS problems.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .config import Location
from .perf import timed_fn
from .rules import RuleSet

PLACEHOLDER = "/*__DATA__*/null"
TEMPLATE = Path(__file__).resolve().parent.parent / "web" / "template.html"


def build_payload(df: pd.DataFrame, ruleset: RuleSet, location: Location) -> dict:
    return {
        "meta": {
            "ruleset": ruleset.name,
            "title": ruleset.title,
            "timezone": location.tz_name,
            "lat": location.lat,
            "lon": location.lon,
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "ratings": [
                {"label": r.label, "score": r.score, "usable": r.usable, "tone": r.tone,
                 "description": r.description}
                for r in ruleset.ratings
            ],
        },
        # to_json handles NaN -> null and numpy scalars; round-trip gives plain JSON types
        "days": json.loads(df.to_json(orient="records")),
    }


@timed_fn("export.render_html")
def render_html(df: pd.DataFrame, ruleset: RuleSet, location: Location, out_path: Path | str,
                template: Path = TEMPLATE) -> Path:
    html = template.read_text(encoding="utf-8")
    if PLACEHOLDER not in html:
        raise ValueError(f"{template} is missing the {PLACEHOLDER!r} placeholder")
    data = json.dumps(build_payload(df, ruleset, location), ensure_ascii=False).replace("</", "<\\/")
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html.replace(PLACEHOLDER, data, 1), encoding="utf-8")
    return out
