"""Offline, synthetic financial example with a hand-checkable reference value."""
import csv
import math
import tempfile
from datetime import date, timedelta
from pathlib import Path
from volatility import calculate


def main():
    days = []
    day = date(2024,1,1)
    while len(days) < 130:
        if day.weekday() < 5:
            days.append(day)
        day += timedelta(days=1)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "prices.csv"
        with path.open("w",newline="") as f:
            w = csv.writer(f)
            w.writerow(["date","adjusted_close"])
            for i,day in enumerate(days):
                w.writerow([day, 100 * math.exp(0.01 * (i % 2))])
        out = calculate(path,days[65])["post_days_22_63"]
        expected = .01 * math.sqrt(252 * 42 / 41)
        if out["return_count"] != 42 or abs(out["annualized_volatility"] - expected) > 1e-12:
            raise ValueError("Synthetic reference mismatch")
        print(f"Synthetic 42-return window: {out['annualized_volatility']:.8f}; reference {expected:.8f}.")


if __name__ == "__main__":
    main()
