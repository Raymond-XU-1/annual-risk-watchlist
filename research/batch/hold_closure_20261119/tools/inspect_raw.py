"""Read-only inspection of candidate 10-K primary documents.

Prints, for each raw candidate: inline-XBRL presence, dei facts, cover-page
company / form / period-end evidence, and Item 1A boundary candidates.

Usage: python3 -B batch/hold_closure_20261119/tools/inspect_raw.py PATH [PATH...]
"""
import re
import sys
from lxml import html

MONTHS = ("January|February|March|April|May|June|July|August|September|October|November|December")
PERIOD_RE = re.compile(r"fiscal year ended\s+(" + MONTHS + r")\s+(\d{1,2}),\s*(\d{4})", re.I)


def normalize(value):
    return " ".join(value.split())


def load(path):
    raw = open(path, "rb").read()
    encoding = "utf-8"
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError:
        encoding = "windows-1252"
    tree = html.fromstring(raw, parser=html.HTMLParser(encoding=encoding))
    return tree, raw, encoding


def facts(tree):
    out = {}
    for name in ("DocumentType", "DocumentPeriodEndDate", "DocumentFiscalYearFocus",
                 "TradingSymbol", "EntityCentralIndexKey", "EntityRegistrantName",
                 "EntityCurrentLegalOrRegisteredName", "AmendmentFlag"):
        vals = {normalize(el.text_content()) for el in tree.xpath('//*[@name=$n]', n='dei:' + name)}
        vals.discard("")
        out[name] = sorted(vals)
    return out


def cover(tree):
    text = normalize(tree.text_content()[:40000])
    return text


def item1a_lines(tree):
    for el in tree.xpath('//script|//style|//*[local-name()="ix:header"]'):
        el.drop_tree()
    for el in tree.xpath("//div|//p|//tr|//br"):
        el.tail = "\n" + (el.tail or "")
    return [normalize(l) for l in tree.text_content().splitlines() if l.strip()]


def main(paths):
    for path in paths:
        tree, raw, encoding = load(path)
        print("=" * 100)
        print("FILE", path, "bytes", len(raw), "encoding", encoding)
        print("inline_xbrl_header", bool(tree.xpath('//*[local-name()="ix:header"]')))
        f = facts(tree)
        for k, v in f.items():
            print("  fact", k, v[:4])
        covertext = cover(tree)
        m = PERIOD_RE.search(covertext)
        print("  cover_period_sentence", m.group(0) if m else None)
        for kw in ("Annual Report Pursuant to Section 13", "For the fiscal year ended",
                   "Commission File Number", "ANNUAL REPORT PURSUANT"):
            idx = covertext.lower().find(kw.lower())
            if idx >= 0:
                print("  kw", repr(kw), "->", covertext[idx:idx + 120])
        print("  cover_head", covertext[:600])
        lines = item1a_lines(tree)
        starts = [i for i, l in enumerate(lines) if re.match(r"^item\s*1a\b", l, re.I)]
        ends = [i for i, l in enumerate(lines) if re.match(r"^item\s*1b\b", l, re.I)]
        print("  lines", len(lines), "starts", starts[:8], "ends", ends[:8])
        for s in starts[:6]:
            e = next((x for x in ends if x > s), None)
            print("   start", s, repr(lines[s][:90]), "-> next1B", e,
                  "span", (e - s) if e else None)


if __name__ == "__main__":
    main(sys.argv[1:])