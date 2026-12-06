"""Calendar arithmetic: month stepping, holiday calendars, business-day rules."""
from __future__ import annotations

import calendar as _cal
import json
from dataclasses import dataclass
from datetime import date, timedelta
from enum import Enum
from functools import lru_cache
from importlib import resources


def last_day_of_month(year: int, month: int) -> int:
    return _cal.monthrange(year, month)[1]


def is_eom(d: date) -> bool:
    return d.day == last_day_of_month(d.year, d.month)


def add_months(d: date, n: int, anchor_day: int | None = None, eom: bool = False) -> date:
    """Shift by n months. The day is re-derived from `anchor_day` each time (never
    from a previously clamped date) so month-end clamping does not drift."""
    y, m = divmod(d.year * 12 + (d.month - 1) + n, 12)
    m += 1
    ld = last_day_of_month(y, m)
    day = ld if eom else min(anchor_day or d.day, ld)
    return date(y, m, day)


class BusinessDayConvention(str, Enum):
    UNADJUSTED = "UNADJUSTED"
    FOLLOWING = "FOLLOWING"
    MODIFIED_FOLLOWING = "MODIFIED_FOLLOWING"
    PRECEDING = "PRECEDING"


@dataclass(frozen=True)
class Calendar:
    name: str
    holidays: frozenset = frozenset()

    def is_business_day(self, d: date) -> bool:
        return d.weekday() < 5 and d not in self.holidays

    def adjust(self, d: date, bdc: BusinessDayConvention) -> date:
        if bdc is BusinessDayConvention.UNADJUSTED or self.is_business_day(d):
            return d
        if bdc is BusinessDayConvention.PRECEDING:
            return self._step(d, -1)
        fwd = self._step(d, +1)
        if bdc is BusinessDayConvention.FOLLOWING:
            return fwd
        # MODIFIED_FOLLOWING: do not roll into the next month
        return fwd if fwd.month == d.month else self._step(d, -1)

    def _step(self, d: date, direction: int) -> date:
        while not self.is_business_day(d):
            d += timedelta(days=direction)
        return d

    def add_business_days(self, d: date, n: int) -> date:
        step = 1 if n >= 0 else -1
        for _ in range(abs(n)):
            d += timedelta(days=step)
            d = self._step(d, step)
        return d


@lru_cache(maxsize=None)
def get_calendar(name: str) -> Calendar:
    """'WEEKENDS' = Sat/Sun only. Other names come from data/calendars.json."""
    if name == "WEEKENDS":
        return Calendar("WEEKENDS")
    raw = json.loads(resources.files("bondengine").joinpath("data/calendars.json").read_text())
    if name not in raw:
        raise KeyError(f"unknown calendar {name!r}; known: WEEKENDS, {sorted(raw)}")
    return Calendar(name, frozenset(date.fromisoformat(s) for s in raw[name]))
