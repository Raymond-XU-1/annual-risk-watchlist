"""Check all return windows from a calendar join, Decimal arithmetic and explicit sample variance."""
import argparse
import csv
from decimal import Decimal, getcontext
from pathlib import Path
getcontext().prec = 42
ROOT = Path(__file__).resolve().parent


def check(inputs, results):
    calendar = [r["date"] for r in csv.DictReader((inputs/"sessions.csv").open())]
    windows = list(csv.DictReader((results/"windows.csv").open()))
    largest = Decimal(0)
    for row in windows:
        p = {r["date"]:Decimal(r["adjusted_close"]) for r in csv.DictReader((inputs/(row["ticker"]+".csv")).open())}
        earlier = [i for i,d in enumerate(calendar) if d < row["filed"]][-63:]
        later = [i for i,d in enumerate(calendar) if d > row["filed"]][:63]
        for name, index in [('pre_filing_63',earlier),('post_days_1_21',later[:21]),('post_days_22_63',later[21:])]:
            vals = [p[calendar[i]].ln()-p[calendar[i-1]].ln() for i in index]
            mean = sum(vals)/len(vals)
            rv = (252*sum((v-mean)**2 for v in vals)/(len(vals)-1)).sqrt()
            err = abs(rv-Decimal(row[name]))
            if err > Decimal("1e-10"):
                raise ValueError(f"Independent calculation disagrees on {row['filed']} {name}")
            largest=max(largest,err)
    print(f"{len(windows)*3} realized volatility calculations independently reproduced. Largest absolute difference {largest:.2E}.")


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--inputs", type=Path, default=ROOT/"local_inputs")
    cli.add_argument("--out", type=Path, default=ROOT/"results")
    args=cli.parse_args()
    check(args.inputs,args.out)
