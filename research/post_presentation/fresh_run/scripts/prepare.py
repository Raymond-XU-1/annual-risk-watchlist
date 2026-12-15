"""Prepare two local SEC iXBRL filings in the layout used by the worked example."""
import argparse
import csv
from datetime import date
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from lxml import html

ROOT = Path(__file__).resolve().parents[1]
TAGS = {"net_sales": "RevenueFromContractWithCustomerExcludingAssessedTax",
        "gross_profit": "GrossProfit", "operating_income": "OperatingIncomeLoss"}


def extract(path, company, filing):
    doc = html.fromstring(path.read_bytes(), parser=html.HTMLParser(encoding="utf-8"))
    def facts(tag):
        return doc.xpath('//*[@name=$tag]', tag=tag)
    for key, value in {"TradingSymbol": company["ticker"], "DocumentType": "10-K",
                       "DocumentFiscalYearFocus": str(filing["fy"]), "EntityCentralIndexKey": company["cik"]}.items():
        if value not in [e.text_content().strip() for e in facts("dei:" + key)]:
            raise ValueError(f"Filing identity mismatch for {path.name}: {key}")
    end = date.fromisoformat(filing["period_end"])
    contexts = set()
    for ctx in doc.iter("xbrli:context"):
        parts = {e.tag:e.text for e in ctx.iter()}
        if ("xbrli:segment" in parts or "xbrli:scenario" in parts or parts.get("xbrli:identifier") != company["cik"]
                or parts.get("xbrli:enddate") != end.isoformat() or not parts.get("xbrli:startdate")):
            continue
        if 350 <= (end - date.fromisoformat(parts["xbrli:startdate"])).days <= 380:
            contexts.add(ctx.get("id"))
    row = {"fy": filing["fy"], "period_end": end.isoformat(), "unit":"USD millions"}
    for name, tag in TAGS.items():
        values = {Decimal(e.text_content().replace(",", "")) * Decimal(10)**int(e.get("scale", "0"))
                  * (-1 if e.get("sign") == "-" else 1) / 1000000 for e in facts("us-gaap:" + tag)
                  if e.get("contextref") in contexts and e.get("unitref", "").lower() == "usd"}
        if len(values) != 1 or not all(value.is_finite() for value in values):
            raise ValueError(f"Missing or inconsistent annual {name} for {path.name}")
        row[name] = values.pop()
    for e in doc.xpath("//script|//style|//*[local-name()='ix:header']"):
        e.drop_tree()
    for e in doc.xpath("//td|//th"):
        e.tail = " | " + (e.tail or "")
    for e in doc.xpath("//div|//p|//tr|//br"):
        e.tail = "\n" + (e.tail or "")
    lines = [" ".join(s.split()) for s in doc.text_content().splitlines() if s.strip()]
    def heading(key):
        matches = [i for i,s in enumerate(lines) if re.match(r"^Item " + key + r"\.\s+[A-Za-z]", s, re.I)]
        if len(matches) != 1:
            raise ValueError(f"Ambiguous or missing heading {key} in {path.name}")
        return matches[0]
    sections = {}
    for key, stop in (("1A","1B"), ("7","7A"), ("8","9")):
        start, finish = heading(key), heading(stop)
        if finish - start < 30:
            raise ValueError(f"Unexpected bounds for Item {key}")
        sections[key] = "\n".join(lines[start:finish]) + "\n"
    return row, sections


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("spec", type=Path)
    cli.add_argument("earlier", type=Path)
    cli.add_argument("later", type=Path)
    args = cli.parse_args()
    company = json.loads(args.spec.read_text())
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*", company["ticker"]):
        raise ValueError("Expected a ticker without path separators")
    prior, later = company["filings"]
    if later["fy"] != prior["fy"] + 1 or later["filed"] <= prior["filed"]:
        raise ValueError("Expected consecutive fiscal years in filing order")
    dest = ROOT / "inputs" / f"{company['ticker']}-{prior['fy']}-{later['fy']}"
    if dest.exists():
        cli.exit(1, f"Inputs already exist at {dest}. Use them or prepare in a fresh copy.\n")
    dest.parent.mkdir(exist_ok=True)
    prefix = dest.relative_to(ROOT)
    manifest = dict(prior=prior["fy"], current=later["fy"], filings=company["filings"],
                    kpis=str(prefix / "kpis.csv"), sources={})
    with TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp) / "prepared"
        stage.mkdir()
        rows = []
        for filing, path in zip(company["filings"], [args.earlier,args.later]):
            row, sections = extract(path, company, filing)
            rows.append(row)
            for section, text in sections.items():
                key = f"{filing['fy']}-{section}"
                (stage / (key+".txt")).write_text(text)
                manifest["sources"][key] = str(prefix / (key+".txt"))
        with (stage/"kpis.csv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
        inputs = {**manifest["sources"], "kpis": manifest["kpis"]}
        manifest["sha256"] = {
            key: hashlib.sha256((stage / Path(path).name).read_bytes()).hexdigest()
            for key, path in inputs.items()
        }
        (stage/"case.json").write_text(json.dumps(manifest, indent=2)+"\n")
        stage.rename(dest)
    print(f"Prepared six sections and two annual KPI records at {prefix}/case.json")


if __name__ == "__main__":
    main()
