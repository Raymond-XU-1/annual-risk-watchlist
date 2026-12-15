"""Prepare Apple annual MD&A, financial statements and consolidated KPI inputs."""
import argparse
import csv
from datetime import date
from decimal import Decimal
import json
from pathlib import Path
import re
from lxml import html

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "analyst/local_inputs"
TAGS = {"net_sales":"RevenueFromContractWithCustomerExcludingAssessedTax",
        "gross_profit":"GrossProfit","operating_income":"OperatingIncomeLoss"}


def prepare(year, path, record):
    doc = html.fromstring(path.read_bytes(), parser=html.HTMLParser(encoding="utf-8"))
    period = date.fromisoformat(record["url"].split("-")[-1][:8])
    def dei(key):
        return [" ".join(e.text_content().split()) for e in doc.xpath('//*[@name=$n]', n="dei:"+key)]
    if ("AAPL" not in dei("TradingSymbol") or "10-K" not in dei("DocumentType") or
            not any(v in (period.isoformat(), period.strftime("%B %d, %Y")) for v in dei("DocumentPeriodEndDate"))):
        raise ValueError("Filing identity mismatch")
    contexts = []
    for node in doc.iter("xbrli:context"):
        tags = {e.tag:e.text for e in node.iter()}
        if tags.get("xbrli:enddate") != period.isoformat() or "xbrli:segment" in tags or "xbrli:scenario" in tags:
            continue
        if tags.get("xbrli:identifier") != "0000320193":
            continue
        start = date.fromisoformat(tags["xbrli:startdate"])
        if 350 <= (period-start).days <= 380:
            contexts.append(node.get("id"))
    if len(contexts)!=1:
        raise ValueError("Annual consolidated context is ambiguous")
    kpis = {}
    for name, tag in TAGS.items():
        facts = doc.xpath('//*[@name=$n and @contextref=$c]',n="us-gaap:"+tag,c=contexts[0])
        vals = {Decimal(f.text_content().replace(",","")) * Decimal(10)**int(f.get("scale","0")) *
                (-1 if f.get("sign")=="-" else 1) / 1000000 for f in facts if f.get("unitref","").lower()=="usd"}
        if len(vals)!=1:
            raise ValueError("Conflicting or missing fact: "+tag)
        kpis[name] = vals.pop()
    for el in doc.xpath("//script|//style|//*[local-name()='ix:header']"):
        el.drop_tree()
    for el in doc.xpath("//td|//th"):
        el.tail = " | "+(el.tail or "")
    for el in doc.xpath("//p|//tr|//div|//br"):
        el.tail = "\n"+(el.tail or "")
    lines = [" ".join(s.split()) for s in doc.text_content().splitlines() if s.strip()]
    for item, start, end in [('7','7','7A'),('8','8','9')]:
        def heading(num):
            return next(i for i,t in enumerate(lines) if re.match(r"^Item "+num+r"\.\s+[A-Za-z]",t,re.I) and len(t)>15)
        first,last=heading(start),heading(end)
        if last-first<30:
            raise ValueError("Unexpected section bounds")
        (OUT/f"AAPL-{year}-item{item}.txt").write_text("\n".join(lines[first:last])+"\n")
    return {"fy":year,"period_end":str(period),"filed":record["filed"],**kpis,"unit":"USD millions","url":record["url"]}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fy2020",type=Path)
    parser.add_argument("fy2021",type=Path)
    args=parser.parse_args()
    files=json.loads((ROOT/"batch/filings.json").read_text())
    OUT.mkdir(exist_ok=True,parents=True)
    rows=[prepare(y,path,files[f"AAPL-{y}"]) for y,path in [(2020,args.fy2020),(2021,args.fy2021)]]
    with (OUT/"AAPL-kpis.csv").open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=rows[0]); writer.writeheader(); writer.writerows(rows)
