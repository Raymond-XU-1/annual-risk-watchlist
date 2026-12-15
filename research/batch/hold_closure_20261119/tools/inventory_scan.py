"""Compact inventory-wide raw document inspection (read-only)."""
import csv
import re
import sys
sys.path.insert(0, 'batch/hold_closure_20261119/tools')
from inspect_raw import load, facts, cover, item1a_lines, PERIOD_RE

IX = '//*[local-name()="ix:header"]'
inv = list(csv.DictReader(open('batch/hold_closure_20261119/source_inventory.csv')))
for r in inv:
    tree, raw, enc = load(r['raw_candidate'])
    f = facts(tree)
    m = PERIOD_RE.search(cover(tree))
    lines = item1a_lines(tree)
    starts = [i for i, l in enumerate(lines) if re.match(r"^item\s*1a\b", l, re.I)]
    ends = [i for i, l in enumerate(lines) if re.match(r"^item\s*1b\b", l, re.I)]
    spans = [(s, next((x for x in ends if x > s), None)) for s in starts]
    print(r['document'], '|form', f['DocumentType'], '|period', f['DocumentPeriodEndDate'],
          '|fyfocus', f['DocumentFiscalYearFocus'], '|ticker', f['TradingSymbol'],
          '|cik', f['EntityCentralIndexKey'], '|name', (f['EntityRegistrantName'] or [''])[0][:24],
          '|ix', bool(tree.xpath(IX)), '|cover', m.group(0) if m else None, '|starts', spans)