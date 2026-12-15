"""Verify paired Item 1A evidence in nine identified annual filings. Requires lxml."""
import argparse
import csv
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path
from lxml import html

ROOT = Path(__file__).resolve().parent


def normalize(value):
    return " ".join(value.split())


def item_1a(path, filing):
    raw = path.read_bytes()
    try:
        raw.decode("utf-8")
        encoding = "utf-8"
    except UnicodeDecodeError:
        encoding = "windows-1252"
    tree = html.fromstring(raw, parser=html.HTMLParser(encoding=encoding))
    def facts(name):
        return {normalize(el.text_content()) for el in tree.xpath(
            '//*[@name=$name]', name='dei:' + name)}
    date_forms = {filing["period_end"], date.fromisoformat(filing["period_end"]).strftime("%B %d, %Y")}
    # Day numbers can be unpadded in the published document.
    date_forms |= {re.sub(r" 0(\d),", r" \1,", value) for value in date_forms}
    if not (filing["ticker"] in facts("TradingSymbol")
            and any(v.isdigit() and int(v) == int(filing["cik"]) for v in facts("EntityCentralIndexKey"))
            and "10-K" in facts("DocumentType")
            and facts("DocumentPeriodEndDate") & date_forms):
        raise ValueError(f"Wrong issuer, period or form in {path.name}")
    for el in tree.xpath('//script|//style|//*[local-name()="ix:header"]'):
        el.drop_tree()
    for el in tree.xpath("//div|//p|//tr|//br"):
        el.tail = "\n" + (el.tail or "")
    lines = [normalize(line) for line in tree.text_content().splitlines() if line.strip()]
    starts = [i for i,line in enumerate(lines) if re.match(r"^item\s*1a\b", line, re.I)]
    ends = [i for i,line in enumerate(lines) if re.match(r"^item\s*1b\b", line, re.I)]
    # Match each heading to its next end heading. Discard short table-of-contents entries.
    sections = []
    for start in starts:
        end = next((i for i in ends if i > start), None)
        if end is not None and end - start > 20:
            sections.append(normalize(" ".join(lines[start:end])))
    if len(sections) != 1:
        raise ValueError(f"Ambiguous or missing Item 1A in {path.name}")
    return sections[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, default=ROOT / "local_filings")
    args = parser.parse_args()
    filings = json.loads((ROOT / "filings.json").read_text())
    sections = {f["id"]: item_1a(args.inputs / (f["id"] + ".htm"), f) for f in filings}
    with (ROOT / "evidence.csv").open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    pairs = set()
    for row in rows:
        year = int(row["period_end_year"])
        ticker = row["ticker"]
        for y, field in [(year - 1, "earlier_anchor"), (year, "later_anchor")]:
            key = f"{ticker}-{y}"
            if row[field] not in sections[key]:
                raise ValueError(f"Anchor not in Item 1A: {key} / {row['risk']} / {field}")
        pairs.add((ticker, year))
    print(f"Verified {len(sections)} filings, {len(pairs)} year pairs, {2*len(rows)} evidence anchors.")
    print("Recorded candidate decisions:", dict(Counter(r["decision"] for r in rows)))
    print("Text checks confirm provenance. Semantic decisions require independent review.")


if __name__ == "__main__":
    main()
