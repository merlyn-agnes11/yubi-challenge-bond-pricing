# High-Precision Bond Pricing Engine

Yubi Engineering Campus Challenge, Problem 1.

A bond pricing engine with two cross-checking implementations, a yield solver that cannot diverge, a REST API, a web interface and an automated verification suite.

## Run it (one command)

```
make run
```

or, with Docker only:

```
docker build -t yubi-bond-engine .
docker run --rm yubi-bond-engine
```

This prices the bundled sample file (`data/sample_bonds.json`) and then prices 5,000 randomly generated bonds the engine has never seen (fixed seed, so the run is reproducible). The fast engine is compared against the reference engine on a random sample of 300 of them, and the solver round trip, positivity and monotonicity checks are applied as well. It prints a pass/fail report, writes `output/report.json`, and exits with code 0 only if every check passes.

To use the web interface locally:

```
make serve
```

Then open http://localhost:8000.

## What it does

| Capability | Where |
|---|---|
| Day-count conventions: 30/360, 30E/360, ACT/360, ACT/365F, ACT/ACT ISDA | `src/core/conventions.py` |
| Coupon schedules, built backward from maturity (no end-of-month drift) | `src/core/schedule.py` |
| Clean price, dirty price, accrued interest | `src/core/pricing_reference.py` |
| Yield from price (Newton inside a bracket) | `src/core/solver.py` |
| Modified and Macaulay duration, convexity, DV01, yield elasticity | `src/core/risk.py` |
| Vectorised NumPy engine for large batches and scenarios | `src/core/fast_engine.py` |
| REST API and audit log (SQLite) | `src/api/`, `src/storage/` |
| Web UI (plain HTML, CSS, JS) | `src/web/` |

## Design: two engines that check each other

1. **Reference engine** uses Python `Decimal` at 50 digits, and day-count fractions are exact `Fraction`s. It is slow but has no binary rounding error, so it is the standard for correctness.
2. **Fast engine** uses NumPy `float64` over padded arrays. It is built for throughput.

Both use the same cash-flow builder, so a disagreement can only come from the arithmetic and not from the schedule logic. A differential test prices the same bonds in both engines and fails if they diverge beyond a stated tolerance. That check runs on the sample file, on property-based random inputs and on the stress workload.

## Design: the yield solver

Plain Newton's method can overshoot and diverge on a steep curve, for example a 30-year zero-coupon bond at a very low yield. The solver here keeps a bracket `[lo, hi]` around the root. It takes a Newton step when that step stays inside the bracket and is shrinking fast enough. Otherwise it bisects. The result is guaranteed to converge, and the bracket always shrinks. `naive_newton_yield` is kept in the repo as the baseline the tests compare against.

## Tests

```
make test
```

or `python -m pytest -q`.

| Layer | Purpose |
|---|---|
| `tests/unit` | each function against hand-checked values |
| `tests/invariants` | Hypothesis properties: price falls as yield rises, price(solve(price)) round-trips, a par bond prices at par, and so on |
| `tests/integration` | API, command-line runner and web server end to end |
| `tests/adversarial` | hostile inputs: NaN, infinity, absurd yields, malformed dates, path traversal |

## Project layout

```
README.md  SUBMISSION.md  Dockerfile  Makefile  requirements.txt
src/        core/ (maths)  services/  api/  storage/  web/  cli.py
tests/      unit/  invariants/  integration/  adversarial/
data/       sample_bonds.json
benchmarks/ bench_engines.py
```

## Measured results (author's machine)

Numbers below were produced by the commands shown and are not estimates. Hardware details are in `benchmarks/results.json`.

- Docker build from scratch: 22.8 s. Container run (sample plus 5,000 stress bonds): 1.0 s.
- Largest fast-versus-reference price difference: 1.41e-15 on the sample file, 1.405e-14 on the stress set (300 sampled bonds).
- Largest yield round-trip error (price, then solve, then compare): 5.13e-13.
- Fast engine speed-up over the reference engine: 75.7x on pricing alone. **This excludes the one-time cost of compiling the bond batch.** End to end, including compilation, the gain is about 3x. Reproduce with `python -m benchmarks.bench_engines`.

## Known limitations

- The fast engine's yield domain is narrower than the reference engine's. Yields near the floor of `-frequency` raise a clear error, and callers should use the reference engine there.
- The fast engine is float64, so it carries about 1e-14 relative error. It is not suitable for settlement-grade amounts.
- Sample data has inputs only. Expected values for the sample file come from the reference engine, which is verified independently by the unit and invariant tests, not from an external source.
- Only fixed-coupon bullet bonds are supported, with frequencies 1, 2, 4 and 12. There is no callable, floating-rate or inflation-linked support.
- "Price elasticity of demand" in the problem text is not implemented. This engine reports yield elasticity of price. If the coordinator confirms that the demand version is wanted, it can be added as a separate module.