import argparse
import sys
from datetime import date
from decimal import Decimal

from . import demo, bench
from .io import load_bonds
from .pricing import accrued_interest, price_from_yield, risk_measures, yield_from_price


def main(argv=None):
    ap = argparse.ArgumentParser(prog="bondengine")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo"); d.add_argument("--data", default="data"); d.add_argument("--out", default="out")
    d.add_argument("--n-bench", type=int, default=3000)
    b = sub.add_parser("bench"); b.add_argument("--n", type=int, default=3000); b.add_argument("--workers", type=int, default=2)
    for name in ("price", "yield"):
        p = sub.add_parser(name)
        p.add_argument("--bonds", default="data/sample_bonds.json"); p.add_argument("--id", required=True)
        p.add_argument("--settle", required=True, help="YYYY-MM-DD settlement date")
        p.add_argument("--value", required=True, help="yield as fraction (price cmd) or clean price (yield cmd)")
    a = ap.parse_args(argv)
    if a.cmd == "demo":
        demo.run(a.data, a.out, a.n_bench)
    elif a.cmd == "bench":
        import json; print(json.dumps(bench.run(a.n, workers=a.workers), indent=2))
    else:
        bond = next(x for x in load_bonds(a.bonds) if x.id == a.id)
        st = date.fromisoformat(a.settle)
        if a.cmd == "price":
            r = price_from_yield(bond, st, Decimal(a.value)); y = r.yld
            print(f"clean={r.clean} dirty={r.dirty} accrued={r.accrued}")
        else:
            y = yield_from_price(bond, st, Decimal(a.value)); print(f"yield={y}")
        print(risk_measures(bond, st, y))
    return 0


if __name__ == "__main__":
    sys.exit(main())
