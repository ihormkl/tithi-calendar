"""Runtime configuration. Env var names are unchanged from the original main.py."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Location:
    lat: float = 52.2297
    lon: float = 21.0122
    tz_name: str = "Europe/Warsaw"

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.tz_name)

    @property
    def slug(self) -> str:
        """Filesystem-safe id, so archives of different places never mix."""
        return f"{self.lat:.4f}_{self.lon:.4f}"

    @classmethod
    def from_env(cls) -> "Location":
        d = cls()
        return cls(
            lat=float(os.getenv("LOCATION_LAT", d.lat)),
            lon=float(os.getenv("LOCATION_LON", d.lon)),
            tz_name=os.getenv("LOCATION_TZ", d.tz_name),
        )


DATA_DIR = Path(os.getenv("SHAUCHA_DATA_DIR", "data"))        # skyfield de421.bsp lives here
ARCHIVE_DIR = Path(os.getenv("SHAUCHA_ARCHIVE_DIR", "archive"))
SWISSEPH_PATH = os.getenv("SWISSEPH_PATH", "")                # folder with Swiss Ephemeris files (optional)
PRESETS_DIR = Path(os.getenv("SHAUCHA_PRESETS_DIR", Path(__file__).resolve().parent.parent / "presets"))
