"""Check retained anchors against any two local source extracts."""
import argparse
import csv
from collections import Counter
from pathlib import Path


def check(earlier, later, folder):
    sections = [p.read_text(encoding="utf-8-sig") for p in (earlier,later)]
    fields = ["risk","decision","earlier_anchor","later_anchor","reason_en"]
    with (folder/"candidates.csv").open(encoding="utf-8-sig",newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != fields:
            raise ValueError("Candidate headers differ from the skill schema")
        counts = Counter()
        for i,row in enumerate(reader,2):
            if None in row or not all(row[k] and row[k].strip() for k in fields):
                raise ValueError(f"Invalid column or blank field at row {i}")
            if row["decision"] not in ("yes","no","review"):
                raise ValueError(f"Invalid decision at row {i}")
            for field,section in zip(fields[2:4],sections):
                if row[field] not in section:
                    raise ValueError(f"Row {i} anchor missing from {field} source")
            counts[row["decision"]] += 1
    if not (folder/"review.md").read_text().strip():
        raise ValueError("Empty review")
    print(f"{sum(counts.values())} candidates, {2*sum(counts.values())} exact source matches.")
    print({k:counts[k] for k in ("yes","no","review")})


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for arg in ("earlier","later","output"):
        parser.add_argument(arg,type=Path)
    args=parser.parse_args()
    check(args.earlier,args.later,args.output)
