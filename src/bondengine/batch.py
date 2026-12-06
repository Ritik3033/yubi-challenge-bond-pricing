"""Batch pricing: order-preserving, bit-identical between serial and parallel runs."""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from datetime import date
from decimal import Decimal

from .pricing import price_from_yield


def _one(task):
    bond, settle, y = task
    return price_from_yield(bond, settle, y)


def price_batch(bonds, settle: date, yields, workers: int = 1, chunksize: int = 256):
    tasks = [(b, settle, Decimal(y)) for b, y in zip(bonds, yields)]
    if workers <= 1:
        return [_one(t) for t in tasks]
    with ProcessPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(_one, tasks, chunksize=chunksize))
