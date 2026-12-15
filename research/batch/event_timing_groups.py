"""Group the original stock volatility windows by New York calendar-date overlap."""
from datetime import date, datetime
from statistics import mean, median

from run import HERE, read_csv, write_csv


def summarize(folder):
    dates = read_csv(folder / "filing_event_dates.csv")
    by_case = {r["case"]: r for r in dates}
    if len(by_case) != len(dates):
        raise ValueError("Duplicate cases in filing calendar")
    windows = read_csv(folder / "paired_volatility.csv")
    summary = []
    for window in ("early_21", "original"):
        rows = [r for r in windows if r["window"] == window]
        if len(rows) != len(dates) or {r["case"] for r in rows} != set(by_case):
            raise ValueError(f"Incomplete or duplicated cases for {window}")
        groups = {"same calendar date": [], "different calendar dates": []}
        for r in rows:
            event = by_case[r["case"]]
            release = date.fromisoformat(event["earnings_release_date"])
            accepted = datetime.fromisoformat(event["ten_k_accepted_new_york"]).date()
            if accepted < release or r["filed"] != event["ten_k_filing_date"]:
                raise ValueError(f"Event dates do not reconcile for {r['case']}")
            group = "same calendar date" if release == accepted else "different calendar dates"
            groups[group].append(r)
        for group, subset in groups.items():
            if not subset:
                continue
            changes = [float(r["change_pp"]) for r in subset]
            summary.append(dict(window=window, timing_group=group, filings=len(subset),
                                declines=sum(d < 0 for d in changes), mean_change_pp=mean(changes),
                                median_change_pp=median(changes),
                                mean_change_minus_spy_pp=mean(float(r["change_minus_spy_pp"]) for r in subset),
                                cases=" | ".join(sorted(r["case"] for r in subset))))
    return summary


if __name__ == "__main__":
    out = HERE / "results"
    results = summarize(out)
    write_csv(out / "volatility_by_event_timing.csv", results, list(results[0]))
    for r in results:
        print(r["window"], r["timing_group"], f"{r['declines']}/{r['filings']} declined",
              f"mean change {r['mean_change_pp']:+.2f} pp")
