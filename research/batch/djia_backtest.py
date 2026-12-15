"""Out-of-time evaluation of the DJIA-30 disclosure-change signals (T and upward).

Design v2 (after debugging 2026-11-16):
  * Outcome: market-adjusted realized volatility change over post-filing days 22-63:
        excess63 = (firm_22_63 - firm_trailing) - (SPY_22_63 - SPY_trailing)
    The SPY adjustment removes common market shocks (e.g. the 2025 tariff selloff)
    that previously swamped firm-level text signals in the raw residual.
  * Signals:
      - t  = 0.7*position-weighted novelty + 0.3*top-10 intensity (validated against
             agent labels; Pearson r ~ 0.33 on the 14 development pairs)
      - up = position-weighted share of matched risk blocks that moved UP at least
             2 positions (the Item 1A ordering insight: management's revealed
             materiality shift)
  * Forecasting: persistence forecasts zero excess change. The text forecast adds
    b1*centered-rank(t) + b2*centered-rank(up) with the intercept forced to zero
    (mean adjustment zero), slopes fit strictly on prior-matured cases.
    The intercept-free tilt avoids the earlier failure mode of group-mean calibration.
  * The level forecast fits its own slopes to the firm-level change.
  * Days 1-21 remain exploratory only; Spearman correlations are descriptive.

Outputs: batch/results/djia_eval.json, batch/results/djia_forecasts.csv,
         batch/results/djia_audit_manifest.csv, batch/results/djia_audit_prompt.md
"""
import csv
import datetime as _dt
import json
import math
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "finance"))
from volatility import calculate  # noqa: E402

OUT = HERE / "results"
OUT.mkdir(exist_ok=True)
SPY = ROOT / "research/local_inputs/SPY.csv"


# All fiscal-year and source discrepancies resolved in hold-closure step (2026-11-22).
# AXP-2025, UNH-2025: corrected EDGAR primaries downloaded and verified.
# HON-2021: dei mis-tag resolved from cover, period-end fact and context.
# JNJ-2021, JNJ-2022: early-year identity documented.
# HD-2021 through HD-2025: fiscal label offset documented.
FLAGGED = set()

def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def sessions_list():
    return [r["date"] for r in read_csv(ROOT / "research/local_inputs/sessions.csv")]


def load_panel():
    return read_csv(HERE / "results/djia_panel.csv")


def price_path(ticker):
    p = ROOT / "research/local_inputs" / f"{ticker}.csv"
    return p if p.exists() else None


def datetime_date(iso):
    return _dt.date.fromisoformat(iso)


def window_status(row, sessions):
    ticker = row["ticker"]
    filed = row["filed"]
    if not filed:
        return None
    prices = price_path(ticker)
    if prices is None:
        return None
    before = [d for d in sessions if d < filed][-64:]
    after = [d for d in sessions if d > filed][:63]
    if len(before) != 64 or len(after) != 63:
        return None
    expected = [day for day in sessions if before[0] <= day <= after[-1]]
    # Use one complete series per window; adjusted-close vintages can differ.
    paths = [prices, prices.with_name(f"{ticker}_yahoo_2026_06.csv")]
    for source in paths:
        if not source.is_file():
            continue
        span = [r["date"] for r in read_csv(source) if before[0] <= r["date"] <= after[-1]]
        if span == expected:
            win = calculate(source, datetime_date(filed))
            break
    else:
        return None
    return dict(trailing=float(win["pre_filing_63"]["annualized_volatility"]),
                future_1_21=float(win["post_days_1_21"]["annualized_volatility"]),
                future_22_63=float(win["post_days_22_63"]["annualized_volatility"]),
                outcome_end=after[-1])


def window_status_market(row, sessions):
    """Firm + SPY volatility windows for a case; SPY.csv must cover the same windows."""
    st = window_status(row, sessions)
    if st is None or not SPY.exists():
        return None
    filed = datetime_date(row["filed"])
    first = [day for day in sessions if day < row["filed"]][-64]
    last = st["outcome_end"]
    expected = [day for day in sessions if first <= day <= last]
    if [r["date"] for r in read_csv(SPY) if first <= r["date"] <= last] != expected:
        return None
    try:
        s = calculate(SPY, filed)
    except Exception:  # noqa: BLE001
        return None
    st["spy_trailing"] = float(s["pre_filing_63"]["annualized_volatility"])
    st["spy_1_21"] = float(s["post_days_1_21"]["annualized_volatility"])
    st["spy_22_63"] = float(s["post_days_22_63"]["annualized_volatility"])
    return st


