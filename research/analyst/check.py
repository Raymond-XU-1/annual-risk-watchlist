"""Verify watchlist source years, quoted text and consolidated margin calculations."""
import argparse
import csv
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIELDS = "risk,change,state,prior_source,prior_anchor,current_source,current_anchor,check_source,check_anchor,financial_channel,metric,next_question,assessment".split(",")


def read(path,fields=None):
    with path.open(encoding="utf-8-sig",newline="") as f:
        reader=csv.DictReader(f)
        if fields and reader.fieldnames != fields:
            raise ValueError(f"Wrong columns in {path.name}")
        return list(reader)


def check(manifest,folder):
    cfg=json.loads(manifest.read_text())
    docs={key:(ROOT/path).read_text() for key,path in cfg["sources"].items()}
    issues=read(folder/"watchlist.csv", FIELDS)
    quotes=0
    for i,r in enumerate(issues,1):
        if r["change"] not in {"new","expanded","reduced","removed","repeated"} or r["state"] not in {"prospective","realized","unclear"}:
            raise ValueError(f"Invalid label in row {i}")
        if not all(r[k] and r[k].strip() for k in ("risk","financial_channel","metric","next_question","assessment")):
            raise ValueError(f"Incomplete analyst entry in row {i}")
        for prefix,optional in (("prior",r["change"]=="new"),("current",r["change"]=="removed"),("check",True)):
            key,anchor = r[prefix+"_source"],r[prefix+"_anchor"]
            if optional and key==anchor=="":
                continue
            if key not in docs or not anchor.strip() or anchor not in docs[key]:
                raise ValueError(f"Invalid {prefix} source or anchor in row {i}")
            year,section=key.split("-")
            if prefix in ("prior","current") and year!=str(cfg[prefix]):
                raise ValueError(f"Wrong source year in row {i}")
            if prefix=="check" and section not in {"7","8"}:
                raise ValueError(f"Use MD&A or the financial statements for the financial check in row {i}")
            if prefix=="check" and section in {r[k].split("-")[-1] for k in ("prior_source","current_source") if r[k]}:
                raise ValueError(f"Cross-check must use a different section in row {i}")
            quotes+=1
    formulas=cfg.get("metrics", {
        "gross_margin_pct":{"operation":"percent","columns":["gross_profit","net_sales"]},
        "operating_margin_pct":{"operation":"percent","columns":["operating_income","net_sales"]},
    })
    metrics=read(folder/"metrics.csv",["fy",*formulas])
    inputs={r["fy"]:r for r in read(ROOT/cfg["kpis"])}
    years={str(cfg["prior"]),str(cfg["current"])}
    if len(metrics)!=2 or {r["fy"] for r in metrics}!=years:
        raise ValueError("Expected the two fiscal years exactly once")
    for r in metrics:
        data=inputs[r["fy"]]
        for output,definition in formulas.items():
            values=[Decimal(data[col]) for col in definition["columns"]]
            if definition["operation"]=="percent":
                numerator,denominator=values
                value=(100*numerator/denominator).quantize(Decimal(".01"),ROUND_HALF_UP)
            elif definition["operation"]=="difference":
                first,second=values
                value=first-second
            elif definition["operation"]=="amount":
                value,=values
            else:
                raise ValueError(f"Unsupported metric formula for {output}")
            if Decimal(r[output])!=value:
                raise ValueError(f"Incorrect {output} for FY{r['fy']}")
    if not (folder/"review.md").read_text().strip():
        raise ValueError("Missing written review")
    print(f"{len(issues)} watchlist entries, {quotes} exact anchors, {len(metrics)*len(formulas)} annual metric values verified.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest",type=Path)
    p.add_argument("folder",type=Path)
    args=p.parse_args()
    check(args.manifest,args.folder)
