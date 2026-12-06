"""End-to-end demo on sample data: python -m bondengine demo"""
from __future__ import annotations

import json
import os
from datetime import date
from decimal import Decimal
from pathlib import Path

from . import bench, elasticity as el
from .curves import price_from_curve, z_spread
from .io import curve_from_dict, load_bonds, load_json
from .pricing import (accrued_interest, price_from_yield, q, risk_measures, settlement_date,
                      yield_from_price)


def run(data_dir: str = "data", out_dir: str = "out", n_bench: int = 3000):
    d = load_json(os.path.join(data_dir, "sample_bonds.json"))
    bonds = {b.id: b for b in load_bonds(os.path.join(data_dir, "sample_bonds.json"))}
    trade = date.fromisoformat(d["as_of"])
    curve = curve_from_dict(d["curve"])
    report = {"as_of": str(trade), "bonds": [], "elasticity": {}, "benchmark": {}}

    print(f"Trade date {trade}\n")
    print(f"{'bond':22}{'settle':12}{'clean':>11}{'accrued':>10}{'yield %':>10}{'modDur':>8}{'DV01':>9}{'Zspd bp':>9}")
    for bid, quote in d["quotes"].items():
        b = bonds[bid]
        st = settlement_date(b, trade)
        if "yield_pct" in quote:
            y = Decimal(str(quote["yield_pct"])) / 100
            clean = price_from_yield(b, st, y).clean
        else:
            clean = Decimal(str(quote["clean_price"]))
            y = yield_from_price(b, st, clean)
        rk = risk_measures(b, st, y)
        acc = accrued_interest(b, st)
        zs = z_spread(b, st, curve, clean)
        # sanity: curve repricing at the solved spread must return the quoted clean price
        assert abs(price_from_curve(b, st, curve, zs)[0] - clean) < Decimal("1e-12")
        print(f"{bid:22}{str(st):12}{q(clean):>11}{q(acc, 4):>10}{q(y * 100, 4):>10}"
              f"{q(rk.modified, 3):>8}{q(rk.dv01, 5):>9}{q(zs * 10000, 1):>9}")
        report["bonds"].append({"id": bid, "settle": str(st), "clean": str(q(clean, 8)),
                                "accrued": str(q(acc, 8)), "yield": str(q(y, 12)),
                                "mod_duration": str(q(rk.modified, 8)), "dv01": str(q(rk.dv01, 8)),
                                "z_spread_bp": str(q(zs * 10000, 4))})

    obs = d["rfq_observations"]
    fit = el.fit_constant_elasticity([float(x) for x in obs["price"]], [float(x) for x in obs["quantity_mm"]])
    b = bonds[obs["bond"]]; st = settlement_date(b, trade)
    y = yield_from_price(b, st, Decimal(str(obs["price"][3])))
    rk = risk_measures(b, st, y)
    resp = el.quantity_response_to_yield_shift(fit.elasticity, float(rk.modified), float(rk.convexity), 0.0010)
    print(f"\nDemand elasticity ({obs['bond']}): {fit.elasticity:.3f} +/- {fit.std_err:.3f}  R2={fit.r2:.3f}"
          f"  | yield-elasticity of price: {el.yield_elasticity_of_price(float(rk.modified), float(y)):.3f}"
          f"  | +10bp yield => quantity demanded {resp * 100:+.2f}%")
    report["elasticity"] = {"demand": fit.elasticity, "std_err": fit.std_err, "r2": fit.r2,
                            "qty_response_to_plus_10bp": resp, "optimal_markup": el.optimal_markup(fit.elasticity)}

    report["benchmark"] = bench.run(n_bonds=n_bench, workers=2)
    print("\nBenchmark:", json.dumps(report["benchmark"]))
    Path(out_dir).mkdir(exist_ok=True)
    Path(out_dir, "report.json").write_text(json.dumps(report, indent=2))
    print(f"\nWrote {out_dir}/report.json")
