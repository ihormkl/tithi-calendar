"""Tithi astronomy: Moon-Sun elongation and exact tithi boundaries.

Design notes (see review in the PR/README):
* Tithi depends only on the *difference* Moon - Sun. Applying the Lahiri ayanamsa to both
  bodies (as the old code did) cancels out, so we use plain apparent geocentric longitudes.
  (Sidereal longitudes become relevant for nakshatra, not for tithi.)
* Boundaries are found with Newton's method using the real relative speed from the
  ephemeris - ~4 evaluations instead of an hourly scan + 15 bisections, and sub-second exact.
* The ephemeris is injected (``EphemerisProvider``) so the solver is testable without
  Swiss Ephemeris files.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

TITHI_ARC = 12.0
MEAN_RELATIVE_SPEED = 12.190749  # deg/day, mean synodic rate; only used for first guesses


class ConvergenceError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class Positions:
    sun_lon: float
    sun_speed: float   # deg/day
    moon_lon: float
    moon_speed: float  # deg/day


class EphemerisProvider(Protocol):
    name: str

    def positions(self, jd: float) -> Positions: ...


class SwissEphemeris:
    """Adapter over pyswisseph. Falls back to the built-in Moshier ephemeris if no
    Swiss Ephemeris files are found (accuracy is still far better than a second of tithi time)."""

    name = "swisseph"

    def __init__(self, ephe_path: str = "") -> None:
        import swisseph as swe  # imported lazily so tests can run without it

        self._swe = swe
        swe.set_ephe_path(ephe_path)
        self._flags = swe.FLG_SWIEPH | swe.FLG_SPEED

    def positions(self, jd: float) -> Positions:
        swe = self._swe
        sun, _ = swe.calc_ut(jd, swe.SUN, self._flags)
        moon, _ = swe.calc_ut(jd, swe.MOON, self._flags)
        return Positions(sun[0], sun[3], moon[0], moon[3])

    def backend_in_use(self, jd: float) -> str:
        """'SWIEPH' (files found), 'MOSEPH' (fallback) or 'JPLEPH'."""
        swe = self._swe
        _, retflag = swe.calc_ut(jd, swe.MOON, self._flags)
        if retflag & swe.FLG_JPLEPH:
            return "JPLEPH"
        if retflag & swe.FLG_SWIEPH:
            return "SWIEPH"
        if retflag & swe.FLG_MOSEPH:
            return "MOSEPH"
        return f"UNKNOWN({retflag})"


def wrap180(angle: float) -> float:
    """Map any angle to [-180, 180)."""
    return (angle + 180.0) % 360.0 - 180.0


@dataclass(frozen=True, slots=True)
class TithiSpan:
    number: int      # 1..30
    start_jd: float
    end_jd: float


class TithiEngine:
    def __init__(self, ephemeris: EphemerisProvider) -> None:
        self.eph = ephemeris

    def elongation(self, jd: float) -> float:
        """Moon minus Sun, degrees in [0, 360)."""
        p = self.eph.positions(jd)
        return (p.moon_lon - p.sun_lon) % 360.0

    def tithi_at(self, jd: float) -> int:
        return min(30, int(self.elongation(jd) // TITHI_ARC) + 1)

    def solve_crossing(self, target_angle: float, guess_jd: float,
                       tol_seconds: float = 0.01, max_iter: int = 30) -> float:
        """JD at which elongation equals ``target_angle``, starting near ``guess_jd`` (within ~a day)."""
        jd = guess_jd
        tol = tol_seconds / 86400.0
        for _ in range(max_iter):
            p = self.eph.positions(jd)
            error = wrap180((p.moon_lon - p.sun_lon) - target_angle)
            speed = p.moon_speed - p.sun_speed
            if speed <= 0:
                raise ConvergenceError(f"non-positive relative speed {speed} at JD {jd}")
            step = error / speed
            jd -= step
            if abs(step) < tol:
                return jd
        raise ConvergenceError(f"no convergence for angle {target_angle} near JD {guess_jd}")

    def tithi_bounds(self, jd: float) -> TithiSpan:
        """The tithi in force at ``jd`` with its exact start and end."""
        e = self.elongation(jd)
        number = min(30, int(e // TITHI_ARC) + 1)
        start_angle = (number - 1) * TITHI_ARC
        end_angle = (number * TITHI_ARC) % 360.0
        start = self.solve_crossing(start_angle, jd - (e - start_angle) / MEAN_RELATIVE_SPEED)
        end = self.solve_crossing(end_angle, jd + (number * TITHI_ARC - e) / MEAN_RELATIVE_SPEED)
        return TithiSpan(number, start, end)
