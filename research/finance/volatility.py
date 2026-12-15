"""Compute filing-window annualized volatility from one ticker's complete adjusted-price series."""
import argparse
import csv
import json
import math
from bisect import bisect_left, bisect_right
from datetime import date
from pathlib import Path
from statistics import stdev


def calculate(prices, filing_date):
    dates = []
    closes = []
    with prices.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            day = date.fromisoformat(row["date"])
            value = float(row["adjusted_close"])
            if dates and day <= dates[-1]:
                raise ValueError("Dates must be unique and strictly increasing")
            if not math.isfinite(value) or value <= 0:
                raise ValueError("Adjusted prices must be finite and positive")
            dates.append(day)
            closes.append(value)
    prior_end = bisect_left(dates, filing_date)
    first_after = bisect_right(dates, filing_date)
    if prior_end < 64 or len(dates) - first_after < 63:
        raise ValueError("Need 64 prices strictly before filing and 63 prices strictly after it")
    def window(start, stop):
        returns = [math.log(closes[i] / closes[i-1]) for i in range(start, stop)]
        return dict(first_return_date=dates[start].isoformat(), last_return_date=dates[stop-1].isoformat(),
                    return_count=len(returns), annualized_volatility=stdev(returns)*math.sqrt(252))
    return {"pre_filing_63": window(prior_end-63, prior_end),
            "post_days_1_21": window(first_after, first_after+21),
            "post_days_22_63": window(first_after+21, first_after+63)}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("prices", type=Path)
    p.add_argument("filing_date", type=date.fromisoformat)
    args = p.parse_args()
    print(json.dumps(calculate(args.prices, args.filing_date), indent=2))
