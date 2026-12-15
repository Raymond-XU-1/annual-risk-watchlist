"""Verify the 55 external price windows using private price files or saved aggregates.

Run with no argument to check the derived sums and original snapshot receipt.
For a fresh calculation supply a directory containing one dated adjusted-close CSV
per external ticker plus SPY.csv. Column names are date and adjusted_close.
Dates use ISO format and must be in increasing order. Include at least 64 prior
closes and 63 later sessions. This module never downloads or publishes prices.
"""
from pathlib import Path
import math, csv, argparse, hashlib
BASE = Path(__file__).resolve().parent

def read(path):
    with path.open(encoding="utf-8-sig",newline="") as stream:
        return list(csv.DictReader(stream))

def series(path):
    rows = read(path)
    price = {r["date"]: float(r["adjusted_close"]) for r in rows}
    if len(price)!=len(rows) or list(price)!=sorted(price) or not all(v>0 and math.isfinite(v) for v in price.values()):
        raise ValueError(f"Invalid price series for {path.name}")
    return price

def fresh(r, dates, folder):
    name=r["ticker"]
    source=folder/(name+".csv")
    p=series(source)
    origin=next(i for i,d in enumerate(dates) if d>r["filed"])
    if origin<43:
        raise ValueError("Too few prior prices")
    bounds=dates[origin-43:origin+63]
    if len(bounds)!=106 or [bounds[i] for i in [63,64,105]]!=[r["asof"],r["start"],r["end"]]:
        raise ValueError(f"Window mismatch for {name}")
    logret=[math.log(p[t]/p[u]) for u,t in zip(bounds,bounds[1:])]
    def negsq(t):
        return math.fsum(min(z,0.0)**2 for z in t)
    return dict(case=r["case"],ticker=name,asof=bounds[63],start=bounds[64],end=bounds[105],
                n=len(logret[63:]),negative_days=sum(z<0 for z in logret[63:]),
                prior21=negsq(logret[42:63]),prior63=negsq(logret[:63]),future42=negsq(logret[63:]),
                future_sum=math.fsum(logret[63:]),future_squares=math.fsum(v*v for v in logret[63:]),
                source_sha256=hashlib.sha256(source.read_bytes()).hexdigest())

def run():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--prices",type=Path,help="Directory with dated adjusted closes")
    ap.add_argument("--write-receipt",type=Path,help="New CSV for checked derived values")
    args=ap.parse_args()
    if args.write_receipt and not args.prices:
        ap.error("A new receipt requires source files")
    sample=[r for r in read(BASE/"inputs.csv") if r["cohort"] in ("Feb","Offcycle")]
    down=[r for r in sample if r["task"]=="down"]
    total={r["case"]:r for r in sample if r["task"]=="total"}
    if len({r["ticker"] for r in down})!=55 or len(total)!=55 or len(down)!=55:
        raise ValueError("Expected 55 paired cases")
    if args.prices:
        dates=list(series(args.prices/"SPY.csv"))
        rows=[fresh(r,dates,args.prices) for r in down]
    else:
        rows=read(BASE/"price_receipt.csv")
    idx={r["case"]:r for r in rows}
    if len(idx)!=55 or len(rows)!=55:
        raise ValueError("Unexpected receipt size")
    diffs=[[],[],[]]
    for r in down:
        z=idx[r["case"]]
        for k in ("asof","start","end","ticker"):
            if z[k]!=r[k] or z[k]!=total[r["case"]][k]:
                raise ValueError(k+" mismatch")
        if int(z["n"])!=42:
            raise ValueError("Incomplete target")
        def value(k):
            return float(z[k])
        v=math.sqrt(252*(value("future_squares")-value("future_sum")**2/42)/41)
        y=math.sqrt(252*value("future42")/42)
        roll=(math.sqrt(252*value("prior21")/21)+math.sqrt(252*value("prior63")/63))/2
        for line,new,stored in zip(diffs,[v,y,roll],[total[r["case"]]["actual"],r["actual"],r["rolling"]]):
            line.append(abs(new-float(stored)))
    print("Source", "adjusted close files" if args.prices else "saved return aggregates")
    print("55 issuers, 42 target returns per issuer, 165 comparisons")
    for title,line in zip(["Total","Downside","Rolling downside"],diffs):
        print(title,"max decimal error",format(max(line),".4g"))
    if max(map(max,diffs))>1.e-10:
        raise ValueError("Check date, vintage, units or corporate action revisions")
    if args.write_receipt:
        with args.write_receipt.open("x",encoding="utf-8",newline="") as out:
            w=csv.DictWriter(out,fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
if __name__=="__main__":
    run()
