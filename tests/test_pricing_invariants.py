import random
from dataclasses import replace
from datetime import date
from decimal import Decimal as Dec

import pytest

from bondengine.bench import random_bonds
from bondengine.bond import Bond, prepare
from bondengine.curves import ZeroCurve, price_from_curve, z_spread
from bondengine.daycount import DayCount
from bondengine.dates import BusinessDayConvention as B
from bondengine.io import load_bonds
from bondengine.pricing import (PricingError, accrued_interest, price_from_yield, risk_measures,
                                yield_from_price)

D = date
SETTLE = D(2026, 12, 8)


def mk(**kw):
    base = dict(id="T", coupon=Dec("0.06"), freq=2, issue=D(2026, 6, 15), maturity=D(2031, 6, 15),
                day_count=DayCount.THIRTY_360, bdc=B.UNADJUSTED, calendar="NONE", settlement_days=0)
    base.update(kw)
    return Bond(**base)


# ---- exactness against closed forms --------------------------------------------------
def test_par_on_coupon_date_when_yield_equals_coupon():
    for dc in (DayCount.THIRTY_360, DayCount.THIRTY_E_360, DayCount.ACT_ACT_ICMA):
        b = mk(day_count=dc)
        r = price_from_yield(b, D(2026, 12, 15), Dec("0.06"))
        assert abs(r.clean - 100) < Dec("1e-30") and r.accrued == 0


def test_zero_coupon_closed_form_exact():
    b = mk(coupon=Dec(0), freq=1, issue=D(2026, 6, 15), maturity=D(2031, 6, 15), day_count=DayCount.ACT_365F)
    r = price_from_yield(b, D(2026, 6, 15), Dec("0.08"))
    assert abs(r.dirty - 100 / Dec("1.08") ** 5) < Dec("1e-30")


def test_two_period_hand_calc():
    b = mk(issue=D(2026, 6, 15), maturity=D(2027, 6, 15))
    r = price_from_yield(b, D(2026, 6, 15), Dec("0.04"))
    expect = 3 / Dec("1.02") + 103 / Dec("1.02") ** 2
    assert abs(r.dirty - expect) < Dec("1e-30")


def test_accrued_zero_at_coupon_and_bounded_inside_period():
    b = mk()
    assert accrued_interest(b, D(2026, 12, 15)) == 0
    a = accrued_interest(b, D(2027, 3, 15))
    assert a == Dec("1.5")                                   # exactly half of 3.00 under 30/360
    assert 0 < accrued_interest(b, D(2027, 6, 14)) < 3


def test_clean_plus_accrued_is_dirty_and_monotone_in_yield():
    for b in random_bonds(60, seed=3):
        prev = None
        for y in ("0.01", "0.04", "0.08", "0.15"):
            r = price_from_yield(b, SETTLE, Dec(y))
            assert abs(r.clean + r.accrued - r.dirty) < Dec("1e-30")
            assert prev is None or r.dirty < prev
            prev = r.dirty


# ---- round-trip & out-of-sample ------------------------------------------------------
def test_yield_price_roundtrip_random_universe():
    rng = random.Random(11)
    for b in random_bonds(250, seed=5):
        y = Dec(rng.randint(-200, 2500)) / 10000
        r = price_from_yield(b, SETTLE, y)
        if r.clean <= 0:
            continue
        y2 = yield_from_price(b, SETTLE, r.clean)
        assert abs(y2 - y) < Dec("1e-18"), (b.id, y, y2)
        assert abs(price_from_yield(b, SETTLE, y2).clean - r.clean) < Dec("1e-18")


def test_negative_and_extreme_yields():
    b = mk()
    for y in ("-0.02", "-0.30", "0.5", "3"):
        r = price_from_yield(b, SETTLE, Dec(y))
        assert abs(yield_from_price(b, SETTLE, r.clean) - Dec(y)) < Dec("1e-12")
    with pytest.raises(PricingError):
        price_from_yield(b, SETTLE, Dec("-2.5"))             # 1 + y/f <= 0


# ---- risk consistency (analytic vs bump-and-reprice) ---------------------------------
def test_risk_matches_finite_differences():
    h = Dec("0.00001")
    for b in random_bonds(40, seed=9):
        y = Dec("0.07")
        rk = risk_measures(b, SETTLE, y)
        up, dn, mid = (price_from_yield(b, SETTLE, y + s).dirty for s in (h, -h, 0))
        d_num = (dn - up) / (2 * h) / mid
        c_num = (up - 2 * mid + dn) / h ** 2 / mid
        assert abs(d_num - rk.modified * 1) / rk.modified < Dec("1e-6")
        assert abs(c_num - rk.convexity) / rk.convexity < Dec("1e-5")
        assert abs(rk.dv01 - (dn - up) / 2 / h * Dec("0.0001")) < Dec("1e-7")
        assert rk.macaulay > 0 and rk.macaulay * 1 >= rk.modified