def percentile(value, ordered):
    """Mid-distribution rank relative to a sorted reference, including ties."""
    from bisect import bisect_left, bisect_right
    return (bisect_left(ordered, value) + bisect_right(ordered, value)) / (2 * len(ordered))


def rank_transform(values):
    ordered = sorted(values)
    return [percentile(value, ordered) for value in values]


def ols_tilt(xs_matrix, ys):
    """Intercept-free slopes b: y ~ sum b_j*(x_j - xbar_j)."""
    k = len(xs_matrix[0])
    means = [statistics.mean([x[j] for x in xs_matrix]) for j in range(k)]
    xx = [[sum((x[i] - means[i]) * (x[j] - means[j]) for x in xs_matrix) for j in range(k)]
          for i in range(k)]
    xy = [sum((x[j] - means[j]) * y for x, y in zip(xs_matrix, ys)) for j in range(k)]
    if k == 1:
        return [xy[0] / xx[0][0] if xx[0][0] > 1e-12 else 0.0]
    try:
        def det(m):
            if len(m) == 1:
                return m[0][0]
            return sum(((-1) ** j) * m[0][j] * det([r[:j] + r[j + 1:] for r in m[1:]])
                       for j in range(len(m)))
        d = det(xx)
        if abs(d) < 1e-12:
            return [0.0] * k
        inv = [[((-1) ** (i + j)) * det([r[:j] + r[j + 1:] for r in (xx[:i] + xx[i + 1:])]) / d
                for j in range(k)] for i in range(k)]
        bs = [sum(inv[i][j] * xy[j] for j in range(k)) for i in range(k)]
        return [0.0 if (b != b or abs(b) > 10) else b for b in bs]
    except Exception:  # noqa: BLE001
        return [0.0] * k


def mae(actuals, preds):
    return statistics.mean(abs(a - p) for a, p in zip(actuals, preds)) if actuals else None


def rmse(actuals, preds):
    return math.sqrt(statistics.mean((a - p) ** 2 for a, p in zip(actuals, preds))) if actuals else None


def spearman(xs, ys):
    xr, yr = rank_transform(xs), rank_transform(ys)
    n = len(xs)
    if n < 3:
        return None
    xb, yb = statistics.mean(xr), statistics.mean(yr)
    sxx = sum((x - xb) ** 2 for x in xr) ** 0.5
    syy = sum((y - yb) ** 2 for y in yr) ** 0.5
    return sum((x - xb) * (y - yb) for x, y in zip(xr, yr)) / (sxx * syy) if sxx * syy else None


