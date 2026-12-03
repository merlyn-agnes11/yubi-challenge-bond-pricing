# Submission

- **Problem Number & Title:** Problem 1, High-Precision Bond Pricing Engine
- **Candidate Name:** Merlyn Agnes L
- **Institution & Roll Identifier:** Madras Institute of Technology, Anna University | 2023503001
- **GitHub Repository Link:** https://github.com/merlyn-agnes11/yubi-challenge-bond-pricing
- **Target Commit Hash:** e6fa6145368492beeae4c20a7f7d196def6a5b8c (code frozen here; the final commit differs only by this header line)

## 1. Problem Definition
Price fixed-coupon bonds exactly (clean, dirty, accrued), recover yield from price, and report risk (duration, convexity, DV01). "Price elasticity of demand" is mentioned but no demand data is given, so I report yield elasticity of price (-modified duration x yield) and flag this as an open interpretation.

## 2. Solution Approach with Use Case
1. A user enters a bond and settlement date through the web UI, REST API or batch file.
2. The reference engine prices it in 50-digit arithmetic; a solver inverts price to yield; risk follows.
3. `make run` prices the sample file, then 5,000 unseen random bonds, and exits non-zero on any failed check.

**Trade-off:** two engines. The slow exact one is the oracle; the fast one serves volume. Their disagreement is itself a test.

## 3. User Interface Design
Plain HTML/CSS/JS (no framework, no build step), white and navy. Pages: price, solve yield, risk (with price-yield curve), batch (paste, upload, CSV), run history. The browser never uses floats for prices: percentages are shifted as text, rounding uses BigInt.

## 4. System Architecture & Technical Approach
Dirty price = sum of CF_i / (1 + y/f)^(w+i), where w is the day-count fraction to the first coupon. Accrued = face x coupon x fraction of the current period elapsed; clean = dirty - accrued. Yields are floored at -f so the growth factor stays positive.
- **Reference:** `Decimal` (50 digits) with exact `Fraction` day counts; schedules built backward from maturity to avoid end-of-month drift.
- **Fast:** NumPy float64 over padded rectangular arrays, built from the same cash-flow code so only arithmetic can differ.
- **Solver:** Newton inside a bracket; it bisects when a step leaves the bracket or fails to at least halve the previous step. A naive Newton solver is kept as the baseline.
- FastAPI/Pydantic validation; SQLite audit log.

## 5. Invariants, Concurrency & Edge Conditions
**Invariants (property-based with Hypothesis):** price strictly falls as yield rises; par bond at coupon yield prices at par; solve(price(y)) returns y; dirty = clean + accrued; fast and reference engines agree within 1e-12.
**Edge cases tested:** leap-year end-of-month maturity, negative and 45% yields, 30-year zero-coupon, settlement in the last period, NaN/infinite/overflowing yields, malformed dates, unknown JSON fields, path traversal. SQLite uses a connection per operation, WAL mode and a 15 s timeout.
**Result:** 158 tests passed in 9.84 s (one third-party deprecation warning).

## 6. Empirical Benchmarks & Performance Metrics
Environment: Windows 11, Intel64 Family 6 Model 154 (16 logical CPUs), Python 3.12.10, NumPy 2.5.5; 2,000 bonds, 200 yield solves, seed 2024; `python -m benchmarks.bench_engines`, median of 5 repeats

| Task | Reference | Fast | Ratio |
|---|---|---|---|
| Price 2,000 bonds (excl. compile) | 0.679 s | 0.0090 s | 75.7x |
| Price incl. 0.215 s compile | 0.679 s | 0.224 s | 3.0x |
| Solve 200 yields | 0.352 s | 0.0070 s | 50.6x |

Stress run (5,000 random unseen bonds, seed 2024): max fast-vs-reference relative difference 1.41e-15 on the 10-bond sample file and 1.405e-14 on 300 sampled stress bonds; max yield round-trip error 5.13e-13 over all 5,000. Docker build 22.8 s; container run 1.0 s. All figures are from my machine.

## 7. Trade-Off Analysis & Scalability Limits
- The 75.7x gain excludes compilation; end to end it is about 3x. **Compilation (Python schedule building) is the bottleneck**, not the arithmetic.
- The fast engine's yield domain is narrower (floor -0.5f) and it carries about 1e-14 relative error: use the reference engine for edge yields and exact amounts.
- At 10x scale, remediate by caching compiled schedules per bond and moving compilation to a worker pool, or vectorising schedule generation. Not built or benchmarked.
- Fixed-coupon bullet bonds only; frequencies 1, 2, 4, 12.

## 8. AI Assistance Audit Log
**Tools:** Claude (Anthropic) as architect and reviewer; I ran and tested all code locally.

**Flaw 1: NaN from an overflowing yield.** The AI-written fast engine padded short bonds with zero cash flows. A very large yield made the growth factor overflow to infinity, and 0 x infinity = NaN silently corrupted prices. Adversarial tests exposed it. Fix: reject any non-finite growth factor with a clear error, plus regression tests.

**Flaw 2: solver stalling.** The first bracketed solver could hit its iteration cap because Newton steps stayed inside the bracket while barely shrinking it. Fix: require each step to at least halve the previous one, otherwise bisect; tolerance made relative rather than absolute.
