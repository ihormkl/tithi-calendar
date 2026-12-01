import contextlib
import io
from datetime import date

import pandas as pd

from main import run
from shaucha.astro import TithiEngine

from .fakes import FixedSun, MeeusEphemeris


def test_end_to_end_csv_archive_html_and_profile(tmp_path):
    out = io.StringIO()
    argv = ["--days", "20", "--start", "2026-10-26", "--output", str(tmp_path / "cal.csv"),
            "--html", str(tmp_path / "web" / "index.html"), "--archive-dir", str(tmp_path / "arch"), "--profile"]
    with contextlib.redirect_stdout(out):
        code = run(argv, engine=TithiEngine(MeeusEphemeris()), sun=FixedSun())
    assert code == 0
    df = pd.read_csv(tmp_path / "cal.csv")
    assert len(df) == 20 and df["date"].iloc[0] == "2026-10-26"
    assert (tmp_path / "web" / "index.html").exists()
    assert len(list((tmp_path / "arch").glob("hindu_*.csv"))) == 1
    assert "builder.tithi_bounds" in out.getvalue()                  # --profile table printed


def test_no_archive_no_html_flags(tmp_path):
    argv = ["--days", "3", "--start", "2026-10-26", "--output", str(tmp_path / "c.csv"), "--no-html",
            "--no-archive", "--archive-dir", str(tmp_path / "arch"), "--ruleset", "buddhist"]
    assert run(argv, engine=TithiEngine(MeeusEphemeris()), sun=FixedSun()) == 0
    assert not (tmp_path / "arch").exists()
    assert "uposatha" in pd.read_csv(tmp_path / "c.csv").columns