def main(*, forecasts_only=False, output=OUT, panel=None):
    sessions = sessions_list()
    panel = load_panel() if panel is None else panel
    rows = []
    excluded_year = []
    price_complete = 0
    for row in panel:
        if row.get("error"):
            continue
        st = window_status_market(row, sessions)
        if st is None:
            continue
        price_complete += 1
        ticker, earlier, later = row["case"].split("-")
        if {f"{ticker}-{earlier}", f"{ticker}-{later}"} & FLAGGED:
            excluded_year.append(row["case"])
            continue
        row["_trailing"] = st["trailing"]
        row["_future_1_21"] = st["future_1_21"]
        row["_future_22_63"] = st["future_22_63"]
        row["_spy_trailing"] = st["spy_trailing"]
        row["_spy_1_21"] = st["spy_1_21"]
        row["_spy_22_63"] = st["spy_22_63"]
        row["_outcome_end"] = st["outcome_end"]
        rows.append(row)
    rows.sort(key=lambda r: (r["filed"], r["case"]))
    for r in rows:
        r["_excess63"] = (float(r["_future_22_63"]) - float(r["_trailing"])) - \
                         (float(r["_spy_22_63"]) - float(r["_spy_trailing"]))
        r["_excess21"] = (float(r["_future_1_21"]) - float(r["_trailing"])) - \
                         (float(r["_spy_1_21"]) - float(r["_spy_trailing"]))
    print(f"panel: {len(panel)} pairs; price+SPY complete: {price_complete}; source-year eligible: {len(rows)}")

    forecasts = []
    eligible = []
    for r in rows:
        filed = r["filed"]
        train = [s for s in eligible if s["_outcome_end"] < filed]
        current = dict(case=r["case"], filed=filed, ticker=r["ticker"],
                       actual=float(r["_future_22_63"]), base=float(r["_trailing"]),
                       excess=float(r["_excess63"]), t=float(r["t"]),
                       up=float(r["upward_w"]), n_train=len(train))
        if len(train) >= 8 and len({round(float(s["t"]), 4) for s in train}) > 3 and \
                len({round(float(s["upward_w"]), 4) for s in train}) > 3:
            tm = rank_transform([float(s["t"]) for s in train])
            um = rank_transform([float(s["upward_w"]) for s in train])
            xm = [[tm[i], um[i]] for i in range(len(train))]
            yt = [float(s["_excess63"]) for s in train]
            b = ols_tilt(xm, yt)
            x1bar = statistics.mean([v[0] for v in xm])
            x2bar = statistics.mean([v[1] for v in xm])
            z1 = percentile(current["t"], sorted(float(s["t"]) for s in train))
            z2 = percentile(current["up"], sorted(float(s["upward_w"]) for s in train))
            current["slope_t"] = b[0]
            current["slope_up"] = b[1]
            current["excess_forecast"] = b[0] * (z1 - x1bar) + b[1] * (z2 - x2bar)
            level_slopes = ols_tilt(xm, [s["_future_22_63"] - s["_trailing"] for s in train])
            current["level_slope_t"], current["level_slope_up"] = level_slopes
            current["text_forecast"] = (current["base"] + level_slopes[0] * (z1 - x1bar)
                                        + level_slopes[1] * (z2 - x2bar))
        else:
            current["slope_t"] = ""
            current["slope_up"] = ""
            current["level_slope_t"], current["level_slope_up"] = "", ""
            current["excess_forecast"] = 0.0
            current["text_forecast"] = current["base"]
        forecasts.append(current)
        eligible.append(r)
    scored = [f for f in forecasts if f.get("slope_t") != ""]
    fields = ["case", "filed", "ticker", "actual", "base", "excess", "t", "up",
              "excess_forecast", "text_forecast", "slope_t", "slope_up", "level_slope_t", "level_slope_up", "n_train"]
    with (output / "djia_forecasts.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for row in forecasts:
            w.writerow({k: row[k] for k in fields})

    evalj = dict(
        design="v2 market-adjusted (SPY excess); primary window days 22-63",
        pairs_total=len(panel), pairs_price_spy_complete=price_complete, pairs_source_year_eligible=len(rows),
        excluded_source_year=sorted(excluded_year),
        scored_out_of_time=len(scored),
        mae_level_persistence_pp=(mae([f["actual"] for f in scored],
                                      [f["base"] for f in scored]) * 100 if scored else None),
        mae_level_text_pp=(mae([f["actual"] for f in scored],
                               [f["text_forecast"] for f in scored]) * 100 if scored else None),
        rmse_level_persistence_pp=(rmse([f["actual"] for f in scored],
                                        [f["base"] for f in scored]) * 100 if scored else None),
        rmse_level_text_pp=(rmse([f["actual"] for f in scored],
                                 [f["text_forecast"] for f in scored]) * 100 if scored else None),
        mae_excess_persistence_pp=(mae([f["excess"] for f in scored],
                                       [0.0] * len(scored)) * 100 if scored else None),
        mae_excess_text_pp=(mae([f["excess"] for f in scored],
                                [f["excess_forecast"] for f in scored]) * 100 if scored else None),
        spearman_up_vs_excess63=spearman([f["up"] for f in scored],
                                         [f["excess"] for f in scored]),
        spearman_t_vs_excess63=spearman([f["t"] for f in scored],
                                        [f["excess"] for f in scored]),
        spearman_t_vs_firm_level=spearman([f["t"] for f in scored], [f["actual"] for f in scored]),
        n_by_filing_year=sorted({f["filed"][:4]: sum(1 for x in scored if x["filed"][:4] == f["filed"][:4])
                                 for f in scored}.items()),
        note="Separate centered slopes fit level change and SPY-adjusted change; "
             "intercept forced to zero (mean adjustment zero). excess63 is market-adjusted. "
             "Spearman values are descriptive.",
    )
    (output / "djia_eval.json").write_text(json.dumps(evalj, indent=2) + "\n")
    print(json.dumps(evalj, indent=2))

    ex21 = [r["_excess21"] for r in rows]
    print(f"\nExploratory days 1-21: n={len(ex21)} mean={statistics.mean(ex21)*100:+.2f}pp "
          f"declines={sum(1 for v in ex21 if v < 0)}/{len(ex21)}; "
          f"Spearman(t, ex21)={spearman([r['t'] for r in rows], ex21):.3f}")

    if forecasts_only:
        return
    audit = make_audit_sample(rows)
    (OUT / "djia_audit_manifest.csv").write_text(_to_csv(audit))
    (OUT / "djia_audit_prompt.md").write_text(_prompt(audit))
    print(f"\naudit sample: {len(audit)} pairs -> results/djia_audit_manifest.csv")


def make_audit_sample(rows):
    by_t = sorted(rows, key=lambda r: float(r["t"]))
    chosen = []
    seen = set()
    for r in by_t[:4] + by_t[-4:]:
        if r["case"] not in seen:
            chosen.append(r)
            seen.add(r["case"])
    dev_cases = {"MSFT-2022-2023", "AAPL-2021-2022", "AAPL-2022-2023", "AAPL-2023-2024",
                 "AAPL-2024-2025", "NVDA-2021-2022", "NVDA-2022-2023", "NVDA-2023-2024",
                 "NVDA-2024-2025", "BA-2021-2022", "BA-2022-2023", "BA-2023-2024",
                 "BA-2024-2025", "WMT-2021-2022", "WMT-2022-2023", "WMT-2023-2024", "WMT-2024-2025"}
    for r in rows:
        if r["case"] in dev_cases and r["case"] not in seen:
            chosen.append(r)
            seen.add(r["case"])
    for r in sorted(rows, key=lambda r: (float(r["t"]) - 0.25) ** 2):
        if len(chosen) >= 28:
            break
        if r["case"] not in seen:
            chosen.append(r)
            seen.add(r["case"])
    out = []
    for r in chosen:
        out.append(dict(case=r["case"], ticker=r["ticker"], fy=r["fy"], filed=r["filed"],
                        t=float(r["t"]), upward_w=float(r["upward_w"]),
                        excess63=round(float(r["_excess63"]), 4),
                        prior_text=r["text_prior"], later_text=r["text_later"],
                        risk="", decision="", earlier_anchor="", later_anchor="", reason_en=""))
    return out


def _to_csv(rows):
    keys = list(rows[0].keys())
    buf = __import__("io").StringIO()
    w = csv.DictWriter(buf, fieldnames=keys)
    w.writeheader()
    for r in rows:
        w.writerow(r)
    return buf.getvalue()


def _prompt(rows):
    n = len(rows)
    return f"""# DJIA-30 audit subset: filing-level realized-event review

Review each pair below using skills/filing-risk-review/SKILL.md. For EVERY row of
results/djia_audit_manifest.csv, read both complete Item 1A texts listed in prior_text
and later_text (paths are absolute), then fill: decision = yes / no / review, two short
exact anchors (earlier_anchor from the prior text, later_anchor from the later text) and
reason_en. A yes requires the same exposure across years plus a NEWLY confirmed concrete
operating or financial consequence in the later filing. Use 'no' for repeated/hypothetical
changes and 'review' when uncertain. Do not infer stock-price performance.

Keep the machine scores T and upward_w visible while judging; your job is to verify and
correct them, NOT to match them. After filling, run:
    python3 skills/filing-risk-review/check_evidence.py PRIOR_TEXT LATER_TEXT OUTPUT_CSV
for each row and resolve genuine source errors.

Pairs: {n}
"""


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forecasts-only", action="store_true",
                        help="Refresh market results and retain the existing agent audit queue.")
    main(forecasts_only=parser.parse_args().forecasts_only)