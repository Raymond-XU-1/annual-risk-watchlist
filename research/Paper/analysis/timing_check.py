"""Reconcile the timing experiment by issuer and filing date.

With no arguments, reproduce the figure from local computed forecasts.
Use --project PATH to refresh with the two private programme output files.
No stock price history is included or required here.
"""
from pathlib import Path
from statistics import mean
import csv
import argparse
from math import isclose

ROOT = Path(__file__).resolve().parent


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as src:
        return list(csv.DictReader(src))


def refresh(project):
    base = project / "post_presentation"
    revisions = read(base / "forecast_transfer/output/revision_cases.csv")
    comparison = read(base / "programme/replication/results/predictions.csv")
    check = {(r["ticker"], r["filed"], r["origin"]): r
             for r in comparison if r["task"] == "total"}
    assert len(check) == 438
    rows = []
    fields = ["group","ticker","filing_date","end_short","start_long","end_main",
              "latest_old","latest_update","actual","filed_blend","day21",
              "roll63","simple_mean","blend"]
    for r in revisions:
        if r["group"] == "calendar":
            continue
        key = (r["ticker"],r["filing_date"])
        keep = (*key,"later") in check
        if keep:
            for origin,pred in (("later","filed_blend"),("refresh","blend")):
                c = check[(*key,origin)]
                assert r["end_main"] == c["end"]
                assert isclose(float(r["actual"]),float(c["actual"]))
                assert isclose(float(r[pred]),float(c["published_blend"]))
        rows.append({**{k:r[k] for k in fields},"matched":int(keep)})
    with (ROOT / 'matched_prices.csv').open("w", newline="") as out:
        wr = csv.DictWriter(out, rows[0],lineterminator="\n")
        wr.writeheader()
        wr.writerows(rows)


def matched():
    panel = read(ROOT / "matched_prices.csv")
    assert len(panel)==len({(r["ticker"],r["filing_date"]) for r in panel})==224
    assert {r["ticker"] for r in panel if r["matched"]=="0"}=={"AEP","AAL","LUV","MATX","FDX"}
    selected = [r for r in panel if r["matched"]=="1"]
    for row in selected:
        assert row["latest_old"] < row["filing_date"] < row["end_short"] < row["start_long"] < row["end_main"]
        assert row["latest_update"] < row["end_short"]
        assert isclose((float(row["day21"])+float(row["roll63"]))/2,float(row["simple_mean"]))
    assert len(selected)==219 and len({r["ticker"] for r in selected})==91
    results = []
    for group,n in zip(("prior49","FY2026","external","new_dates","all"),(49,7,138,25,219)):
        s = [r for r in selected if group in (r["group"],"all")]
        assert len(s)==n
        losses = {k:mean(abs(float(x["actual"])-float(x[k]))*100 for x in s)
                  for k in ("filed_blend","roll63","simple_mean","blend")}
        results.append({"group":group,"n":n,**losses})
    for key,v in (("filed_blend",9.847),("blend",8.855),("roll63",9.537),("simple_mean",9.276)):
        assert round(results[-1][key],3)==v
    return results


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--project",type=Path)
    p=parser.parse_args().project
    if p:
        refresh(p)
    for r in matched():
        print(r['group'],r['n'],*(f"{r[k]:.4f}" for k in ["filed_blend","roll63","simple_mean","blend"]))
    print("PASS 219 matched filing pairs, 91 issuers, four price references.")

