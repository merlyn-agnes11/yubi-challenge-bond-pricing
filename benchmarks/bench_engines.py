"""Benchmark: reference (Decimal) engine vs fast (NumPy) engine on a seeded random portfolio.

Run from the project root:   python -m benchmarks.bench_engines
Every number printed is measured on the machine running this script. Nothing is hard-coded.
"""
import json
import os
import platform
import random
import statistics
import sys
import time
from datetime import date, timedelta
from decimal import Decimal

import numpy as np

from src.core.bond import Bond
from src.core.conventions import DayCount
from src.core.fast_engine import compile_batch, price_dirty, price_scenarios, solve_yields
from src.core.pricing_reference import price_from_yield
from src.core.schedule import Frequency
from src.core.solver import robust_yield

SEED = 2024
N_BONDS = 2000          # portfolio size for pricing benchmarks
N_SOLVE = 200           # smaller set for the (slow) reference yield solver
N_SCENARIOS = 50        # yield scenarios for the scenario-grid benchmark
REPEATS = 5


def make_portfolio(n, rng):
    items, yields = [], []
    for _ in range(n):
        settle = date(2025, 1, 1) + timedelta(days=rng.randint(0, 3000))
        bond = Bond(100, Decimal(rng.randint(0, 1500)) / 10000,
                    settle + timedelta(days=rng.randint(30, 365 * 30)),
                    rng.choice(list(Frequency)), rng.choice(list(DayCount)))
        items.append((bond, settle))
        yields.append(rng.randint(0, 2000) / 10000)
    return items, yields


def timed(fn, repeats=REPEATS):
    samples = []
    for _ in range(repeats):
        start = time.perf_counter()
        fn()
        samples.append(time.perf_counter() - start)
    return statistics.median(samples), min(samples), max(samples)


def main():
    rng = random.Random(SEED)
    items, yields = make_portfolio(N_BONDS, rng)
    y_arr = np.array(yields)
    rows = {}

    rows["reference_price"] = timed(lambda: [price_from_yield(b, s, str(y)) for (b, s), y in zip(items, yields)])
    rows["fast_compile"] = timed(lambda: compile_batch(items))
    batch = compile_batch(items)
    rows["fast_price"] = timed(lambda: price_dirty(batch, y_arr))
    scen = np.linspace(0.0, 0.2, N_SCENARIOS)
    rows["fast_scenarios"] = timed(lambda: price_scenarios(batch, scen))

    solve_items = items[:N_SOLVE]
    clean = [float(price_from_yield(b, s, str(y)).clean) for (b, s), y in zip(solve_items, yields)]
    solve_batch = compile_batch(solve_items)
    rows["reference_solve"] = timed(lambda: [robust_yield(b, s, str(c)) for (b, s), c in zip(solve_items, clean)], 3)
    rows["fast_solve"] = timed(lambda: solve_yields(solve_batch, clean))

    ref_med = rows["reference_price"][0]
    env = {
        "python": sys.version.split()[0], "numpy": np.__version__, "platform": platform.platform(),
        "processor": platform.processor(), "cpu_count": os.cpu_count(), "seed": SEED,
        "n_bonds": N_BONDS, "n_solve": N_SOLVE, "n_scenarios": N_SCENARIOS, "repeats": REPEATS,
    }
    print("ENVIRONMENT"); [print(f"  {k}: {v}") for k, v in env.items()]
    print("\nBASELINE: pure-Python Decimal reference engine, one bond at a time (50 digits).")
    print("FAST:     NumPy float64, whole portfolio per call. Times are seconds (median of repeats).\n")
    print(f"{'task':<28}{'median':>12}{'min':>12}{'max':>12}")
    for name, v in rows.items():
        print(f"{name:<28}{v[0]:>12.5f}{v[1]:>12.5f}{v[2]:>12.5f}")
    print("\nDERIVED")
    print(f"  price speedup (reference / fast):        {ref_med / rows['fast_price'][0]:.1f}x")
    print(f"  solve speedup (reference / fast):        {rows['reference_solve'][0] / rows['fast_solve'][0]:.1f}x")
    print(f"  fast throughput: {N_BONDS / rows['fast_price'][0]:,.0f} bond-prices/second (compiled batch)")
    print(f"  compile cost / fast price cost:          {rows['fast_compile'][0] / rows['fast_price'][0]:.1f}x "
          "(compile is the bottleneck; pays off when the batch is priced repeatedly)")
    os.makedirs("benchmarks", exist_ok=True)
    with open("benchmarks/results.json", "w") as fh:
        json.dump({"environment": env, "seconds": rows}, fh, indent=2)
    print("\nSaved benchmarks/results.json")


if __name__ == "__main__":
    main()