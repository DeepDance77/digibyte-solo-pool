"""DigiByte-Einheiten.

Verifiziert in DigiByte Core 9.26.7 (consensus/amount.h): COIN = 100_000_000
(8 Dezimalstellen, wie Bitcoin).
"""
from __future__ import annotations

COIN = 100_000_000
CENT = 1_000_000
DECIMALS = 8


def format_dgb(units: int) -> str:
    """Einheiten -> DGB-Text ohne Rundungsfehler, z. B. 50_00000000 -> '50'."""
    if not isinstance(units, int) or isinstance(units, bool):
        raise TypeError("units must be int")
    sign = "-" if units < 0 else ""
    whole, frac = divmod(abs(units), COIN)
    if frac == 0:
        return f"{sign}{whole}"
    return f"{sign}{whole}.{frac:0{DECIMALS}d}".rstrip("0")


def parse_dgb(text: str) -> int:
    """DGB-Text -> Einheiten. Mehr als 6 Nachkommastellen sind ein Fehler."""
    t = text.strip()
    neg = t.startswith("-")
    if neg:
        t = t[1:]
    if not t or t.count(".") > 1 or not t.replace(".", "").isdigit():
        raise ValueError(f"invalid DGB amount: {text!r}")
    whole, _, frac = t.partition(".")
    if len(frac) > DECIMALS:
        raise ValueError("too many decimal places (max 8)")
    value = int(whole or "0") * COIN + int((frac + "0" * DECIMALS)[:DECIMALS])
    return -value if neg else value
