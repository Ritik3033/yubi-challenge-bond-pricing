"""Street-convention yield <-> price, accrued interest and risk.

Dirty price at yield y (compounding at coupon frequency f):
    PV = sum_j CF_j * (1 + y/f)^(-e_j)
where e_0 = w (fraction of the current period remaining, measured with the
bond's own day count) and e_j = e_{j-1} + 1 for regular periods
(+ yf*f for stub periods). All prices are per 100 of OUTSTANDING principal.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext

from .bond import Bond, HUNDRED, Prepared, period_yf, prepare
from .dates import get_calendar

CTX = Context(prec=40, rounding=ROUND_HALF_EVEN)
ONE = Decimal(1)
BP = Decimal("0.0001")


class PricingError(ValueError):
    pass


@dataclass(frozen=True)
class PriceResult:
    settle: date
    yld: Decimal
    clean: Decimal
    dirty: Decimal
    accrued: Decimal


@dataclass(frozen=True)
class Risk:
    macaulay: Decimal    # years
    modified: Decimal    # years
    convexity: Decimal   # years^2
    dv01: Decimal        # price change per 1bp, per 100 outstanding


def settlement_date(bond: Bond, trade_date: date) -> date:
    return get_calendar(bond.calendar).add_business_days(trade_date, bond.settlement_days)


def _locate(prep: Prepared, settle: date) -> int:
    b = prep.bond
    if settle < b.issue:
        raise PricingError("settlement before issue date")
    for i, f in enumerate(prep.flows):
        if f.accrual_end > settle:
            return i
    raise PricingError("bond has matured on or before settlement")


def accrued_interest(bond: Bond, settle: date) -> Decimal:
    """Accrued per 100 outstanding principal."""
    with localcontext(CTX):
        prep = prepare(bond)
        f = prep.flows[_locate(prep, settle)]
        a = f.outstanding * bond.coupon * period_yf(bond, prep.schedule, f.accrual_start, settle)
        return a * HUNDRED / f.outstanding


def _flows_and_exponents(prep: Prepared, settle: date):
    b = prep.bond
    i0 = _locate(prep, settle)
    flows = prep.flows[i0:]
    p0 = flows[0]
    full = period_yf(b, prep.schedule, p0.accrual_start, p0.accrual_end)
    if full == 0:
        raise PricingError("degenerate accrual period")
    rem = period_yf(b, prep.schedule, settle, p0.accrual_end)
    nominal0 = ONE if p0.regular else full * b.freq
    e = nominal0 * rem / full
    cfs, exps = [], []
    for k, f in enumerate(flows):
        if k:
            e = e + (ONE if f.regular else period_yf(b, prep.schedule, f.accrual_start, f.accrual_end) * b.freq)
        cfs.append(f.total)
        exps.append(e)
    return cfs, exps, p0.outstanding


def _eval(cfs, exps, y: Decimal, freq: int, order: int = 1):
    """Return (PV, dPV/dy[, d2PV/dy2]) per 100 original face."""
    base = ONE + y / freq
    if base <= 0:
        raise PricingError("yield below -100% of compounding period")
    v = ONE / base
    pv = d1 = d2 = Decimal(0)
    prev_e = None
    df = None
    for cf, e in zip(cfs, exps):
        if df is None:
            df = ONE if e == 0 else v ** e
        else:
            step = e - prev_e
            df = df * v if step == 1 else df * (v ** step)
        prev_e = e
        t = cf * df
        pv += t
        if order:
            d1 -= t * e * v
            if order > 1:
                d2 += t * e * (e + 1) * v * v
    d1 /= freq
    d2 /= freq * freq
    return (pv, d1, d2) if order > 1 else (pv, d1)


def price_from_yield(bond: Bond, settle: date, y) -> PriceResult:
    y = Decimal(y)
    if not y.is_finite():
        raise PricingError("non-finite yield")
    with localcontext(CTX):
        prep = prepare(bond)
        cfs, exps, out0 = _flows_and_exponents(prep, settle)
        pv, _ = _eval(cfs, exps, y, bond.freq)
        dirty = pv * HUNDRED / out0
        acc = accrued_interest(bond, settle)
        return PriceResult(settle, y, dirty - acc, dirty, acc)


def yield_from_price(bond: Bond, settle: date, clean) -> Decimal:
    """Safeguarded Newton (bisection fallback) on a bracketed root; deterministic."""
    clean = Decimal(clean)
    if not clean.is_finite() or clean <= 0:
        raise PricingError("clean price must be positive and finite")
    with localcontext(CTX):
        prep = prepare(bond)
        cfs, exps, out0 = _flows_and_exponents(prep, settle)
        target = (clean + accrued_interest(bond, settle)) * out0 / HUNDRED
        f = bond.freq
        lo, hi = Decimal("-0.99") * f, Decimal(1000)
        if _eval(cfs, exps, lo, f)[0] < target or _eval(cfs, exps, hi, f)[0] > target:
            raise PricingError("price outside solvable yield range")
        y = bond.coupon if bond.coupon > 0 else Decimal("0.05")
        for _ in range(200):
            pv, d = _eval(cfs, exps, y, f)
            g = pv - target
            if abs(g) < Decimal("1e-24"):
                return y
            lo, hi = (y, hi) if g > 0 else (lo, y)
            y_new = y - g / d if d != 0 else (lo + hi) / 2
            if not lo < y_new < hi:
                y_new = (lo + hi) / 2
            if abs(y_new - y) < Decimal("1e-28"):
                return y_new
            y = y_new
        raise PricingError("yield solver did not converge")


def risk_measures(bond: Bond, settle: date, y) -> Risk:
    y = Decimal(y)
    with localcontext(CTX):
        prep = prepare(bond)
        cfs, exps, out0 = _flows_and_exponents(prep, settle)
        f = bond.freq
        pv, d1, d2 = _eval(cfs, exps, y, f, order=2)
        v = ONE / (ONE + y / f)
        # Macaulay: PV-weighted time (years) = sum(e_j/f * PV_j) / PV
        num = Decimal(0)
        df = None
        prev = None
        for cf, e in zip(cfs, exps):
            df = (ONE if e == 0 else v ** e) if df is None else df * (v ** (e - prev))
            prev = e
            num += (e / f) * cf * df
        mac = num / pv
        mod = mac * v
        convexity = d2 / pv
        dirty = pv * HUNDRED / out0
        return Risk(mac, mod, convexity, mod * dirty * BP)


def q(x: Decimal, places: int = 6) -> Decimal:
    """Presentation rounding (never used inside calculations)."""
    return x.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_EVEN)
