"""Independent numerical checks for the presentation and the December follow-up.

Uses only the Python standard library. Takes the frozen text features as inputs.
Run from the project root with python3 -B post_presentation/verify_metrics.py.
"""
import argparse
import csv
import json
import math
import re
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
from pathlib import Path
from statistics import mean, median, stdev

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FROZEN = ROOT / "batch/results/agent_evidence_20261123"
PRICES = ROOT / "research/local_inputs"


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def check_apple():
    saved = read(ROOT / "workswarm/runs/AAPL-2024-2025-watchlist/metrics.csv")
    margins = {}
    for row in saved:
        year = row["fy"]
        lines = (ROOT / f"analyst/local_inputs/AAPL-{year}-item8.txt").read_text().splitlines()
        def first_amount(title):
            line = next(s for s in lines if s.startswith(title + " |"))
            return Decimal(re.search(r"[0-9][0-9,]*", line).group().replace(",", ""))
        sales = first_amount("Total net sales")
        for title, name in [("Gross margin", "gross_margin_pct"), ("Operating income", "operating_margin_pct")]:
            value = first_amount(title) * 100 / sales
            assert value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) == Decimal(row[name])
            margins[f"{year}_{name}"] = float(value)
    assert len(margins) == 4
    return margins


@lru_cache(None)
def daily(path):
    return {r["date"]: float(r["adjusted_close"]) for r in read(path)}


def windows(ticker, filed, calendar):
    before = [day for day in calendar if day < filed][-253:]
    after = [day for day in calendar if day > filed][:63]
    assert len(before) == 253 and len(after) == 63
    window = [d for d in calendar if before[-64] <= d <= after[-1]]
    for suffix in (".csv", "_yahoo_2026_06.csv"):
        path = PRICES / (ticker + suffix)
        if not path.is_file():
            continue
        prices = daily(path)
        if not all(d in prices for d in window):
            continue
        def returns(days):
            return [math.log(prices[b] / prices[a]) for a, b in zip(days, days[1:])]
        def vol(values):
            return stdev(values) * math.sqrt(252)
        pre = vol(returns(before[-64:]))
        post = returns(window[-64:])
        shift = None
        if all(d in prices for d in before):
            series = returns(before)
            typical = median(vol(series[j:j+21]) for j in range(0, 252, 21))
            shift = math.sqrt(typical * pre) - pre
        return pre, vol(post[:21]), vol(post[21:]), shift
    raise ValueError(f"No matching price history for {ticker}, {filed}")


def predict(current, past):
    # Re-derive the D correction from two scalar normal equations, without
    # importing the production forecaster, its rank function or NumPy.
    def centered_rank(row):
        values = [r["novelty"] for r in past]
        return mean((x < row["novelty"]) + 0.5 * (x == row["novelty"]) for x in values) - 0.5
    target = [r["target"] - r["shift"] for r in past]
    ranks = [centered_rank(r) for r in past]
    slope = sum(y*x for y,x in zip(target, ranks)) / sum(x*x for x in ranks)
    residuals = [y - slope*x for y,x in zip(target, ranks)]
    def center(key):
        average = mean(r[key] for r in past)
        return [r[key]-average for r in past], current[key]-average
    def dot(x, y):
        return sum(a*b for a,b in zip(x,y))
    def diagonal(x):
        return dot(x,x) + 20 * max(0.02, dot(x,x)/len(x))
    x, x_now = center("event")
    z, z_now = center("financial_anchor")
    a, b, c = diagonal(x), dot(x,z), diagonal(z)
    u, v = dot(x,residuals), dot(z,residuals)
    correction = (x_now*(c*u-b*v) + z_now*(a*v-b*u)) / (a*c - b*b)
    price = current["shift"] + mean(target)
    text = price + slope*centered_rank(current)
    return {"A": price, "B": text, "D": text + correction}


def verify(folder):
    forecasts = read(folder / "forecasts.csv")
    scores = read(folder / "scores.csv")
    assert len(scores) == 40 and len(forecasts) == 2860
    for s in scores:
        group = [r for r in forecasts if all(r[k] == s[k] for k in ("window", "rule", "model"))]
        errors = [float(r["prediction"]) - float(r["actual"]) for r in group]
        baseline = [float(r["reference"]) - float(r["actual"]) for r in group]
        assert len(group) == len({r["case"] for r in group}) == int(s["n"])
        assert all(r["latest_outcome"] < r["filed"] for r in group)
        assert abs(100 * mean(map(abs, errors)) - float(s["mae_pp"])) < 1e-10
        assert abs(100 * math.sqrt(mean(v*v for v in errors)) - float(s["rmse_pp"])) < 1e-10
        assert abs(1 - sum(v*v for v in errors)/sum(v*v for v in baseline) - float(s["r2"])) < 1e-10
    calendar = [r["date"] for r in read(PRICES / "sessions.csv")]
    records = []
    for row in read(FROZEN / "features.csv"):
        pre, short, main, shift = windows(row["ticker"], row["filed"], calendar)
        index, first, _, market_shift = windows("SPY", row["filed"], calendar)
        gap = 0. if shift is None or market_shift is None else shift - market_shift
        records.append(dict(case=row["case"], filed=row["filed"], main=main, target=short-pre-first+index,
                            event=int(row["event"]), financial_anchor=int(row["financial_anchor"]),
                            novelty=float(row["novelty"]), shift=gap,
                            end=[d for d in calendar if d > row["filed"]][20]))
    lookup = {r["case"]: r for r in records}
    reference = {}
    for observation in records:
        past = [r for r in records if r["end"] < observation["filed"]]
        if len(past) >= 8 and len({r["event"] for r in past}) == 2:
            reference[observation["case"]] = predict(observation, past)
    forecasts_checked = 0
    max_diff = 0.
    for r in forecasts:
        row = lookup[r["case"]]
        actual = row["main"] if r["window"] == "22_63" else row["target"]
        assert abs(actual - float(r["actual"])) < 1e-10
        if r["rule"] == "Robust" and r["window"] == "1_21" and r["model"] in ("A", "B", "D"):
            max_diff = max(max_diff, abs(reference[r["case"]][r["model"]] - float(r["prediction"])))
            forecasts_checked += 1
    assert forecasts_checked == 225 and max_diff < 1e-10, (forecasts_checked, max_diff)
    return dict(apple_item8_pct=check_apple(), score_rows_recomputed=len(scores), forecast_rows=len(forecasts),
                source_pairs=len(records), independent_short_predictions=forecasts_checked,
                max_prediction_delta=max_diff, status="PASS")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=HERE / "results")
    print(json.dumps(verify(parser.parse_args().results), indent=2))