# ---- term-sheet edge cases -----------------------------------------------------------
def test_amortizing_principal_sums_to_face_and_interest_on_balance():
    b = mk(freq=4, issue=D(2026, 6, 15), maturity=D(2028, 6, 15),
           amortization=((D(2027, 6, 15), Dec("0.25")), (D(2027, 12, 15), Dec("0.25"))))
    fl = prepare(b).flows
    assert sum(f.principal for f in fl) == 100
    assert fl[0].outstanding == 100 and fl[-1].outstanding == 50
    assert fl[-1].interest == 50 * Dec("0.06") / 4


def test_redemption_premium_applies_to_principal():
    fl = prepare(mk(redemption=Dec(105))).flows
    assert fl[-1].principal == 105


def test_invalid_amortization_rejected():
    with pytest.raises(ValueError):
        prepare(mk(amortization=((D(2027, 1, 1), Dec("0.1")),)))
    with pytest.raises(ValueError):
        prepare(mk(amortization=((D(2027, 6, 15), Dec("1")),)))


def test_settlement_on_or_after_maturity_and_before_issue_rejected():
    b = mk()
    with pytest.raises(PricingError):
        price_from_yield(b, b.maturity, Dec("0.05"))
    with pytest.raises(PricingError):
        price_from_yield(b, D(2025, 1, 1), Dec("0.05"))


def test_last_period_and_stub_period_pricing():
    b = mk(issue=D(2026, 6, 15), maturity=D(2027, 6, 15))
    r = price_from_yield(b, D(2027, 3, 15), Dec("0.05"))        # single remaining flow, w = 0.5
    assert abs(r.dirty - 103 / Dec("1.025") ** Dec("0.5")) < Dec("1e-25")
    stub = mk(issue=D(2026, 9, 1), maturity=D(2027, 6, 15))
    assert accrued_interest(stub, D(2026, 12, 8)) > 0
    y = yield_from_price(stub, D(2026, 12, 8), Dec("99.5"))
    assert abs(price_from_yield(stub, D(2026, 12, 8), y).clean - Dec("99.5")) < Dec("1e-18")


def test_garbage_inputs_rejected():
    b = mk()
    for bad in (Dec("NaN"), Dec("Infinity")):
        with pytest.raises(PricingError):
            price_from_yield(b, SETTLE, bad)
    for bad in (Dec(0), Dec(-5), Dec("NaN")):
        with pytest.raises(PricingError):
            yield_from_price(b, SETTLE, bad)
    with pytest.raises(PricingError):
        yield_from_price(b, SETTLE, Dec("1e40"))
    with pytest.raises(ValueError):
        mk(coupon=Dec("NaN"))


# ---- determinism & parallel parity ---------------------------------------------------
def test_deterministic_and_parallel_parity():
    from bondengine.batch import price_batch
    bonds = random_bonds(200, seed=21)
    ys = [Dec(3 + i % 12) / 100 for i in range(200)]
    a = price_batch(bonds, SETTLE, ys, workers=1)
    prepare.cache_clear()
    b = price_batch(bonds, SETTLE, ys, workers=2, chunksize=17)
    assert a == b                                            # bit-exact, order preserved


def test_sample_term_sheets_all_price_and_roundtrip():
    for b in load_bonds("data/sample_bonds.json"):
        r = price_from_yield(b, SETTLE, Dec("0.07"))
        assert abs(yield_from_price(b, SETTLE, r.clean) - Dec("0.07")) < Dec("1e-20")


# ---- curve ---------------------------------------------------------------------------
def test_curve_flat_matches_discounting_and_zspread_roundtrip():
    flat = ZeroCurve(D(2026, 12, 8), ((D(2027, 12, 8), Dec("0.07")), (D(2040, 12, 8), Dec("0.07"))))
    assert abs(flat.df(D(2031, 12, 8)) - Dec("1.07") ** (-Dec(1826) / 365)) < Dec("1e-25")
    for b in random_bonds(15, seed=2):
        clean, _ = price_from_curve(b, SETTLE, flat, Dec("0.0123"))
        if clean <= 0:
            continue
        assert abs(z_spread(b, SETTLE, flat, clean) - Dec("0.0123")) < Dec("1e-18")
    assert flat.df(D(2026, 12, 8)) == 1


def test_curve_validation():
    with pytest.raises(ValueError):
        ZeroCurve(D(2026, 12, 8), ((D(2026, 1, 1), Dec("0.05")),))
