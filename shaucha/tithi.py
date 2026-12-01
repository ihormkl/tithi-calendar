"""Tithi numbering and names.

Tithi n (1..30) is the 12-degree slice of Moon-Sun elongation:  (n-1)*12 <= elongation < n*12.
1..15 = Shukla (waxing, 15 = Purnima), 16..30 = Krishna (waning, 30 = Amavasya).
Amanta vs Purnimanta only changes how *months* are named, not this numbering.
"""

from __future__ import annotations

_BASE_NAMES = (
    "Pratipada", "Dwitiya", "Tritiya", "Chaturthi", "Panchami", "Shashthi", "Saptami",
    "Ashtami", "Navami", "Dashami", "Ekadashi", "Dwadashi", "Trayodashi", "Chaturdashi",
)


def paksha(n: int) -> str:
    _check(n)
    return "Shukla" if n <= 15 else "Krishna"


def tithi_in_paksha(n: int) -> int:
    """1..15 within its fortnight."""
    _check(n)
    return n if n <= 15 else n - 15


def tithi_name(n: int) -> str:
    _check(n)
    if n == 15:
        return "Purnima"
    if n == 30:
        return "Amavasya"
    return f"{paksha(n)} {_BASE_NAMES[tithi_in_paksha(n) - 1]}"


def _check(n: int) -> None:
    if not 1 <= n <= 30:
        raise ValueError(f"tithi number must be 1..30, got {n}")
