import contextlib
import io
import shutil
from pathlib import Path

import pandas as pd

from main import run
from shaucha.astro import TithiEngine
from shaucha.config import PRESETS_DIR

from .fakes import FixedSun, MeeusEphemeris


def go(argv):
    return run(argv, engine=TithiEngine(MeeusEphemeris()), sun=FixedSun())


def test_end_to_end_all_presets(tmp_path):
    out = io.StringIO()
    argv = ["--days", "20", "--start", "2026-10-26", "--output-dir", str(tmp_path / "out"),
            "--html", str(tmp_path / "web" / "index.html"), "--listen", str(tmp_path / "web" / "listen.html"), "--archive-dir", str(tmp_path / "arch"), "--profile"]
    with contextlib.redirect_stdout(out):
        assert go(argv) == 0
    for name in ("hindu", "buddhist"):
        df = pd.read_csv(tmp_path / "out" / f"calendar_{name}.csv")
        assert len(df) == 20 and df["date"].iloc[0] == "2026-10-26" and set(df["ruleset"]) == {name}
    tl = pd.read_csv(tmp_path / "out" / "tithi_timeline.csv")
    assert {"tithi_start", "tithi_end", "kshaya", "udaya_dates"} <= set(tl.columns) and len(tl) >= 20
    html = (tmp_path / "web" / "index.html").read_text(encoding="utf-8")
    assert '"name": "hindu"' in html and '"name": "buddhist"' in html and "tithi_timeline" not in html
    assert len(list((tmp_path / "arch").glob("*_*.csv"))) == 2
    assert '"tithis"' in (tmp_path / "web" / "listen.html").read_text(encoding="utf-8")
    report = out.getvalue()
    assert "builder.tithi_bounds" in report and "builder.timeline_tithi_bounds" in report
    assert "builder.day_facts" in report


def test_select_presets_and_flags(tmp_path):
    argv = ["--days", "3", "--start", "2026-10-26", "--output-dir", str(tmp_path), "--no-html", "--no-listen",
            "--no-archive", "--archive-dir", str(tmp_path / "arch"), "--presets", "buddhist"]
    assert go(argv) == 0
    assert not (tmp_path / "arch").exists()
    assert (tmp_path / "calendar_buddhist.csv").exists() and not (tmp_path / "calendar_hindu.csv").exists()
    assert "tags" in pd.read_csv(tmp_path / "calendar_buddhist.csv").columns


def test_unknown_preset_is_a_clean_error(tmp_path):
    assert go(["--presets", "nope", "--output-dir", str(tmp_path), "--no-listen"]) == 2


def test_custom_presets_dir(tmp_path):
    custom = tmp_path / "mine"
    custom.mkdir()
    shutil.copy(Path(PRESETS_DIR) / "buddhist.toml", custom / "my_tradition.toml")
    text = (custom / "my_tradition.toml").read_text().replace('name = "buddhist"', 'name = "my-tradition"')
    (custom / "my_tradition.toml").write_text(text)
    argv = ["--days", "5", "--start", "2026-10-26", "--output-dir", str(tmp_path / "o"), "--no-html", "--no-listen",
            "--no-archive", "--presets-dir", str(custom)]
    assert go(argv) == 0 and (tmp_path / "o" / "calendar_my-tradition.csv").exists()
