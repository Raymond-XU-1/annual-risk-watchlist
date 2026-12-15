"""Audit realized volatility before and after the 16 frozen pilot filings."""
import hashlib
import json
from math import isclose, log, sqrt, isfinite
from statistics import mean, median, stdev

from run import HERE, ROOT, read_csv, write_csv

OUT = HERE / "results"
INPUT = ROOT / "research/local_inputs"


def load_prices(path, digest, sessions):
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Price snapshot changed: {path.name}")
    rows = read_csv(path)
    dates = [r["date"] for r in rows]
    if dates != [d for d in sessions if dates[0] <= d <= dates[-1]]:
        raise ValueError(f"Invalid session coverage: {path.name}")
    values = [float(r["adjusted_close"]) for r in rows]
    if not all(isfinite(v) and v > 0 for v in values):
        raise ValueError(f"Invalid adjusted close: {path.name}")
    return dict(zip(dates[1:], [log(b / a) for a, b in zip(values, values[1:])]))


def main():
    sessions = [r["date"] for r in read_csv(INPUT / "sessions.csv")]
    if sessions != sorted(set(sessions)):
        raise ValueError("Invalid exchange calendar")
    sources = json.loads((OUT / "triage_price_sources.json").read_text())
    stocks = {t: load_prices(INPUT / (t + ".csv"), s["sha256_csv"], sessions) for t, s in sources.items()}
    apple = json.loads((OUT / "triage_aapl_prices.json").read_text())
    stocks["AAPL"] = load_prices(ROOT / apple["path"], apple["sha256"], sessions)
    spy = json.loads((OUT / "paired_market_source.json").read_text())
    market = load_prices(INPUT / "SPY_paired.csv", spy["sha256"], sessions)
    apple_audit = {r["case"]: r["reviewed_signal"] for r in read_csv(OUT / "triage_aapl_audit.csv")}
    cases = read_csv(OUT / "triage_volatility_panel.csv")
    for r in read_csv(OUT / "triage_aapl_forecasts.csv"):
        cases.append(dict(case=r["case"], ticker="AAPL", filed=r["filed"], trailing_63=r["persistence"],
                          future_22_63=r["actual"], reviewed_signal=apple_audit[r["case"]]))
    if {r["case"] for r in cases} != {f"{t}-{y}-{y+1}" for t in stocks for y in range(2021, 2025)} or len(cases) != 16:
        raise ValueError("Expected four issuers and four adjacent filing pairs each")
    output = []
    for case in cases:
        filed = case["filed"]
        prior = [d for d in sessions if d < filed][-63:]
        post = [d for d in sessions if d > filed][:63]
        if len(prior) != 63 or len(post) != 63 or post[-1] > "2026-06-30":
            raise ValueError(f"Incomplete window for {filed}")
        for name, before, after in (("original", prior, post[21:]), ("equal_length_42", prior[-42:], post[21:]),
                                    ("early_21", prior[-21:], post[:21])):
            def vol(series, dates):
                return 100 * sqrt(252) * stdev(series[d] for d in dates)
            stock = stocks[case["ticker"]]
            pre, later = vol(stock, before), vol(stock, after)
            if name == "original" and not (isclose(pre, 100*float(case["trailing_63"])) and
                                           isclose(later, 100*float(case["future_22_63"]))):
                raise ValueError(f"Independent recalculation disagrees for {case['case']}")
            market_delta = vol(market, after) - vol(market, before)
            output.append(dict(case=case["case"], ticker=case["ticker"], filed=filed, label=case["reviewed_signal"],
                               window=name, pre_start=before[0], pre_end=before[-1], post_start=after[0], post_end=after[-1],
                               pre_n=len(before), post_n=len(after), pre_pct=pre, post_pct=later, change_pp=later-pre,
                               spy_change_pp=market_delta, change_minus_spy_pp=later-pre-market_delta))
    write_csv(OUT / "paired_volatility.csv", output, list(output[0]))
    for key in ("original", "equal_length_42", "early_21"):
        subset = [r for r in output if r["window"] == key]
        deltas = [r["change_pp"] for r in subset]
        print(key, "declines", sum(d < 0 for d in deltas), "of",len(subset),
              "mean / median change (pp)", round(mean(deltas),2), round(median(deltas),2),
              "mean stock change minus SPY change (pp)", round(mean(r["change_minus_spy_pp"] for r in subset),2))


if __name__ == "__main__":
    main()
