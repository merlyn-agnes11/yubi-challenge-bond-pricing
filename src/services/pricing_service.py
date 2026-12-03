"""Service layer: turns validated request data into engine calls and JSON-ready results.

No HTTP and no database here, so this layer is easy to test and reuse (the CLI uses it too).
"""
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, localcontext
from typing import Sequence

import numpy as np

from src.core.bond import Bond
from src.core.fast_engine import compile_batch, price_dirty
from src.core.pricing_reference import price_from_yield
from src.core.risk import risk_measures
from src.core.solver import robust_yield

PLACES = Decimal("1e-10")      # all money / yield outputs are rounded to 10 decimal places
MAX_BATCH = 50_000


def fmt(value) -> str:
    """Format a Decimal or float as a fixed-point string with 10 decimals (round half up)."""
    with localcontext() as ctx:
        ctx.prec = 400
        return format(Decimal(str(value)).quantize(PLACES, rounding=ROUND_HALF_UP), "f")


def price_one(bond: Bond, settlement: date, yield_rate) -> dict:
    r = price_from_yield(bond, settlement, yield_rate)
    return {"dirty": fmt(r.dirty), "clean": fmt(r.clean), "accrued": fmt(r.accrued)}


def solve_one(bond: Bond, settlement: date, clean_price) -> dict:
    r = robust_yield(bond, settlement, clean_price)
    return {"yield": fmt(r.yield_rate), "iterations": r.iterations, "bisection_steps": r.bisection_steps}


def risk_one(bond: Bond, settlement: date, yield_rate) -> dict:
    r = risk_measures(bond, settlement, yield_rate)
    return {
        "dirty": fmt(r.dirty_price),
        "macaulay_duration": fmt(r.macaulay_duration),
        "modified_duration": fmt(r.modified_duration),
        "convexity": fmt(r.convexity),
        "dv01": fmt(r.dv01),
        "yield_elasticity": fmt(r.yield_elasticity),
    }


def price_many(items: Sequence[tuple], engine: str) -> list:
    """items: (Bond, settlement, yield). engine: 'fast' (NumPy float64) or 'reference' (Decimal)."""
    if not 1 <= len(items) <= MAX_BATCH:
        raise ValueError(f"batch size must be between 1 and {MAX_BATCH}")
    if engine == "reference":
        return [price_one(b, s, y) for b, s, y in items]
    if engine != "fast":
        raise ValueError("engine must be 'fast' or 'reference'")
    batch = compile_batch([(b, s) for b, s, _ in items])
    dirty = price_dirty(batch, np.array([float(y) for _, _, y in items]))
    clean = dirty - batch.accrued
    return [{"dirty": fmt(d), "clean": fmt(c), "accrued": fmt(a)} for d, c, a in zip(dirty, clean, batch.accrued)]