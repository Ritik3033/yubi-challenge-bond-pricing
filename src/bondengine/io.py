"""Term-sheet / market-data loading. Numbers are parsed straight to Decimal."""
from __future__ import annotations

import json
from datetime import date
from decimal import Decimal

from .bond import Bond
from .curves import ZeroCurve
from .daycount import DayCount
from .dates import BusinessDayConvention


def _d(s):
    return None if s is None else date.fromisoformat(s)


def bond_from_dict(r: dict) -> Bond:
    return Bond(
        id=r["id"],
        coupon=Decimal(str(r["coupon_pct"])) / 100,
        freq=int(r["freq"]),
        issue=_d(r["issue"]),
        maturity=_d(r["maturity"]),
        day_count=DayCount(r["day_count"]),
        bdc=BusinessDayConvention(r.get("bdc", "MODIFIED_FOLLOWING")),
        calendar=r.get("calendar", "WEEKENDS"),
        eom=bool(r.get("eom", False)),
        first_coupon=_d(r.get("first_coupon")),
        settlement_days=int(r.get("settlement_days", 1)),
        redemption=Decimal(str(r.get("redemption", 100))),
        amortization=tuple((_d(a["date"]), Decimal(str(a["fraction"]))) for a in r.get("amortization", [])),
    )


def load_json(path: str) -> dict:
    with open(path) as fh:
        return json.load(fh, parse_float=Decimal)


def load_bonds(path: str) -> list:
    return [bond_from_dict(r) for r in load_json(path)["bonds"]]


def curve_from_dict(r: dict) -> ZeroCurve:
    return ZeroCurve(_d(r["valuation"]), tuple((_d(d), Decimal(str(z)) / 100) for d, z in r["pillars_pct"]))
