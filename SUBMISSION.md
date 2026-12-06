# Problem 1 – High-Precision Bond Pricing Engine
**Candidate Name:** Ritik Kumar Singh
**Institution & Roll Identifier:** VIT Bhopal University | 23BAI11039
**GitHub Repository Link:** [https://github.com/Ritik3033/yubi-challenge-bond-pricing.git]
**Target Commit Hash:** [a68fb43a5afd0d71eb05faee9fcbff4034719c8e]

## 1. Problem Definition
Price fixed-income instruments deterministically from term sheets and market data: generate coupon schedules under real conventions (day counts, business-day rules, stubs, amortization, redemption premium), convert between yield and price, compute accrued interest and risk, value against a curve, and quantify price elasticity of demand. Identical inputs must give bit-identical outputs at high throughput.

## 2. Solution Approach with Use Case
1. A trader loads term sheets (JSON) and a quote (yield or clean price).
2. The engine derives settlement (T+n business days), builds and caches the schedule/cash flows.
3. It returns clean/dirty/accrued, yield, modified duration, convexity, DV01, Z-spread vs. a zero curve.
4. From RFQ observations it fits demand elasticity and translates a yield shock into a demand change.

Trade-offs: `Decimal` (40 digits) over `float` – slower but exact and auditable; zero runtime dependencies over NumPy – simpler reproducibility, lower peak throughput.

## 3. User Interface
CLI (`python -m bondengine demo|price|yield|bench`) plus JSON report.

## 4. System Architecture & Technical Approach
Dirty PV = Σ CFⱼ·(1+y/f)^(−eⱼ), e₀ = fraction of the current period remaining (ratio of day-count fractions), eⱼ = eⱼ₋₁ + 1 (regular) or + yf·f (stub). Coupon = outstanding × c × yf(start,end); ACT/ACT-ICMA splits stubs along the maturity-anchored lattice (Rule 251). Prices are per 100 outstanding.
- **Schedules:** backward from maturity; month arithmetic re-anchors on the maturity day (no clamp drift); EOM flag; long/short first stub via `first_coupon`.
- **Yield solve:** Newton with analytic derivative inside a maintained bracket, bisection fallback → monotone convex price curve converges in ~6 steps to 1e-24.
- **Risk:** closed-form Macaulay/modified/convexity from the same exponent vector (one pass).
- **Curve:** log-linear discount factors; Z-spread solved by the same safeguarded Newton, with exp(−z·t) factored so discount factors are computed once.
- **Elasticity:** OLS on ln Q = a + ε ln P (with standard error, R²); chain rule yield→price (duration+convexity)→quantity; Lerner markup 1/|ε|.
- `lru_cache` on the frozen `Bond` dataclass makes schedule generation a one-off cost per term sheet; batch pricing uses `ProcessPoolExecutor.map` (order preserving).

## 5. Invariants, Concurrency & Edge Conditions
Invariants (tests): par price exactly 100 at y = coupon on a coupon date; zero-coupon and two-period prices match closed form to 1e-30; clean + accrued = dirty; price strictly decreasing in yield; yield↔price round trip < 1e-18 over a 250-bond random universe incl. negative yields; analytic duration/convexity/DV01 agree with bump-and-reprice (1e-5…1e-6); amortizing principal sums to face; serial and parallel batches are bit-identical.
Edge cases: Feb-29/month-end maturities, holidays rolling across month end, long first stub, last-period pricing, settlement ≥ maturity or < issue, NaN/∞/non-positive inputs, yields ≤ −100% of the period, unsolvable prices, invalid amortization dates. Pricing is pure; shared state is an immutable cache (no races).

## 6. Empirical Benchmarks & Performance Metrics
Environment: Windows 11, Python 3.14, 4 logical processors; seeded universe (seed 7; 5,000 bonds; 6M–30Y; all conventions). Latency per call:

| Operation | p50 | p99 |
|---|---|---|
| price, warm cache | 476.6 µs | 1,602 µs |
| price, cold (build schedule) | 964.7 µs | 42,927 µs* |
| yield from price | 3,827 µs | 12,755 µs |

*p99 dominated by first-call calendar JSON load. Serial throughput: 1,792 prices/s. With 2 workers: 465 prices/s, i.e. slower, because per-task pickling and process start-up on Windows (spawn, cold per-process caches) outweigh the work; results stayed bit-identical. No speed-up is claimed. `demo` and `pytest` (32 passed) verified locally; Docker build not run (college network blocks Docker).

## 7. Trade-Off Analysis & Scalability Limits
Exactness vs. speed (Decimal). Cache memory grows with distinct term sheets (bounded at 65,536 entries). At 10× load (~35k prices/s) the bottleneck is Decimal multiply/`**` in the PV loop (per-flow cost ≈ 4 µs) and pickling in batches. Remediation: integer fixed-point or a Rust/C core with `Decimal` fall-back for audit, vectorized discount ladders for shared schedules, shard by ISIN across workers with a warm per-process cache, and persistent pre-built cash-flow tables.

## 8. AI Assistance Audit Log
Tool: Claude (Anthropic) generated the code, tests and this write-up draft. Flaws found in AI output and fixed:
1. A draft `risk_measures` kept a nonsensical leftover placeholder line (dead sum over an empty tuple); removed and verified by finite-difference tests.
2. A first Z-spread solver mixed regula-falsi with a misused loop variable and recomputed the whole curve per iteration (slow); replaced with a safeguarded Newton on pre-discounted legs.
3. Tests compared Decimal results in the default 28-digit context against 40-digit engine output, causing false failures at ~1e-27; fixed with a wide test context and explicit tolerances.
4. `Bond` validation compared a NaN coupon before checking finiteness, raising `InvalidOperation` instead of `ValueError`; caught by the garbage-input test, order corrected.
