"""Seeded random bond universe + latency/throughput benchmark."""
from __future__ import annotations

import random
import statistics
import time
from datetime import date
from decimal import Decimal

from .batch import price_batch
from .bond import Bond, prepare
from .daycount import DayCount
from .dates import BusinessDayConvention, add_months
from .pricing import price_from_yield, yield_from_price


def random_bonds(n: int, seed: int = 7, anchor: date = date(2026, 12, 7)):
    rng = random.Random(seed)
    dcs = list(DayCount)
    bdcs = list(BusinessDayConvention)
    out = []
    for i in range(n):
        freq = rng.choice([1, 2, 4, 12])
        life_m = rng.randint(6, 360)
        issue = add_months(anchor, -rng.randint(0, 60))
        maturity = add_months(anchor, life_m)
        out.append(Bond(
            id=f"R{i:06d}", coupon=Decimal(rng.randint(0, 1400)) / 10000, freq=freq,
            issue=issue, maturity=maturity, day_count=rng.choice(dcs), bdc=rng.choice(bdcs),
            calendar=rng.choice(["WEEKENDS", "IN"]), eom=rng.random() < 0.3,
            settlement_days=rng.choice([0, 1, 2]),
            redemption=Decimal(100) if rng.random() < 0.8 else Decimal(rng.randint(95, 110))))
    return out


def _pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * len(xs)))]


def run(n_bonds: int = 3000, warm_reps: int = 5, workers: int = 1):
    settle = date(2026, 12, 8)
    bonds = random_bonds(n_bonds)
    ys = [Decimal(5 + (i % 40)) / 400 for i in range(n_bonds)]
    prepare.cache_clear()

    cold, warm, solve = [], [], []
    for b, y in zip(bonds, ys):                     # cold: builds schedule + flows
        t = time.perf_counter(); price_from_yield(b, settle, y); cold.append(time.perf_counter() - t)
    for _ in range(warm_reps):                      # warm: cached schedules
        for b, y in zip(bonds, ys):
            t = time.perf_counter(); price_from_yield(b, settle, y); warm.append(time.perf_counter() - t)
    for b, y in zip(bonds[:1000], ys):              # price -> yield solve
        p = price_from_yield(b, settle, y).clean
        t = time.perf_counter(); yield_from_price(b, settle, p); solve.append(time.perf_counter() - t)

    t0 = time.perf_counter(); r1 = price_batch(bonds, settle, ys, 1); s_time = time.perf_counter() - t0
    res = {"n_bonds": n_bonds}
    for name, xs in (("price_cold_us", cold), ("price_warm_us", warm), ("yield_solve_us", solve)):
        res[name] = {"p50": round(statistics.median(xs) * 1e6, 1), "p99": round(_pct(xs, .99) * 1e6, 1)}
    res["serial_batch_prices_per_s"] = round(n_bonds / s_time)
    if workers > 1:
        t0 = time.perf_counter(); r2 = price_batch(bonds, settle, ys, workers); p_time = time.perf_counter() - t0
        res["parallel_workers"] = workers
        res["parallel_batch_prices_per_s"] = round(n_bonds / p_time)
        res["parallel_bit_identical"] = r1 == r2
    return res
