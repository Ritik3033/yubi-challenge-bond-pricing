# Yubi Challenge - Problem 1: High-Precision Bond Pricing Engine

**Candidate:** Ritik Kumar Singh | **Registration No.:** 23BAI11039

Deterministic fixed-income pricing in exact `Decimal` arithmetic: term-sheet conventions,
day counts, schedules, cash flows, yield/price/accrued, risk, curve pricing + Z-spread, and
price elasticity of demand. Runtime has **zero third-party dependencies**.

## Run (one command, ~10 s)
```
make run          # docker build + docker run on data/sample_bonds.json
```
No Docker/make: `PYTHONPATH=src python3 -m bondengine demo` (Python 3.12). Writes `out/report.json`.
Tests: `make test` (32 tests, ~2 s). Single bond: `python -m bondengine yield --id SAMPLE-GSEC-2033 --settle 2026-12-08 --value 101.19`.

## Execution flow
`io.py` (term sheet -> `Bond`) -> `schedule.py` (backward-from-maturity lattice, stubs, EOM, BDC)
-> `bond.py::prepare` (cached cash flows: interest on outstanding balance, amortization, redemption)
-> `pricing.py` (settle -> exponents -> PV; safeguarded Newton for yield; analytic risk)
-> `curves.py` (log-linear DF zero curve, Z-spread) / `elasticity.py` (demand fit, yield link)
-> `batch.py` (order-preserving parallel pricing) / `bench.py` (seeded universe + latency stats).

## Conventions (all explicit, all tested)
Day counts ACT/360, ACT/365F, 30/360, 30E/360, ACT/ACT-ISDA, ACT/ACT-ICMA (stubs split along the
coupon lattice). BDC: unadjusted/following/modified following/preceding with holiday calendars.
Prices are per 100 of **outstanding** principal. Street yield, compounding at coupon frequency.
Accrual dates are unadjusted; payment dates are adjusted (used for curve discounting only).
