"""Prepare filing-date JPMorgan credit review extracts from the two original SEC HTMLs."""
import argparse
import csv
from pathlib import Path
import re
from lxml import html

HERE = Path(__file__).resolve().parent
RANGES = {
    "7": [
        ("CONSOLIDATED RESULTS OF OPERATIONS |", "CONSOLIDATED BALANCE SHEETS AND CASH FLOWS ANALYSIS |"),
        ("ALLOWANCE FOR CREDIT LOSSES |", "MARKET RISK MANAGEMENT |"),
    ],
    "8": [
        ("Consolidated statements of income", "Consolidated statements of comprehensive income"),
        ("Note 13 — Allowance for credit losses", "Note 14 — Variable interest entities"),
    ],
}


def row_numbers(section, label):
    rows = [line for line in section.splitlines() if line.startswith(label+" |")]
    if len(rows) != 1:
        raise ValueError(f"Ambiguous reference row: {label}")
    cells = [x.strip().replace(",","") for x in rows[0].split("|")[1:]]
    return [int(x.replace("(","-").replace(")","")) for x in cells if re.fullmatch(r"\(?\d+\)?",x)]


def prepare(path, year):
    raw = path.read_bytes()
    try:
        raw.decode("utf-8")
        encoding = "utf-8"
    except UnicodeDecodeError:
        encoding = "windows-1252"
    doc = html.fromstring(raw,parser=html.HTMLParser(encoding=encoding))
    for name, value in [("EntityCentralIndexKey","0000019617"),("DocumentFiscalYearFocus",str(year)),
                        ("TradingSymbol","JPM"),("DocumentType","10-K")]:
        if value not in {e.text_content().strip() for e in doc.xpath('//*[@name=$name]',name="dei:"+name)}:
            raise ValueError(f"Wrong {name} in {path.name}")
    for el in doc.xpath("//style|//script|//*[local-name()='ix:header']"):
        el.drop_tree()
    for el in doc.xpath("//td|//th"):
        el.tail=" | "+(el.tail or "")
    for el in doc.xpath("//div|//p|//tr|//br"):
        el.tail="\n"+(el.tail or "")
    lines=[" ".join(line.split()) for line in doc.text_content().splitlines() if line.strip()]
    def locate(key):
        norm=lambda x: re.sub(r"[—–−-]","-",x)
        hits=[i for i,line in enumerate(lines) if norm(line)==norm(key)]
        if len(hits)!=1:
            raise ValueError(f"Expected unique section heading {key!r}, found {len(hits)}")
        return hits[0]
    sections={}
    for item,ranges in RANGES.items():
        blocks=[]
        for first,last in ranges:
            start,stop=locate(first),locate(last)
            if stop-start<20:
                raise ValueError(f"Incomplete heading range {first}")
            blocks.append("\n".join(lines[start:stop]))
        sections[item]=blocks
    statement,footnote=sections["8"]
    provision=row_numbers(statement,"Provision for credit losses")[0]
    credit=sections["7"][1]
    gross,negative_recoveries,net=(row_numbers(credit,label)[3] for label in
                                   ["Gross charge-offs","Gross recoveries collected","Net charge-offs"])
    if gross+negative_recoveries!=net or not (gross>=net>=0 and negative_recoveries<=0):
        raise ValueError("Charge-offs and recoveries fail reconciliation")
    return sections,dict(fy=year,provision_usd_m=provision,gross_chargeoffs_usd_m=gross,
                         recoveries_usd_m=-negative_recoveries)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("fy2020",type=Path)
    cli.add_argument("fy2021",type=Path)
    cli.add_argument("--out",type=Path,default=HERE/"local_inputs")
    args=cli.parse_args()
    prepared=[prepare(path,year) for path,year in [(args.fy2020,2020),(args.fy2021,2021)]]
    args.out.mkdir(parents=True,exist_ok=True)
    rows=[]
    for sections,row in prepared:
        rows.append(row)
        for item,blocks in sections.items():
            (args.out/f"JPM-{row['fy']}-item{item}.txt").write_text("\n\n".join(blocks)+"\n")
    with (args.out/"JPM-kpis.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
