"""Build the integrated programme. Use --full for study replay, --check for verification."""
import json
import sys
from collections import Counter
from pathlib import Path

import build_filing_review
import djia_backtest
import djia_direct_event_eval
import djia_direction_r2
import djia_order_test
import djia_signal
import triage
from review_registry import read_registry, write_status

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analyst"))
from check import check as check_watchlist


def refresh(stage):
    manifest = json.loads((ROOT / "batch/djia_universe.json").read_text())
    tickers = {row["ticker"] for row in manifest.values()}
    expected = {f"{t}-{y}" for t in tickers for y in range(2021, 2026)}
    if len(tickers) != 30 or expected != set(manifest):
        raise ValueError("The fixed universe needs 30 issuers and five annual records per issuer")
    print("Reading the two full Item 1A extracts for every adjacent pair.", flush=True)
    passages = []
    panel = djia_signal.build_panel(output=stage, passages=passages)
    if len(panel) != 120 or any(r.get("error") for r in panel):
        raise ValueError("Incomplete filing-pair signal extraction")
    registry = read_registry(ROOT, panel)
    write_status(stage, registry)
    usable = {r["case"] for r in registry if r["review_status"] != "source hold"}
    passages = [r for r in passages if r["case"] in usable]
    djia_order_test.save(stage / "filing_passages.csv", ["case","prior_line","prior_quote","later_line","later_quote"], passages)
    print("Checking the saved triage and cross-section analyst runs.", flush=True)
    triage_cases = [case for batch in triage.BATCHES.values() for case in batch]
    for case in triage_cases:
        triage.verify(case)
    watchlists = sorted((ROOT / "analyst").glob("*-20??-20??.json"))
    for path in watchlists:
        check_watchlist(path, ROOT / "workswarm/runs" / (path.stem+"-watchlist"))
    print("Replaying stock and SPY returns in filing-date order.", flush=True)
    djia_backtest.main(forecasts_only=True, output=stage, panel=panel)
    djia_order_test.main(ROOT, stage, panel)
    djia_direct_event_eval.main(ROOT, stage, panel, registry)
    djia_direction_r2.save(stage / "djia_volatility_direction.csv", djia_direction_r2.directions(ROOT, panel))
    scores = djia_direction_r2.r2_scores(stage)
    djia_direction_r2.save(stage / "djia_benchmark_r2.csv", scores)
    build_filing_review.build(ROOT, stage / "Filing Risk Review.html", stage)
    stats = dict(issuers=len(tickers), panel_year_labels=[2021,2022,2023,2024,2025],
                 annual_records=len(manifest), pairs=len(panel), displayed_passage_pairs=len(passages),
                 verified_audit_folders=sum(bool(r["saved_decision"]) for r in registry),
                 audit_status=dict(Counter(r["review_status"] for r in registry)),
                 verified_triage_pairs=len(triage_cases), verified_cross_section_cases=len(watchlists),
                 strict_text_forecasts=next(r["n"] for r in scores if r["cohort"]=="structural_text_qc_sensitivity" and r["target"]=="firm_level"),
                 direct_event_forecasts=next(r["n"] for r in scores if r["cohort"]=="agent_reviewed" and r["window"]=="22-63" and r["target"]=="firm_level"))
    (stage / "programme_status.json").write_text(json.dumps(stats, indent=2)+"\n")
    return stats


if __name__ == "__main__":
    # The November engine remains callable as refresh(stage) for isolated replay.
    import subprocess
    if not __debug__:
        raise SystemExit("Enable Python assertions.")
    raise SystemExit(subprocess.call([sys.executable, "-B", ROOT / "post_presentation/programme/build.py", *sys.argv[1:]],cwd=ROOT))
