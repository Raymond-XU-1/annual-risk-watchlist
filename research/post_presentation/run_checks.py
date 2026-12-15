"""Reproduce the two disclosed forecast tasks and test longer price histories.

Run from the project root with Python 3 and NumPy. The output directory must
be new. All original features and labels remain fixed. See design.md.
"""

import argparse
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
BATCH = ROOT / "batch"
RESULTS = BATCH / "results"
FROZEN = RESULTS / "agent_evidence_20261123"
sys.path[:0] = [str(FROZEN), str(BATCH)]
import experiment
import djia_backtest as market
import screening_snapshot as screen

RULES = ["Q", "Blend", "Year", "Robust"]
TASKS = {
    "22_63": ("level", 68, ["A", "B", "C_content_20", "B+label_20", "D_evidence_20"]),
    "1_21": ("excess", 75, ["price_drift", "calibrated_B", "calibrated_C_content_20",
                              "calibrated_B+label_20", "calibrated_D_evidence_20"]),
}


def fingerprint(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@lru_cache(None)
def load_series(path):
    raw = experiment.read(path)
    dates = [r["date"] for r in raw]
    values = [float(r["adjusted_close"]) for r in raw]
    if dates != sorted(set(dates)) or not all(math.isfinite(v) and v > 0 for v in values):
        raise ValueError(f"Invalid quotes in {path.name}")
    return dict(zip(dates, values))


def history(ticker, before, span):
    path = market.price_path(ticker)
    for source in [path, path.with_name(f"{ticker}_yahoo_2026_06.csv")]:
        if not source.is_file():
            continue
        levels = load_series(source)
        # Select the original price vintage using its coverage, as in window_status.
        # Only prices from before the filing enter the estimates below.
        if not all(day in levels for day in span):
            continue
        if not all(day in levels for day in before):
            return None
        # Independent computation via log price differences and NumPy ddof=1.
        returns = np.diff(np.log([levels[day] for day in before]))
        quarter = float(returns[-63:].std(ddof=1) * math.sqrt(252))
        year = float(returns.std(ddof=1) * math.sqrt(252))
        typical = float(np.median(returns.reshape(12, 21).std(axis=1, ddof=1)) * math.sqrt(252))
        return dict(Q=quarter, Blend=(quarter + year) / 2, Year=year,
                    Robust=math.sqrt(quarter * typical), file=source.name)
    return None


def prepare_history(data, sessions):
    by_case = {}
    missing = []
    for row in data:
        case = row["case"]
        if case in by_case:
            continue
        before = [day for day in sessions if day < row["filed"]][-253:]
        assert len(before) == 253
        end = [d for d in sessions if d > row["filed"]][62]
        span = [d for d in sessions if before[-64] <= d <= end]
        stock = history(row["ticker"], before, span)
        spy = history("SPY", before, span)
        if stock is None or spy is None:
            missing.append(case)
            by_case[case] = {rule: (0., 0.) for rule in RULES}
            continue
        assert abs(stock["Q"] - row["base"]) < 1e-12, case
        by_case[case] = {rule: (stock[rule] - stock["Q"], spy[rule] - spy["Q"]) for rule in RULES}
    assert sorted(missing) == ["NVDA-2021-2022", "WMT-2021-2022"]
    return by_case, sorted(missing)


def paired_summary(group, baseline):
    lookup = {r["case"]: r["prediction"] for r in baseline}
    assert len(group) == len(lookup) and set(lookup) == {r["case"] for r in group}
    comparison = experiment.paired(group, lookup)
    issuer_deltas, years = defaultdict(list), defaultdict(list)
    deltas = []
    for r in group:
        diff = 100 * (abs(r["prediction"] - r["actual"]) - abs(lookup[r["case"]] - r["actual"]))
        deltas.append(diff)
        issuer_deltas[r["ticker"]].append(diff)
        years[r["filed"][:4]].append(diff)
    return dict(delta_pp=mean(deltas), low=comparison["ci_low"], high=comparison["ci_high"],
                case_wins=sum(d < -1e-10 for d in deltas), case_ties=sum(abs(d) < 1e-10 for d in deltas),
                issuer_wins=sum(mean(items) < -1e-10 for items in issuer_deltas.values()),
                issuers=len(issuer_deltas), omission_wins=comparison["leave_one_issuer_out_wins"],
                by_filing_year_pp={year: mean(ds) for year, ds in sorted(years.items())})


def evaluate(data, histories, missing):
    reference = {(r["case"], r["window"], r["target"], r["model"]): r
                 for r in experiment.read(FROZEN / "predictions.csv")}
    rows, scores, differences = [], [], {}
    for window, (target, count, methods) in TASKS.items():
        original = {}
        for rule in RULES:
            sample = []
            for r in data:
                if r["window"] != window:
                    continue
                firm_change, spy_change = histories[r["case"]][rule]
                shift = firm_change if target == "level" else firm_change - spy_change
                sample.append(dict(r, shift=shift, residual=r[target] - shift))
            groups = defaultdict(list)
            for current in sample:
                past = [r for r in sample if r["end"] < current["filed"]]
                if len(past) < 8 or len({x["event"] for x in past}) < 2:
                    continue
                assert current["case"] not in missing
                increments = experiment.fit_predict(past, current, "residual")
                base = current["base"] if target == "level" else 0.
                for name, method in zip(["A", "B", "C", "Label", "D"], methods):
                    prediction = float(base + current["shift"] + increments[method])
                    if target == "level":
                        prediction = max(0., prediction)
                    result = dict(case=current["case"], ticker=current["ticker"], filed=current["filed"],
                                  window=window, target=target, rule=rule, model=name, original_model=method,
                                  prediction=prediction, actual=base + current[target], reference=base,
                                  n_training=len(past), latest_outcome=max(r["end"] for r in past))
                    saved = reference[(current["case"], window, target, method)]
                    assert result["latest_outcome"] == saved["latest_outcome"] < result["filed"]
                    assert abs(result["actual"] - float(saved["actual"])) < 1e-12
                    if rule == "Q":
                        assert abs(prediction - float(saved["prediction"])) < 1e-12
                    groups[name].append(result)
                    rows.append(result)
            if rule == "Q":
                original = groups
            for name, group in groups.items():
                assert len(group) == count
                mse = mean((r["actual"] - r["prediction"])**2 for r in group)
                reference_mse = mean((r["actual"] - r["reference"])**2 for r in group)
                score = dict(window=window, target=target, rule=rule, model=name, n=len(group),
                             issuers=len({r["ticker"] for r in group}),
                             mae_pp=100 * mean(abs(r["actual"] - r["prediction"]) for r in group),
                             rmse_pp=100 * math.sqrt(mse), r2=1 - mse / reference_mse)
                scores.append(score)
                for other, controls in [("price", groups["A"]), ("text", groups["B"]), ("original", original[name])]:
                    if controls is group:
                        continue
                    key = f"{window}/{rule}/{name}_vs_{other}"
                    differences[key] = paired_summary(group, controls)
    return rows, scores, differences


def verify_inputs():
    """Reconcile registry against the active recovery mapping and quote sources."""
    registry = experiment.read(RESULTS / "programme_cases.csv")
    accepted = json.loads((BATCH / "source_recovery/accepted_cases.json").read_text())
    held = {r["case"] for r in experiment.read(BATCH / "hold_closure_20261119/queue.csv")
            if r["task"] == "source_repair"}
    mismatched, names, candidates = [], [], 0
    for row in registry:
        case = row["case"]
        source = accepted.get(case, row)
        if any(source[k] != row[k] for k in ("prior_text", "later_text")):
            mismatched.append(case)
        prior, later = [(ROOT / source[k]).read_text(encoding="utf-8-sig") for k in ("prior_text", "later_text")]
        checks = experiment.read(ROOT / row["review_folder"] / "candidates.csv")
        assert checks
        for check in checks:
            assert check["earlier_anchor"].strip() and check["earlier_anchor"] in prior, case
            assert check["later_anchor"].strip() and check["later_anchor"] in later, case
        candidates += len(checks)
        if row["saved_decision"] == "review":
            names.append(case)
    assert len(registry) == len({r["case"] for r in registry}) == 120
    assert set(mismatched) <= held
    return dict(review_counts=dict(Counter(r["saved_decision"] for r in registry)),
                candidates=candidates, anchors=2*candidates, uncertain_cases=sorted(names),
                recovery_path_differences=sorted(mismatched), source_exclusions=sorted(held))


def review_budget(held, sessions):
    registry = {r["case"]: r for r in experiment.read(RESULTS / "programme_cases.csv")}
    docs = []
    for row in market.load_panel():
        case = row["case"]
        label = registry[case]["model_decision"]
        if case in held or label not in ("yes", "no"):
            continue
        vol = market.window_status_market(row, sessions)["trailing"]
        docs.append(dict(case=case, ticker=row["ticker"], filed=row["filed"], label=label,
                         t=float(row["t"]), realized_w=float(row["realized_w"]), trailing_vol=vol))
    all_rows = screen.scores(docs)
    prior_only = [r for r in all_rows if r["past_text_score"] is not None]
    assert len(all_rows) == 92 and len(prior_only) == 84
    report = {}
    for name, subset, text_key in [("all", all_rows, "text_score"), ("past_ranks", prior_only, "past_text_score")]:
        assert all(r["last_prior_filing"] < r["filed"] for r in subset)
        cross = [dict(r, text_score=r[text_key]) for r in subset]
        report[name] = {key: screen.metrics(cross, key) for key in ["text_score","trailing_vol"]}
        report[name]["uncertainty"] = screen.intervals(cross)
        for key in ("text_score", "trailing_vol"):
            ranked = sorted(cross, key=lambda r: (-r[key], r["case"]))
            report[name][key]["tied_at_cutoff"] = ranked[19][key] == ranked[20][key]
            report[name][key]["top20_ids"] = [r["case"] for r in ranked[:20]]
    return all_rows, report


def main(destination):
    if destination.exists():
        raise FileExistsError("Use a new output directory to keep previous runs intact")
    audit = verify_inputs()
    data, features = experiment.build_inputs(ROOT)
    assert len(features) == 84
    sessions = market.sessions_list()
    histories, missing = prepare_history(data, sessions)
    rows, scores, deltas = evaluate(data, histories, missing)
    screening, reviews = review_budget(audit["source_exclusions"], sessions)
    sources = [FROZEN / f for f in ("experiment.py", "predictions.csv", "scores.csv", "features.csv")]
    sources += [RESULTS / f for f in ("programme_cases.csv", "djia_panel.csv", "djia_order_coverage.csv")]
    sources += [Path(__file__), BATCH / "screening_snapshot.py", BATCH / "djia_backtest.py"]
    sources += sorted((ROOT / "research/local_inputs").glob("*.csv"))
    audit.update(training_only_fallback=missing, n_eligible=len(features),
                 hashes={str(f.relative_to(ROOT)):fingerprint(f) for f in sources})
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as scratch:
        stage = Path(scratch) / "results"
        stage.mkdir()
        experiment.save(stage / "forecasts.csv", rows)
        experiment.save(stage / "scores.csv", scores)
        experiment.save(stage / "screening.csv", screening)
        for name, content in [("comparisons", deltas), ("screening", reviews), ("audit", audit)]:
            (stage / f"{name}.json").write_text(json.dumps(content, indent=2, sort_keys=True) + "\n")
        stage.rename(destination)
    for row in scores:
        print(row["window"], row["rule"], row["model"], f'MAE {row["mae_pp"]:.4f} R2 {row["r2"]:.4f}')
    print("Verified anchors:", audit["anchors"], "Forecasts:", len(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    main(parser.parse_args().output.resolve())
