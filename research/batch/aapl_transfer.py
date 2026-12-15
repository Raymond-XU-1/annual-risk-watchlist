"""Score Apple using only mature observations from the frozen three-issuer pilot."""
import hashlib
import json
from datetime import date
from statistics import mean

from forecast import compare
from run import PAIRS, ROOT, read_csv, source, write_csv
from triage_backtest import OUT, build_panel
from volatility import calculate


def main():
    pilot, sessions = build_panel()
    spec = json.loads((OUT / "triage_aapl_freeze.json").read_text())
    snapshot = json.loads((OUT / "triage_aapl_prices.json").read_text())
    prices = ROOT / snapshot["path"]
    audit = OUT / spec["audit"]
    for path, expected in ((prices, snapshot["sha256"]), (audit, spec["sha256"])):
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Frozen input changed: {path.name}")

    audits = read_csv(audit)
    if {r["case"] for r in audits} != {f"AAPL-{y}-{y+1}" for y in range(2021, 2025)} or len(audits) != 4:
        raise ValueError("Expected the four frozen Apple cases")
    training = [dict(r, agent_status="anchors_checked", price_status="complete",
                     yes=int(r["reviewed_signal"] == "YES"), review=int(r["reviewed_signal"] == "UNCERTAIN"))
                for r in pilot]
    forecasts = []
    skips = {}
    dates = [r["date"] for r in read_csv(prices)]
    for r in audits:
        case = r["case"]
        old, new = PAIRS[case]
        for record, field in ((old, "prior_anchor"), (new, "current_anchor")):
            if not r[field].strip() or r[field] not in source(record).read_text():
                raise ValueError(f"Source mismatch: {case} {field}")
        filed = new["filed"]
        before = [d for d in sessions if d < filed][-64:]
        after = [d for d in sessions if d > filed][:63]
        if len(before) != 64 or len(after) != 63 or after[-1] > "2026-06-30":
            raise ValueError(f"Incomplete session window for {case}")
        if [d for d in dates if before[0] <= d <= after[-1]] != [d for d in sessions if before[0] <= d <= after[-1]]:
            raise ValueError(f"Price coverage mismatch for {case}")
        w = calculate(prices, date.fromisoformat(filed))
        target = dict(case=case, filed=filed, agent_status="anchors_checked", price_status="complete",
                      yes=int(r["reviewed_signal"] == "YES"), review=int(r["reviewed_signal"] == "UNCERTAIN"),
                      trailing_63=w["pre_filing_63"]["annualized_volatility"],
                      future_22_63=w["post_days_22_63"]["annualized_volatility"])
        # A separate call per Apple filing prevents training on any other Apple outcomes.
        history = [row for row in training if row["matured"] < filed]
        predictions, omitted = compare(history + [target], sessions, drop_ambiguous=True)
        forecasts.extend(p for p in predictions if p["case"] == case)
        skips.update((c, reason) for c, reason in omitted if c == case)

    names = "case filed signal training_cases training_group actual persistence price_only price_and_text".split()
    write_csv(OUT / "triage_aapl_forecasts.csv", forecasts, names)
    scores = {k: 100 * mean(abs(r[k] - r["actual"]) for r in forecasts)
              for k in ("persistence", "price_only", "price_and_text")} if forecasts else {}
    summary = dict(scored=len(forecasts), skipped=skips, mae_annualized_percentage_points=scores)
    (OUT / "triage_aapl_results.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
