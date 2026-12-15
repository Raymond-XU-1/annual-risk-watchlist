"""Run the offline multi-issuer disclosure study from any working directory."""
import argparse
import csv
from datetime import date
import json
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from rank import rank, ranked
from forecast import compare
from statistics import mean

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "finance"))
sys.path.insert(0, str(ROOT / "skills/filing-risk-review"))
from volatility import calculate
from check_evidence import check

FILINGS = json.loads((HERE / "filings.json").read_text())
PAIRS = {f"{old['ticker']}-{old['fy']}-{new['fy']}":(old,new) for old in FILINGS.values()
         if (new := FILINGS.get(f"{old['ticker']}-{old['fy']+1}"))}


def write_csv(path, rows, fields):
    path.parent.mkdir(parents=True,exist_ok=True)
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False, newline="",encoding="utf-8") as tmp:
        writer = csv.DictWriter(tmp, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    Path(tmp.name).replace(path)


def source(record):
    return ROOT / record["text"]


def read_csv(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))


def run_folder(case):
    if case == "MSFT-2022-2023":
        return ROOT / "workswarm/runs/msft-fy22-fy23-item1a-review"
    return ROOT / "workswarm/runs" / case


def score_reference():
    selected = {}
    for r in read_csv(ROOT / "pilot/evidence.csv"):
        if r["decision"] == "yes":
            year = int(r["period_end_year"])
            selected.setdefault(f"{r['ticker']}-{year-1}-{year}",[]).append(r)
    return selected


def screen():
    references = score_reference()
    checks = []
    counts = []
    for case,(old,new) in PAIRS.items():
        rows = rank(source(old).read_text(),source(new).read_text())
        counts.append(dict(case=case,rankable_sentences=len(rows)))
        for metric in ("novelty","priority"):
            order = ranked(rows,metric)
            path = HERE / "local_shortlists" / case / (metric + ".csv")
            write_csv(path,order[:10],list(order[0]))
            for ref in references.get(case,[]):
                loc = next((i for i,r in enumerate(order,1) if ref["later_anchor"] in r["later_sentence"]),None)
                checks.append(dict(case=case,risk=ref["risk"],method=metric,rank=loc or "",
                                   found_in_top_10=int(loc is not None and loc <= 10)))
    write_csv(HERE/"results/screen_counts.csv",counts,list(counts[0]))
    write_csv(HERE/"results/development_retrieval.csv",checks,list(checks[0]))
    print(f"Screened {len(counts)} annual comparisons. Each shortlist has at most 10 sentences.")
    for metric in ("novelty","priority"):
        subset = [r for r in checks if r["method"] == metric]
        print(f"{metric}: retrieved {sum(r['found_in_top_10'] for r in subset)}/{len(subset)} known positive later anchors in the first 10.")


def prompt(case):
    old,new = PAIRS[case]
    folder = run_folder(case)
    if folder.exists():
        raise ValueError(f"{case} already has a run folder. Preserve it and choose a new case.")
    print(f"""Use skills/filing-risk-review/SKILL.md. Review {old['ticker']} FY{old['fy']} and FY{new['fy']} in English.
Read both complete Item 1A extracts at {old['text']} and {new['text']}.
Earlier filing: {old['filed']} {old['url']}
Later filing: {new['filed']} {new['url']}
During labeling use only the two extracts, filing identities and skill. Cover the full sections, including removed and unpaired risks.
Save candidates.csv and review.md in {folder.relative_to(ROOT)}. Preserve the two-sided quotes and explain any exclusions or ambiguous cases.
Run python3 batch/run.py verify {case} from the project root and show its output.
Leave the price data, shortlists, pilot labels and other runs unopened until these labels are saved.""")


def verify(case):
    old,new = PAIRS[case]
    folder = run_folder(case)
    check(source(old),source(new),folder)
    rows = read_csv(folder/"candidates.csv")
    return {label: sum(r["decision"] == label for r in rows) for label in ("yes","no","review")}


def panel():
    calendar = [r['date'] for r in read_csv(ROOT/'research/local_inputs/sessions.csv')]
    if calendar != sorted(set(calendar)):
        raise ValueError("Session calendar must have unique dates in order")
    results = []
    for case,(old,new) in PAIRS.items():
        folder = run_folder(case)
        prices = ROOT/'research/local_inputs'/(new['ticker']+'.csv')
        r = dict(case=case,filed=new['filed'],agent_status="pending",yes="",no="",review="",
                 price_status="missing_series",trailing_63="",future_1_21="",future_22_63="")
        if folder.exists():
            labels = verify(case)
            r.update(labels,agent_status="anchors_checked")
        if prices.exists():
            filed = new['filed']
            before = [d for d in calendar if d < filed][-64:]
            after = [d for d in calendar if d > filed][:63]
            dates = [d['date'] for d in read_csv(prices)]
            if len(before)==64 and len(after)==63 and after[-1] <= "2026-06-30" and (
                [d for d in dates if before[0]<=d<=after[-1]] ==
                [d for d in calendar if before[0]<=d<=after[-1]]):
                win = calculate(prices,date.fromisoformat(filed))
                r.update(price_status="complete",
                         trailing_63=win['pre_filing_63']['annualized_volatility'],
                         future_1_21=win['post_days_1_21']['annualized_volatility'],
                         future_22_63=win['post_days_22_63']['annualized_volatility'])
            else:
                r['price_status']="incomplete_window"
        results.append(r)
    write_csv(HERE/"results/panel.csv",results,list(results[0]))
    print(f"{len(results)} cases; {sum(r['price_status']=='complete' for r in results)} with all price windows; {sum(r['agent_status']=='anchors_checked' for r in results)} with checked agent evidence.")


def backtest():
    # Rebuild before scoring so newly verified cases are picked up automatically.
    panel()
    rows = read_csv(HERE/"results/panel.csv")
    sessions = [r["date"] for r in read_csv(ROOT/"research/local_inputs/sessions.csv")]
    output = HERE/"results"
    for name, drop in (("strict",False),("drop_ambiguous",True)):
        forecasts, skipped = compare(rows,sessions,drop)
        fields = ["case","filed","signal","training_cases","training_group","actual","persistence","price_only","price_and_text"]
        write_csv(output/f"forecasts_{name}.csv", forecasts, fields)
        scores = {m:mean(abs(r[m]-r["actual"]) for r in forecasts)*100 for m in
                  ("persistence","price_only","price_and_text")} if forecasts else {}
        summary = dict(eligible_for_comparison=len(forecasts),tested_positive=sum(r["signal"] for r in forecasts),
                       mae_percentage_points=scores,skipped_verified_cases=dict(skipped))
        (output/f"forecast_status_{name}.json").write_text(json.dumps(summary,indent=2)+"\n")
        print(f"{name}: {len(forecasts)} scored cases; MAE (percentage points): {scores or 'unavailable'}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action",required=True)
    for action in ("list","screen","panel","backtest"):
        sub.add_parser(action)
    for action in ("prompt","verify"):
        sub.add_parser(action).add_argument("case",choices=sorted(PAIRS))
    args = cli.parse_args()
    if args.action == "list":
        print("\n".join(sorted(PAIRS)))
    elif args.action == "screen":
        screen()
    elif args.action == "backtest":
        backtest()
    elif args.action == "panel":
        panel()
    elif args.action == "prompt":
        prompt(args.case)
    else:
        verify(args.case)
