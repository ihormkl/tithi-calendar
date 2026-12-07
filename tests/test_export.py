import json
import re

from shaucha.astro import TithiEngine
from shaucha.builder import build_calendar
from shaucha.config import Location
from shaucha.export import PLACEHOLDER, build_payload, render_html
from shaucha.rules import get_ruleset
from datetime import date

from .fakes import FixedSun, MeeusEphemeris

HINDU_SHAUCHA, BUDDHIST_UPOSATHA = get_ruleset("hindu"), get_ruleset("buddhist")


def frame(ruleset=HINDU_SHAUCHA, days=40):
    return build_calendar(start=date(2026, 10, 26), days=days, location=Location(), ruleset=ruleset,
                          engine=TithiEngine(MeeusEphemeris()), sun=FixedSun())


def test_payload_is_plain_json_with_nulls():
    payload = build_payload(frame(), HINDU_SHAUCHA, Location())
    text = json.dumps(payload)                       # must not choke on numpy / NaN
    assert "NaN" not in text
    assert len(payload["days"]) == 40
    assert any(d["auspicious_time"] is None for d in payload["days"])
    assert payload["meta"]["ratings"][0]["label"] == "PERFECT"


def test_render_embeds_data_and_is_self_contained(tmp_path):
    out = render_html(frame(), HINDU_SHAUCHA, Location(), tmp_path / "web" / "index.html")
    html = out.read_text(encoding="utf-8")
    assert PLACEHOLDER not in html
    blob = re.search(r"const DATA = (\{.*?\});\nconst \$", html, re.S).group(1)
    assert json.loads(blob.replace("<\\/", "</"))["meta"]["ruleset"] == "hindu"
    assert "http://" not in html and "https://" not in html      # no external requests


def test_buddhist_export(tmp_path):
    out = render_html(frame(BUDDHIST_UPOSATHA, 10), BUDDHIST_UPOSATHA, Location(), tmp_path / "b.html")
    assert "UPOSATHA" in out.read_text(encoding="utf-8")
