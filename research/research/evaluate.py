"""Reproduce filing windows and the secondary single-exposure experiment."""
import argparse
import csv
import json
import statistics
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "finance"))
from volatility import calculate


def write_rows(path, rows):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)


def run(inputs, output):
    cases = list(csv.DictReader((ROOT / "research/cases.csv").open()))
    sessions = [r["date"] for r in csv.DictReader((inputs / "sessions.csv").open())]
    if sessions != sorted(set(sessions)):
        raise ValueError("Session dates must be unique and ordered")
    rows = []
    for case in cases:
        path = inputs / (case["ticker"] + ".csv")
        filing = case["filed"]
        before = [d for d in sessions if d < filing][-64:]
        after = [d for d in sessions if d > filing][:63]
        if len(before) != 64 or len(after) != 63 or after[-1] > "2026-06-30":
            raise ValueError(f"Missing or censored calendar window for {case}")
        expected = [d for d in sessions if before[0] <= d <= after[-1]]
        actual = [r["date"] for r in csv.DictReader(path.open()) if before[0] <= r["date"] <= after[-1]]
        if actual != expected:
            raise ValueError(f"Price coverage disagrees with session calendar for {case}")
        windows = calculate(path, date.fromisoformat(filing))
        rows.append(dict(case, **{k:w["annualized_volatility"] for k,w in windows.items()},
                         first_return=after[21], last_return=after[62]))
    train = [r for r in rows if r["split"] == "development"]
    test = [r for r in rows if r["split"] == "later"]
    if max(r["last_return"] for r in train) >= min(r["filed"] for r in test):
        raise ValueError("Training outcomes overlap test forecast origins")
    def correction(group):
        return statistics.mean(r["post_days_22_63"] - r["pre_filing_63"] for r in group)
    predictions = []
    for r in test:
        same = [s for s in train if s["signal"] == r["signal"]]
        if not same:
            raise ValueError("Training set has no observations for this signal")
        base = r["pre_filing_63"]
        predictions.append(dict(filed=r["filed"], signal=r["signal"], actual=r["post_days_22_63"],
                                persistence=base, price_only=max(0, base+correction(train)),
                                price_and_text=max(0, base+correction(same))))
    output.mkdir(exist_ok=True, parents=True)
    write_rows(output/"windows.csv", rows)
    write_rows(output/"forecasts.csv", predictions)
    scores = {k:statistics.mean(abs(r[k]-r["actual"]) for r in predictions)
              for k in ["persistence","price_only","price_and_text"]}
    summary = dict(development=len(train), later=len(test),
                   development_positives=sum(int(r["signal"]) for r in train),
                   later_positives=sum(int(r["signal"]) for r in test), mae=scores)
    (output/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(json.dumps(summary,indent=2))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--inputs", type=Path, default=ROOT / "research/local_inputs")
    cli.add_argument("--out", type=Path, default=ROOT / "research/results")
    args = cli.parse_args()
    run(args.inputs, args.out)
