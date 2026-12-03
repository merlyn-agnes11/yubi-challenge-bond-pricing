"""Command-line evaluation runner.   python -m src.cli run --input data/sample_bonds.json

Stage 1 prices every bond in the input file with BOTH engines and checks the invariants.
Stage 2 generates a seeded random portfolio the engines have never seen and checks parity,
solver round trips and invariants at scale. Exit code is 0 only if every check passes.
"""
import argparse
import json
import os
import random
import sys
import time
from datetime import date, timedelta
from decimal import Decimal

import numpy as np

from src.core.bond import Bond
from src.core.conventions import DayCount
from src.core.fast_engine import compile_batch, price_dirty, solve_yields
from src.core.pricing_reference import price_from_yield
from src.core.risk import risk_measures
from src.core.schedule import Frequency
from src.core.solver import robust_yield
from src.services.pricing_service import fmt

PARITY_TOLERANCE = 1e-12        # max relative difference allowed between fast and reference prices
YIELD_TOLERANCE = 1e-9          # max absolute yield error allowed in the solver round trip
ONE_BP = Decimal("0.0001")


def load_items(path):
    with open(path, encoding="utf-8") as fh:
        raw = json.load(fh)
    items = []
    for row in raw["items"]:
        b = row["bond"]
        bond = Bond(b["face"], b["coupon_rate"], date.fromisoformat(b["maturity"]),
                    Frequency(int(b["frequency"])), DayCount(b["day_count"]))
        items.append((row.get("name", "unnamed"), bond, date.fromisoformat(row["settlement"]), Decimal(str(row["yield"]))))
    return items


def check_item(name, bond, settle, y):
    """Price one bond with the reference engine and verify its invariants. Returns (row, failures)."""
    failures = []
    p = price_from_yield(bond, settle, y)
    up = price_from_yield(bond, settle, y + ONE_BP)
    solved = robust_yield(bond, settle, p.clean)
    risk = risk_measures(bond, settle, y)
    if not p.dirty > 0:
        failures.append("dirty price not positive")
    if not p.clean <= p.dirty:
        failures.append("clean price above dirty price")
    if not up.dirty < p.dirty:
        failures.append("price did not fall when yield rose")
    if abs(solved.yield_rate - y) > Decimal("1e-12"):
        failures.append(f"yield round trip off by {abs(solved.yield_rate - y)}")
    row = {"_exact_dirty": p.dirty, "name": name, "yield": fmt(y), "dirty": fmt(p.dirty), "clean": fmt(p.clean),
           "accrued": fmt(p.accrued), "solved_yield": fmt(solved.yield_rate),
           "modified_duration": fmt(risk.modified_duration), "convexity": fmt(risk.convexity), "dv01": fmt(risk.dv01)}
    return row, failures


def stage_input_file(path):
    items = load_items(path)
    rows, failures = [], []
    for name, bond, settle, y in items:
        row, bad = check_item(name, bond, settle, y)
        rows.append(row)
        failures += [f"{name}: {m}" for m in bad]
    batch = compile_batch([(b, s) for _, b, s, _ in items])
    fast = price_dirty(batch, np.array([float(y) for *_, y in items]))
    worst = 0.0
    for row, f in zip(rows, fast):
        ref = float(row.pop("_exact_dirty"))      # compare with the unrounded reference price
        rel = abs(f - ref) / ref
        worst = max(worst, rel)
        row["fast_dirty"] = f"{f:.10f}"
    if worst > PARITY_TOLERANCE:
        failures.append(f"fast/reference parity {worst:.2e} exceeds {PARITY_TOLERANCE:.0e}")
    return rows, worst, failures


def random_portfolio(n, seed):
    rng = random.Random(seed)
    items, ys = [], []
    for _ in range(n):
        s = date(2025, 1, 1) + timedelta(days=rng.randint(0, 3000))
        bond = Bond(100, Decimal(rng.randint(0, 1500)) / 10000, s + timedelta(days=rng.randint(30, 365 * 30)),
                    rng.choice(list(Frequency)), rng.choice(list(DayCount)))
        items.append((bond, s))
        ys.append(rng.randint(-100, 3000) / 10000)
    return items, ys


def stage_stress(n, seed, reference_sample=300):
    failures = []
    items, ys = random_portfolio(n, seed)
    t0 = time.perf_counter()
    batch = compile_batch(items)
    fast = price_dirty(batch, np.array(ys))
    fast_seconds = time.perf_counter() - t0
    worst = 0.0
    for i in random.Random(seed + 1).sample(range(n), min(reference_sample, n)):
        ref = float(price_from_yield(items[i][0], items[i][1], str(ys[i])).dirty)
        worst = max(worst, abs(fast[i] - ref) / ref)
    if worst > PARITY_TOLERANCE:
        failures.append(f"stress parity {worst:.2e} exceeds {PARITY_TOLERANCE:.0e}")
    clean = fast - batch.accrued
    solved = solve_yields(batch, clean)
    yield_err = float(np.max(np.abs(solved - np.array(ys))))
    if yield_err > YIELD_TOLERANCE:
        failures.append(f"stress yield round trip error {yield_err:.2e}")
    if not np.all(fast > 0):
        failures.append("non-positive dirty price in stress set")
    bumped = price_dirty(batch, np.array(ys) + 1e-4)
    if not np.all(bumped < fast):
        failures.append("monotonicity violated in stress set")
    summary = {"bonds": n, "seed": seed, "reference_sampled": min(reference_sample, n),
               "max_relative_price_difference": worst, "max_yield_round_trip_error": yield_err,
               "compile_and_price_seconds": round(fast_seconds, 4)}
    return summary, failures


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m src.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run the sample evaluation")
    run.add_argument("--input", default="data/sample_bonds.json")
    run.add_argument("--output", default="output/report.json")
    run.add_argument("--stress-bonds", type=int, default=5000)
    run.add_argument("--seed", type=int, default=2024)
    args = parser.parse_args(argv)

    started = time.perf_counter()
    rows, parity, failures = stage_input_file(args.input)
    print(f"STAGE 1: {len(rows)} bonds from {args.input} (reference engine, fast-engine parity checked)")
    print(f"{'name':<36}{'dirty':>18}{'clean':>18}{'solved yield':>18}{'mod.dur':>18}")
    for r in rows:
        print(f"{r['name']:<36}{r['dirty']:>18}{r['clean']:>18}{r['solved_yield']:>18}{r['modified_duration']:>18}")
    print(f"max relative fast-vs-reference difference: {parity:.2e}\n")

    summary, bad = stage_stress(args.stress_bonds, args.seed)
    failures += bad
    print(f"STAGE 2: {summary['bonds']} unseen random bonds (seed {summary['seed']})")
    for k, v in summary.items():
        print(f"  {k}: {v}")

    elapsed = time.perf_counter() - started
    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    report = {"stage1": rows, "stage1_max_parity": parity, "stage2": summary, "failures": failures,
              "elapsed_seconds": round(elapsed, 2)}
    with open(args.output, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print(f"\nreport written to {args.output} in {elapsed:.1f}s")
    if failures:
        print("\nFAILED CHECKS:")
        for f in failures:
            print("  -", f)
        return 1
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())