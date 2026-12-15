"""Queue and verify source-linked, Item 1A-only WorkSwarm reviews."""
import argparse
import csv
from pathlib import Path

from run import PAIRS, ROOT, source

BATCHES = {
    number: tuple(f"{ticker}-{year}-{year + 1}" for ticker in ("BA", "NVDA", "WMT"))
    for number, year in enumerate(range(2021, 2025), start=1)
}
BATCHES[5] = tuple(f"AAPL-{year}-{year + 1}" for year in range(2021, 2025))
SIGNAL_REQUIRED = {case for number, cases in BATCHES.items() if number >= 2 for case in cases}
FIELDS = "priority,risk,change,state,prior_anchor,current_anchor,financial_channel,next_question".split(",")
OUTPUT = ROOT / "workswarm/runs/item1a-triage"


def verify(case):
    folder = OUTPUT / case
    sections = [source(record).read_text() for record in PAIRS[case]]
    with (folder/"watchlist.csv").open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != FIELDS:
            raise ValueError("CSV header must be " + ",".join(FIELDS))
        rows = list(reader)
    if len(rows)>3:
        raise ValueError("At most three priorities per case")
    count = 0
    for i,row in enumerate(rows,1):
        if None in row or any(v is None for v in row.values()):
            raise ValueError(f"Wrong number of fields in row {i}")
        if row["priority"] != str(i) or not all(row[k].strip() for k in ("risk","financial_channel","next_question")):
            raise ValueError(f"Incomplete or unordered priority {i}")
        if row["change"] not in {"new","expanded","reduced","removed","repeated"} or row["state"] not in {"prospective","realized","unclear"}:
            raise ValueError(f"Invalid labels at priority {i}")
        for field,section,optional in zip(("prior_anchor","current_anchor"),sections,("new","removed")):
            anchor = row[field]
            if not anchor and row["change"] == optional:
                continue
            if not anchor.strip() or anchor not in section:
                raise ValueError(f"{field} does not match the filing at priority {i}")
            count += 1
    if not (folder/"review.md").read_text().strip():
        raise ValueError("Missing coverage note")
    result = f"{len(rows)} priorities, {count} exact anchors"
    if case in SIGNAL_REQUIRED or (folder/"signal.csv").exists():
        result += f"; filing signal {verify_signal(case)}, two exact signal anchors"
    return result


def verify_signal(case):
    folder = OUTPUT/case
    with (folder/"signal.csv").open(encoding="utf-8-sig",newline="") as f:
        fields = ["signal","prior_anchor","current_anchor","reason","prior_search"]
        reader = csv.DictReader(f)
        if reader.fieldnames != fields:
            raise ValueError("Expected signal.csv header " + ",".join(fields))
        rows = list(reader)
    if len(rows) != 1 or None in rows[0] or not all(rows[0].get(k,"") and rows[0][k].strip() for k in fields):
        raise ValueError("Expected one complete signal row with two source anchors")
    row = rows[0]
    if row["signal"] not in {"YES","NO CONFIRMED EVENT","UNCERTAIN"}:
        raise ValueError("Invalid filing signal")
    for k,rec in zip(("prior_anchor","current_anchor"),PAIRS[case]):
        if row[k] not in source(rec).read_text():
            raise ValueError("Unmatched filing-signal anchor: "+k)
    return row["signal"]


def status(case):
    if not (OUTPUT/case).exists():
        return "pending"
    try:
        return "checked: " + verify(case)
    except (ValueError,OSError,csv.Error) as err:
        return "incomplete: " + str(err)


def queue(batch):
    for case in BATCHES[batch]:
        print(case, status(case))
        for record in PAIRS[case]:
            print(f"  {record['text']} (filed {record['filed']})")
        print(f"  Output: {(OUTPUT/case).relative_to(ROOT)}")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    sub.add_parser("queue").add_argument("--batch",type=int,choices=tuple(BATCHES),default=1)
    sub.add_parser("status")
    sub.add_parser("verify").add_argument("case", choices=sorted(PAIRS))
    args=p.parse_args()
    if args.action=="queue":
        queue(args.batch)
    elif args.action=="verify":
        print(args.case,verify(args.case))
    else:
        for case in sorted(PAIRS):
            print(case,status(case))
