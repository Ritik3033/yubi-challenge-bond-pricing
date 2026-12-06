"""Term-sheet model and deterministic cash-flow generation.

All amounts are expressed per 100 of ORIGINAL face value.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from functools import lru_cache

from .daycount import DayCount, year_fraction
from .dates import BusinessDayConvention, get_calendar
from .schedule import Schedule, build_schedule

HUNDRED = Decimal(100)


@dataclass(frozen=True)
class Bond:
    id: str
    coupon: Decimal                      # annual rate as a fraction, e.g. 0.0718
    freq: int                            # coupons per year: 1, 2, 4, 12
    issue: date
    maturity: date
    day_count: DayCount
    bdc: BusinessDayConvention = BusinessDayConvention.MODIFIED_FOLLOWING
    calendar: str = "WEEKENDS"
    eom: bool = False
    first_coupon: date | None = None
    settlement_days: int = 1
    redemption: Decimal = HUNDRED        # % of principal repaid (premium/discount)
    amortization: tuple = ()             # ((date, fraction_of_original_face), ...)

    def __post_init__(self):
        for v in (self.coupon, self.redemption):
            if not v.is_finite():
                raise ValueError("non-finite number in term sheet")
        if self.coupon < 0:
            raise ValueError("negative coupon")
        if not self.redemption > 0:
            raise ValueError("redemption must be positive")
        if self.settlement_days < 0:
            raise ValueError("settlement_days must be >= 0")


@dataclass(frozen=True)
class CashFlow:
    accrual_start: date
    accrual_end: date
    pay_date: date
    outstanding: Decimal    # principal outstanding during the period (per 100 original)
    interest: Decimal
    principal: Decimal      # cash principal incl. redemption premium
    regular: bool

    @property
    def total(self) -> Decimal:
        return self.interest + self.principal


@dataclass(frozen=True)
class Prepared:
    bond: Bond
    schedule: Schedule
    flows: tuple


def period_yf(bond: Bond, sched: Schedule, d1: date, d2: date) -> Decimal:
    return year_fraction(bond.day_count, d1, d2, lattice=sched.lattice, freq=bond.freq)


@lru_cache(maxsize=65536)
def prepare(bond: Bond) -> Prepared:
    """Build and cache schedule + cash flows. Pure function of the term sheet."""
    cal = get_calendar(bond.calendar)
    sched = build_schedule(bond.issue, bond.maturity, bond.freq, first_coupon=bond.first_coupon,
                           eom=bond.eom, bdc=bond.bdc, cal=cal)
    ends = {p.end for p in sched.periods[:-1]}
    amort = {}
    for d, frac in bond.amortization:
        if d not in ends:
            raise ValueError(f"amortization date {d} is not an interior coupon date")
        if not 0 < frac <= 1 or d in amort:
            raise ValueError("bad amortization entry")
        amort[d] = frac
    if sum(amort.values()) >= 1:
        raise ValueError("amortization must leave a positive balloon at maturity")

    out = HUNDRED
    flows = []
    last = len(sched.periods) - 1
    prem = bond.redemption / HUNDRED
    for i, p in enumerate(sched.periods):
        interest = out * bond.coupon * period_yf(bond, sched, p.start, p.end)
        repay = out if i == last else HUNDRED * amort.get(p.end, Decimal(0))
        flows.append(CashFlow(p.start, p.end, p.pay, out, interest, repay * prem, p.regular))
        out -= repay
    return Prepared(bond, sched, tuple(flows))
