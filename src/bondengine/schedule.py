"""Coupon schedule generation (backward from maturity, stubs, EOM, BDC)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .dates import BusinessDayConvention, Calendar, add_months, is_eom


@dataclass(frozen=True)
class Period:
    start: date      # unadjusted accrual start
    end: date        # unadjusted accrual end (= coupon date)
    pay: date        # business-day-adjusted payment date
    regular: bool    # lies on the maturity-anchored coupon lattice


@dataclass(frozen=True)
class Schedule:
    periods: tuple
    lattice: tuple   # ascending notional coupon dates (extends back to <= issue)


def build_schedule(issue: date, maturity: date, freq: int, *, first_coupon: date | None,
                   eom: bool, bdc: BusinessDayConvention, cal: Calendar) -> Schedule:
    if freq not in (1, 2, 4, 12):
        raise ValueError("freq must be 1, 2, 4 or 12")
    if not issue < maturity:
        raise ValueError("issue must precede maturity")
    if first_coupon is not None and not issue < first_coupon <= maturity:
        raise ValueError("first_coupon must lie in (issue, maturity]")
    step = 12 // freq
    eom_flag = eom and is_eom(maturity)
    lat = [maturity]
    k = 1
    while lat[-1] > issue:
        lat.append(add_months(maturity, -step * k, anchor_day=maturity.day, eom=eom_flag))
        k += 1
    lattice = tuple(reversed(lat))
    limit = first_coupon or issue
    inner = [d for d in lattice if limit < d < maturity]
    nodes = [issue]
    if first_coupon is not None and first_coupon < maturity:
        nodes.append(first_coupon)
    nodes += inner + [maturity]
    lset = set(lattice)
    periods = tuple(
        Period(a, b, cal.adjust(b, bdc), a in lset and b in lset)
        for a, b in zip(nodes, nodes[1:])
    )
    return Schedule(periods, lattice)
