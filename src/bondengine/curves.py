"""Zero curve (log-linear discount factors) and curve-based pricing / Z-spread."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext

from .bond import Bond, HUNDRED, prepare
from .pricing import CTX, PricingError, _locate, accrued_interest

ONE = Decimal(1)


@dataclass(frozen=True)
class ZeroCurve:
    """Annually-compounded ACT/365F zero rates at pillar dates.
    ln DF is linear in time between pillars; zero rate is flat outside."""
    valuation: date
    pillars: tuple  # ((date, Decimal rate), ...) ascending

    def __post_init__(self):
        ds = [d for d, _ in self.pillars]
        if not ds or ds != sorted(set(ds)) or ds[0] <= self.valuation:
            raise ValueError("pillars must be strictly ascending and after valuation date")

    def _t(self, d: date) -> Decimal:
        return Decimal((d - self.valuation).days) / 365

    def df(self, d: date) -> Decimal:
        with localcontext(CTX):
            t = self._t(d)
            if t <= 0:
                return ONE
            ts = [self._t(p) for p, _ in self.pillars]
            lns = [-(ONE + r).ln() * tt for (_, r), tt in zip(self.pillars, ts)]
            if t <= ts[0]:
                return (lns[0] * t / ts[0]).exp()
            if t >= ts[-1]:
                return (lns[-1] * t / ts[-1]).exp()
            for i in range(1, len(ts)):
                if t <= ts[i]:
                    w = (t - ts[i - 1]) / (ts[i] - ts[i - 1])
                    return (lns[i - 1] + w * (lns[i] - lns[i - 1])).exp()
        raise AssertionError


def _legs(bond: Bond, settle: date, curve: ZeroCurve):
    """Curve-discounted flows (a_j) and year-times (t_j); only z-dependent part is left."""
    prep = prepare(bond)
    i0 = _locate(prep, settle)
    ds = curve.df(settle)
    legs = [(f.total * curve.df(f.pay_date) / ds, Decimal((f.pay_date - settle).days) / 365)
            for f in prep.flows[i0:]]
    return legs, HUNDRED / prep.flows[i0].outstanding


def _pv_z(legs, scale, z):
    pv = d = Decimal(0)
    for a, t in legs:
        x = a * (-z * t).exp()
        pv += x
        d -= x * t
    return pv * scale, d * scale


def price_from_curve(bond: Bond, settle: date, curve: ZeroCurve, z=Decimal(0)):
    """Return (clean, dirty) with continuously-compounded Z-spread z."""
    with localcontext(CTX):
        legs, scale = _legs(bond, settle, curve)
        dirty = _pv_z(legs, scale, Decimal(z))[0]
        return dirty - accrued_interest(bond, settle), dirty


def z_spread(bond: Bond, settle: date, curve: ZeroCurve, clean) -> Decimal:
    """Safeguarded Newton on a bracket (PV is strictly decreasing in z)."""
    clean = Decimal(clean)
    with localcontext(CTX):
        target = clean + accrued_interest(bond, settle)
        legs, scale = _legs(bond, settle, curve)
        lo, hi = Decimal("-0.5"), Decimal(5)
        if _pv_z(legs, scale, lo)[0] < target or _pv_z(legs, scale, hi)[0] > target:
            raise PricingError("price outside solvable Z-spread range")
        z = Decimal(0)
        for _ in range(200):
            pv, d = _pv_z(legs, scale, z)
            g = pv - target
            if abs(g) < Decimal("1e-24"):
                return z
            lo, hi = (z, hi) if g > 0 else (lo, z)
            z_new = z - g / d if d != 0 else (lo + hi) / 2
            if not lo < z_new < hi:
                z_new = (lo + hi) / 2
            if abs(z_new - z) < Decimal("1e-28"):
                return z_new
            z = z_new
        raise PricingError("Z-spread solver did not converge")
