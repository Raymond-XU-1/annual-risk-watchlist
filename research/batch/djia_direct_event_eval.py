"""Retrospective filing-date replay using the saved decisions directly.

Compare volatility persistence, a historical mean adjustment, and the same
adjustment conditioned on the reviewed yes/no event. Cases selected for review
are not a random or prospectively held-out sample. The independent variable is
disclosure as interpreted later from filing text, not the date of the event.
"""
import argparse
import csv
from collections import Counter
from pathlib import Path
from statistics import mean

from djia_backtest import read_csv, sessions_list, window_status_market


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def load_events(project, panel=None, registry=None):
    from review_registry import read_registry
    panel = panel if panel is not None else read_csv(project / "batch/results/djia_panel.csv")
    filings = {r["case"]: r for r in panel}
    registry = registry if registry is not None else read_registry(project, panel)
    events = []
    sessions = sessions_list()
    for review in registry:
        case, label = review["case"], review["model_decision"]
        if not label:
            continue
        filing = filings[case]
        w = window_status_market(filing, sessions)
        if w is None:
            raise ValueError(f"Missing market window for {case}")
        after = [s for s in sessions if s > filing["filed"]]
        for horizon, day, end, future, spy in [
            ("22-63", 63, w["outcome_end"], w["future_22_63"], w["spy_22_63"]),
            ("1-21", 21, after[20], w["future_1_21"], w["spy_1_21"]),
        ]:
            assert end == after[day-1]
            change = future - w["trailing"]
            events.append(dict(case=case, filed=filing["filed"], end=end, label=label, window=horizon,
                               trailing=w["trailing"], future=future, level_change=change,
                               excess=change-(spy-w["spy_trailing"])))
    return events


def evaluate(events):
    predictions = []
    for row in sorted(events, key=lambda r: (r["filed"], r["case"], r["window"])):
        train = [r for r in events if r["window"] == row["window"] and r["end"] < row["filed"]]
        counts = Counter(r["label"] for r in train)
        if not counts["yes"] or not counts["no"]:
            continue
        group = [r for r in train if r["label"] == row["label"]]
        for target in ("excess", "level_change"):
            level = target == "level_change"
            base = row["trailing"] if level else 0.
            actual = row["future"] if level else row["excess"]
            price = base + mean(r[target] for r in train)
            text = base + mean(r[target] for r in group)
            predictions.append(dict(case=row["case"], filed=row["filed"], window=row["window"],
                                    target="firm_level" if level else "SPY_adjusted_change", label=row["label"],
                                    n_yes=counts["yes"], n_no=counts["no"], last_training_outcome=max(r["end"] for r in train),
                                    actual=actual, persistence=base, historical_mean=max(0.,price) if level else price,
                                    event_group_mean=max(0.,text) if level else text))
    return predictions


def main(project, output, panel=None, registry=None):
    rows = evaluate(load_events(project, panel, registry))
    summary = []
    for window in ("22-63", "1-21"):
        for target in ("firm_level", "SPY_adjusted_change"):
            cases = [r for r in rows if r["window"] == window and r["target"] == target]
            if not cases:
                raise ValueError("No eligible comparable forecasts")
            summary.append(dict(window=window, target=target, n=len(cases),
                                n_yes=sum(r["label"]=="yes" for r in cases),
                                n_issuers=len({r["case"].split("-")[0] for r in cases}),
                                **{model+"_mae_pp":100*mean(abs(r[model]-r["actual"]) for r in cases)
                                   for model in ("persistence","historical_mean","event_group_mean")}))
    output.mkdir(parents=True, exist_ok=True)
    write_csv(output / "djia_direct_event_forecasts.csv", rows)
    write_csv(output / "djia_direct_event_scores.csv", summary)
    for r in summary:
        print(r)


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=root / "batch/results")
    main(root, cli.parse_args().output)
