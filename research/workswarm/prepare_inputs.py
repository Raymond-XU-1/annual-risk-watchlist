"""Prepare numbered Microsoft Item 1A paragraphs from the public filings in sources.json."""
import argparse
import json
import re
from pathlib import Path
from lxml import html

ROOT = Path(__file__).resolve().parent


def extract(path, source):
    doc = html.parse(str(path), html.HTMLParser(encoding="utf-8"))
    def facts(key):
        return {" ".join(node.text_content().split()) for node in
                doc.xpath('//*[@name=$key]', key="dei:" + key)}
    if not all(value in facts(key) for key, value in
               [("TradingSymbol", "MSFT"), ("EntityCentralIndexKey", "0000789019"),
                ("DocumentType", "10-K"), ("DocumentPeriodEndDate", source["period_text"])]):
        raise ValueError(f"Unexpected issuer, form or period in {path.name}")
    for tag in doc.xpath("//style|//script|//*[local-name()='ix:header']"):
        tag.drop_tree()
    for tag in doc.xpath("//p|//div|//tr|//br"):
        tag.tail = "\n" + (tag.tail or "")
    lines = [" ".join(line.split()) for line in doc.getroot().text_content().splitlines() if line.strip()]
    starts = [i for i, text in enumerate(lines) if re.fullmatch(r"ITEM\s+1A\.?\s+RISK FACTORS\.?", text, re.I)]
    if len(starts) != 1:
        raise ValueError(f"Expected one body heading in {path.name}")
    start = starts[0] + 1
    end = next(i for i in range(start, len(lines)) if re.match(r"^item\s+1b\b", lines[i], re.I))
    paras = [s for s in lines[start:end] if not (s.isdigit() or re.fullmatch(r"Item 1A\.?",s,re.I))]
    if len(paras) < 40:
        raise ValueError(f"Unexpectedly short section in {path.name}")
    return "\n\n".join(f"[P{i:03}] {s}" for i,s in enumerate(paras,1)) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html_folder", type=Path, help="Folder with the original SEC primary document filenames")
    args = parser.parse_args()
    for source in json.loads((ROOT / "inputs/sources.json").read_text()):
        contents = extract(args.html_folder / source["url"].rsplit("/",1)[1], source)
        (ROOT / "inputs" / source["text_file"]).write_text(contents)
        print(source["text_file"], len(contents.splitlines()[::2]), "paragraphs")
