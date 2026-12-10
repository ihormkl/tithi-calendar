import json
import re

from shaucha.astro import TithiEngine
from shaucha.builder import build_calendar, build_tithi_timeline
from shaucha.config import Location
from shaucha.export import PLACEHOLDER, build_payload, render_page
from shaucha.rules import get_ruleset
from datetime import date

from .fakes import FixedSun, MeeusEphemeris

HINDU_SHAUCHA, BUDDHIST_UPOSATHA = get_ruleset("hindu"), get_ruleset("buddhist")


def frame(ruleset=HINDU_SHAUCHA, days=40):
    return build_calendar(start=date(2026, 10, 26), days=days, location=Location(), ruleset=ruleset,
                          engine=TithiEngine(MeeusEphemeris()), sun=FixedSun())


def timeline(days=40):
    return build_tithi_timeline(start=date(2026, 10, 26), days=days, location=Location(),
                                engine=TithiEngine(MeeusEphemeris()), sun=FixedSun())


def test_payload_is_plain_json_with_nulls():
    payload = build_payload([(HINDU_SHAUCHA, frame()), (BUDDHIST_UPOSATHA, frame(BUDDHIST_UPOSATHA))],
                            timeline(), Location())
    text = json.dumps(payload)                       # must not choke on numpy / NaN
    assert "NaN" not in text
    hindu, buddhist = payload["presets"]
    assert (hindu["name"], hindu["label"]) == ("hindu", "Hindu") and buddhist["name"] == "buddhist"
    assert len(hindu["days"]) == 40 and any(d["auspicious_time"] is None for d in hindu["days"])
    assert hindu["ratings"][0]["label"] == "PERFECT"
    assert [t["name"] for t in buddhist["tags"]][:2] == ["Full moon uposatha", "New moon uposatha"]
    assert any(d["tags"] for d in buddhist["days"]) and not any(d.get("tags") for d in hindu["days"])
    assert payload["tithis"] and any(t["kshaya"] for t in payload["tithis"])


def test_render_embeds_data_and_is_self_contained(tmp_path):
    out = render_page([(HINDU_SHAUCHA, frame())], timeline(), Location(), tmp_path / "web" / "index.html")
    html = out.read_text(encoding="utf-8")
    assert PLACEHOLDER not in html
    blob = re.search(r"const DATA = (\{.*?\});\nconst \$", html, re.S).group(1)
    data = json.loads(blob.replace("<\\/", "</"))
    assert data["presets"][0]["name"] == "hindu" and data["tithis"]
    assert "http://" not in html and "https://" not in html      # no external requests


def test_page_has_list_view_only_data_it_needs(tmp_path):
    html = render_page([(HINDU_SHAUCHA, frame())], timeline(), Location(), tmp_path / "i.html").read_text(encoding="utf-8")
    assert 'id="view-list"' in html and 'data-v="list"' in html and "nowWall" in html


def test_page_without_timeline(tmp_path):
    out = render_page([(BUDDHIST_UPOSATHA, frame(BUDDHIST_UPOSATHA, 10))], None, Location(), tmp_path / "b.html")
    assert "UPOSATHA" in out.read_text(encoding="utf-8")
