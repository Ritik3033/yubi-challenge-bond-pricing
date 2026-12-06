"""Price elasticity of demand and its link to rate sensitivity.

Pricing core is Decimal; this statistical layer uses floats (OLS)."""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class DemandFit:
    elasticity: float      # d ln Q / d ln P  (negative for a normal demand curve)
    intercept: float
    std_err: float
    r2: float
    n: int


def fit_constant_elasticity(prices, quantities) -> DemandFit:
    """OLS on ln Q = a + e ln P from observed (price, quantity) pairs
    (e.g. RFQ hit sizes at different quoted prices)."""
    if len(prices) != len(quantities) or len(prices) < 3:
        raise ValueError("need >= 3 matched observations")
    if min(prices) <= 0 or min(quantities) <= 0:
        raise ValueError("prices and quantities must be positive")
    x = [math.log(p) for p in prices]
    y = [math.log(v) for v in quantities]
    n = len(x)
    mx, my = sum(x) / n, sum(y) / n
    sxx = sum((a - mx) ** 2 for a in x)
    if sxx == 0:
        raise ValueError("no price variation")
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    e = sxy / sxx
    a0 = my - e * mx
    sse = sum((b - (a0 + e * a)) ** 2 for a, b in zip(x, y))
    sst = sum((b - my) ** 2 for b in y)
    se = math.sqrt(sse / (n - 2) / sxx)
    return DemandFit(e, a0, se, 1 - sse / sst if sst else 1.0, n)


def arc_elasticity(p0: float, q0: float, p1: float, q1: float) -> float:
    """Midpoint (arc) elasticity."""
    return ((q1 - q0) / (q1 + q0)) / ((p1 - p0) / (p1 + p0))


def yield_elasticity_of_price(modified_duration: float, y: float) -> float:
    """(dP/P)/(dy/y) = -D_mod * y."""
    return -modified_duration * y


def quantity_response_to_yield_shift(demand_elasticity: float, modified_duration: float,
                                     convexity: float, dy: float) -> float:
    """Chain rule: yield shift -> price change (duration+convexity) -> demand change
    under constant elasticity. Returns relative change in quantity demanded."""
    dp = -modified_duration * dy + 0.5 * convexity * dy * dy
    return (1 + dp) ** demand_elasticity - 1


def revenue_change(demand_elasticity: float, dp_pct: float) -> float:
    """Exact relative revenue change for constant-elasticity demand when price moves dp_pct."""
    return (1 + dp_pct) ** (1 + demand_elasticity) - 1


def optimal_markup(demand_elasticity: float) -> float | None:
    """Lerner rule (p-c)/p = 1/|e|; undefined (None) when demand is inelastic."""
    e = abs(demand_elasticity)
    return 1 / e if e > 1 else None
