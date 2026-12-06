"""Day-count fractions (exact Decimal arithmetic)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import Enum


class DayCount(str, Enum):
    ACT_360 = "ACT/360"
    ACT_365F = "ACT/365F"
    THIRTY_360 = "30/360"        # ISDA / "bond basis"
    THIRTY_E_360 = "30E/360"     # Eurobond basis
    ACT_ACT_ISDA = "ACT/ACT-ISDA"
    ACT_ACT_ICMA = "ACT/ACT-ICMA"


def _is_leap(y: int) -> bool:
    return y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)


def _days_30_360(d1: date, d2: date, euro: bool) -> int:
    dd1, dd2 = d1.day, d2.day
    if euro:
        dd1 = min(dd1, 30)
        dd2 = min(dd2, 30)
    else:
        if dd1 == 31:
            dd1 = 30
        if dd2 == 31 and dd1 == 30:
            dd2 = 30
    return 360 * (d2.year - d1.year) + 30 * (d2.month - d1.month) + (dd2 - dd1)


def year_fraction(dc: DayCount, d1: date, d2: date, *, lattice=None, freq: int | None = None) -> Decimal:
    """Year fraction from d1 to d2.

    ACT/ACT-ICMA needs `lattice` (ascending notional coupon dates covering
    [d1, d2]) and `freq`; irregular (stub) periods are split along the lattice,
    per ICMA Rule 251, so a regular period is exactly 1/freq.
    """
    if d2 < d1:
        raise ValueError(f"end {d2} precedes start {d1}")
    if d1 == d2:
        return Decimal(0)
    days = (d2 - d1).days
    if dc is DayCount.ACT_360:
        return Decimal(days) / 360
    if dc is DayCount.ACT_365F:
        return Decimal(days) / 365
    if dc is DayCount.THIRTY_360:
        return Decimal(_days_30_360(d1, d2, False)) / 360
    if dc is DayCount.THIRTY_E_360:
        return Decimal(_days_30_360(d1, d2, True)) / 360
    if dc is DayCount.ACT_ACT_ISDA:
        if d1.year == d2.year:
            return Decimal(days) / (366 if _is_leap(d1.year) else 365)
        tail1 = (date(d1.year + 1, 1, 1) - d1).days
        head2 = (d2 - date(d2.year, 1, 1)).days
        return (Decimal(tail1) / (366 if _is_leap(d1.year) else 365)
                + (d2.year - d1.year - 1)
                + Decimal(head2) / (366 if _is_leap(d2.year) else 365))
    if dc is DayCount.ACT_ACT_ICMA:
        if lattice is None or not freq:
            raise ValueError("ACT/ACT-ICMA requires lattice and freq")
        if lattice[0] > d1 or lattice[-1] < d2:
            raise ValueError("lattice does not cover the requested interval")
        total = Decimal(0)
        for a, b in zip(lattice, lattice[1:]):
            overlap = (min(d2, b) - max(d1, a)).days
            if overlap > 0:
                total += Decimal(overlap) / (Decimal(freq) * (b - a).days)
        return total
    raise ValueError(dc)
