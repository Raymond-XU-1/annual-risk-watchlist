"""Validate an actual WorkSwarm candidates.csv against the two local source extracts."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FIELDS = ["risk", "decision", "earlier_anchor", "later_anchor", "reason_en"]


def verify(folder):
    docs = json.loads((ROOT / "inputs/sources.json").read_text())
    texts = [(ROOT / "inputs" / doc["text_file"]).read_text() for doc in docs]
    with (folder / "candidates.csv").open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != FIELDS:
            raise ValueError(f"Expected headers {FIELDS}")
        counts = Counter()
        for line,row in enumerate(reader,2):
            if None in row or not all(row.get(k) and row[k].strip() for k in FIELDS):
                raise ValueError(f"Empty or extra field in row {line}")
            if row["decision"] not in {"yes","no","review"}:
                raise ValueError(f"Invalid decision in row {line}")
            for key,text in zip(FIELDS[2:4],texts):
                if row[key] not in text:
                    raise ValueError(f"Unmatched {key} in row {line}")
            counts[row["decision"]] += 1
    if not (folder / "review.md").read_text().strip():
        raise ValueError("Missing review text")
    print(f"Verified {sum(counts.values())} candidates and {2*sum(counts.values())} source anchors.")
    print(", ".join(f"{k}={counts[k]}" for k in ("yes","no","review")))
    print("Semantic accuracy and omissions require independent review.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_folder", type=Path)
    verify(parser.parse_args().output_folder)
