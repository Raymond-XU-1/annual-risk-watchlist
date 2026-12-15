"""Run the frozen three-issuer Item 1A pilot. Run from any directory."""
import hashlib
import json
from datetime import date
from statistics import mean

from forecast import compare
from run import HERE, PAIRS, ROOT, read_csv, source, write_csv
from volatility import calculate

OUT = HERE / "results"
INPUT = ROOT / "research/local_inputs"


def build_panel():
    sessions = [r["date"] for r in read_csv(INPUT / "sessions.csv")]
    if sessions != sorted(set(sessions)):
        raise ValueError("Calendar must be sorted and unique")
    freeze = json.loads((OUT / "triage_freeze.json").read_text())
    price_sources = json.loads((OUT / "triage_price_sources.json").read_text())
    panel = []
    for name, digest in freeze["audits_sha256"].items():
        audit = OUT / name
        if hashlib.sha256(audit.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Frozen labels changed in {name}")
        for r in read_csv(audit):
            old, new = PAIRS[r["case"]]
            if any(r[k] not in source(rec).read_text() or not r[k].strip()
                   for k, rec in (("prior_anchor", old), ("current_anchor", new))):
                raise ValueError(f"Reviewed source mismatch for {r['case']}")
            ticker, filed = new["ticker"], new["filed"]
            prices = INPUT / (ticker + ".csv")
            if hashlib.sha256(prices.read_bytes()).hexdigest() != price_sources[ticker]["sha256_csv"]:
                raise ValueError(f"Price snapshot changed for {ticker}")
            before = [s for s in sessions if s < filed][-64:]
            after = [s for s in sessions if s > filed][:63]
            if len(before) != 64 or len(after) != 63 or after[-1] > "2026-06-30":
                raise ValueError(f"Incomplete calendar window for {r['case']}")
            actual = [d["date"] for d in read_csv(prices) if before[0] <= d["date"] <= after[-1]]
            expected = [d for d in sessions if before[0] <= d <= after[-1]]
            if actual != expected:
                raise ValueError(f"Price/session mismatch for {r['case']}")
            win = calculate(prices, date.fromisoformat(filed))
            panel.append(dict(case=r["case"], ticker=ticker, filed=filed, agent_signal=r["agent_signal"],
                              reviewed_signal=r["reviewed_signal"], trailing_63=win["pre_filing_63"]["annualized_volatility"],
                              future_22_63=win["post_days_22_63"]["annualized_volatility"], matured=after[-1]))
    if len(panel) != 12 or len({r["case"] for r in panel}) != 12:
        raise ValueError("Expected the 12 unique frozen pilot cases")
    return sorted(panel, key=lambda r: r["filed"]), sessions


def main():
    panel, sessions = build_panel()
    write_csv(OUT / "triage_volatility_panel.csv", panel, list(panel[0]))
    summaries = {}
    for field in ("reviewed_signal", "agent_signal"):
        rows = []
        for r in panel:
            label = r[field]
            if label not in ("YES", "NO CONFIRMED EVENT", "UNCERTAIN"):
                raise ValueError(f"Unknown label {label}")
            rows.append(dict(r, agent_status="anchors_checked", price_status="complete",
                             yes=int(label == "YES"), review=int(label == "UNCERTAIN")))
        forecasts, skipped = compare(rows, sessions, drop_ambiguous=True)
        columns = "case filed signal training_cases training_group actual persistence price_only price_and_text".split()
        write_csv(OUT / f"triage_forecasts_{field}.csv", forecasts, columns)
        errors = {key: 100 * mean(abs(f[key] - f["actual"]) for f in forecasts)
                  for key in ("persistence", "price_only", "price_and_text")} if forecasts else {}
        summaries[field] = dict(scored=len(forecasts), scored_yes=sum(f["signal"] for f in forecasts),
                                mae_annualized_percentage_points=errors, skipped=dict(skipped))
    result = json.dumps(summaries, indent=2)
    (OUT / "triage_volatility_results.json").write_text(result + "\n")
    print(result)


if __name__ == "__main__":
    main()
