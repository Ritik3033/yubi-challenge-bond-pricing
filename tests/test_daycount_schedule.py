from datetime import date
from decimal import Decimal

import pytest

from bondengine.daycount import DayCount, year_fraction
from bondengine.dates import BusinessDayConvention as B, Calendar, add_months, get_calendar
from bondengine.schedule import build_schedule

D = date


def test_30_360_variants():
    assert year_fraction(DayCount.THIRTY_360, D(2026, 1, 31), D(2026, 3, 31)) == Decimal(60) / 360
    assert year_fraction(DayCount.THIRTY_360, D(2026, 1, 30), D(2026, 3, 31)) == Decimal(60) / 360
    assert year_fraction(DayCount.THIRTY_360, D(2026, 1, 29), D(2026, 3, 31)) == Decimal(62) / 360
    assert year_fraction(DayCount.THIRTY_E_360, D(2026, 1, 29), D(2026, 3, 31)) == Decimal(61) / 360


def test_act_variants():
    assert year_fraction(DayCount.ACT_360, D(2026, 1, 1), D(2026, 7, 1)) == Decimal(181) / 360
    assert year_fraction(DayCount.ACT_365F, D(2024, 1, 1), D(2025, 1, 1)) == Decimal(366) / 365


def test_act_act_isda_spans_leap_year():
    # 2023-07-01 -> 2024-07-01: 184/365 + 182/366
    got = year_fraction(DayCount.ACT_ACT_ISDA, D(2023, 7, 1), D(2024, 7, 1))
    assert got == Decimal(184) / 365 + Decimal(182) / 366
    assert year_fraction(DayCount.ACT_ACT_ISDA, D(2024, 1, 1), D(2025, 1, 1)) == 1


def test_icma_regular_and_stub():
    lat = (D(2026, 1, 15), D(2026, 7, 15), D(2027, 1, 15))
    assert year_fraction(DayCount.ACT_ACT_ICMA, lat[0], lat[1], lattice=lat, freq=2) == Decimal(1) / 2
    # short stub: half of a period
    half = year_fraction(DayCount.ACT_ACT_ICMA, D(2026, 4, 15), D(2026, 7, 15), lattice=lat, freq=2)
    assert half == Decimal(91) / (2 * 181)


def test_reversed_dates_rejected():
    with pytest.raises(ValueError):
        year_fraction(DayCount.ACT_360, D(2026, 2, 1), D(2026, 1, 1))


def test_add_months_no_drift():
    mat = D(2030, 8, 31)
    seq = [add_months(mat, -6 * k, anchor_day=31) for k in range(1, 5)]
    assert seq == [D(2030, 2, 28), D(2029, 8, 31), D(2029, 2, 28), D(2028, 8, 31)]


def test_business_day_conventions():
    cal = Calendar("T", frozenset({D(2026, 8, 31)}))      # Monday holiday
    assert cal.adjust(D(2026, 8, 31), B.FOLLOWING) == D(2026, 9, 1)
    assert cal.adjust(D(2026, 8, 31), B.MODIFIED_FOLLOWING) == D(2026, 8, 28)  # would cross month
    assert cal.adjust(D(2026, 8, 31), B.PRECEDING) == D(2026, 8, 28)
    assert cal.adjust(D(2026, 8, 31), B.UNADJUSTED) == D(2026, 8, 31)
    assert cal.add_business_days(D(2026, 8, 28), 1) == D(2026, 9, 1)


def test_schedule_regular_and_short_first_stub():
    s = build_schedule(D(2026, 2, 10), D(2028, 12, 31), 2, first_coupon=None, eom=True,
                       bdc=B.UNADJUSTED, cal=get_calendar("NONE"))
    ends = [p.end for p in s.periods]
    assert ends == [D(2026, 6, 30), D(2026, 12, 31), D(2027, 6, 30), D(2027, 12, 31), D(2028, 6, 30), D(2028, 12, 31)]
    assert [p.regular for p in s.periods] == [False] + [True] * 5
    assert s.periods[0].start == D(2026, 2, 10)


def test_schedule_long_first_coupon_override():
    s = build_schedule(D(2026, 2, 10), D(2028, 12, 31), 4, first_coupon=D(2026, 9, 30), eom=True,
                       bdc=B.UNADJUSTED, cal=get_calendar("NONE"))
    assert s.periods[0].end == D(2026, 9, 30) and s.periods[1].start == D(2026, 9, 30)
    assert s.periods[1].end == D(2026, 12, 31)


def test_schedule_validation():
    cal = get_calendar("NONE")
    with pytest.raises(ValueError):
        build_schedule(D(2026, 1, 1), D(2025, 1, 1), 2, first_coupon=None, eom=False, bdc=B.UNADJUSTED, cal=cal)
    with pytest.raises(ValueError):
        build_schedule(D(2026, 1, 1), D(2027, 1, 1), 3, first_coupon=None, eom=False, bdc=B.UNADJUSTED, cal=cal)
