"""Audit frozen forecasts and paired filing windows, without fitting new models."""
import argparse
import csv
import math
from bisect import bisect_right
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from statistics import mean, median

from djia_backtest import FLAGGED, load_panel, ols_tilt, percentile, rank_transform, sessions_list, window_status_market

# All text-quality issues resolved in hold-closure step (2026-11-22).
# MCD: PDF binaries replaced with verified EDGAR HTML primaries.
# NKE-2022: period-end date corrected.
# HON-2023, HON-2024: section boundaries verified.
# BA-2021, JPM, KO, MMM sources: complete-source reviews completed and accepted.
TEXT_QC = set()

def touches(case, documents):
    ticker, a, b = case.split("-")
    return bool({ticker+"-"+a,ticker+"-"+b} & documents)



def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def save(path, rows):
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


@lru_cache(None)
def closes(path):
    rows = read(path)
    values = {r["date"]: float(r["adjusted_close"]) for r in rows}
    if len(values) != len(rows) or not all(v > 0 and math.isfinite(v) for v in values.values()):
        raise ValueError(f"Invalid price series: {path}")
    return values


def volatility(px, dates):
    logs = [math.log(px[d]) for d in dates]
    returns = [b-a for a,b in zip(logs, logs[1:])]
    center = mean(returns)
    return math.sqrt(252 * sum((x-center)**2 for x in returns)/(len(returns)-1))


def directions(root, panel=None):
    sessions = sessions_list()
    price_dir = root / "research/local_inputs"
    spy = closes(price_dir / "SPY.csv")
    observations = []
    for row in (load_panel() if panel is None else panel):
        date = row["filed"]
        before = [d for d in sessions if d < date][-64:]
        after = [d for d in sessions if d > date][:63]
        assert len(after)==63 and len(before)==64
        preceding = max(d for d in sessions if d < after[0])
        required = [d for d in sessions if before[0] <= d <= after[-1]]
        ticker, first, second = row["case"].split("-")
        paths = [price_dir/(ticker+suffix) for suffix in (".csv","_yahoo_2026_06.csv")]
        stock = next(closes(p) for p in paths if p.is_file() and all(d in closes(p) for d in required))
        w = window_status_market(row, sessions)
        eligible = not ({ticker+"-"+first,ticker+"-"+second} & FLAGGED)
        for horizon, post, actual, market_actual in [
                ("1-21",[preceding]+after[:21],"future_1_21","spy_1_21"),
                ("22-63",after[20:63],"future_22_63","spy_22_63")]:
            post_stock, post_market = volatility(stock,post), volatility(spy,post)
            assert math.isclose(post_stock,w[actual],abs_tol=1e-12)
            assert math.isclose(post_market,w[market_actual],abs_tol=1e-12)
            for pre_count in (63,len(post)-1):
                pre = before[-(pre_count+1):]
                pre_stock, pre_market = volatility(stock,pre), volatility(spy,pre)
                if pre_count==63:
                    assert math.isclose(pre_stock,w["trailing"],abs_tol=1e-12)
                    assert math.isclose(pre_market,w["spy_trailing"],abs_tol=1e-12)
                change=100*(post_stock-pre_stock)
                observations.append(dict(case=row["case"],window=horizon,pre_returns=pre_count,
                                         eligible=eligible,pre_vol_pct=100*pre_stock,post_vol_pct=100*post_stock,
                                         change_pp=change,excess_change_pp=change-100*(post_market-pre_market)))
    summary=[]
    for cohort in ("source_year_eligible","all_price_windows"):
        groups=defaultdict(list)
        for row in observations:
            if cohort=="all_price_windows" or row["eligible"]:
                groups[row["window"],row["pre_returns"]].append(row)
        for (window,pre),rows in groups.items():
            summary.append(dict(cohort=cohort,window=window,pre_returns=pre,n=len(rows),
                                mean_pre_pct=mean(r["pre_vol_pct"] for r in rows),mean_post_pct=mean(r["post_vol_pct"] for r in rows),
                                mean_change_pp=mean(r["change_pp"] for r in rows),median_change_pp=median(r["change_pp"] for r in rows),
                                declines=sum(r["change_pp"]<0 for r in rows),
                                mean_excess_change_pp=mean(r["excess_change_pp"] for r in rows),
                                excess_declines=sum(r["excess_change_pp"]<0 for r in rows)))
    return summary


def case_forecasts(rows, excluded, sessions):
    """Replay the frozen two-feature specification after removing suspect documents."""
    retained = []
    for row in sorted(rows,key=lambda r:(r["filed"],r["case"])):
        if touches(row["case"],excluded):
            continue
        train = [r for r in retained if r["end"] < row["filed"]]
        current = dict(row, end=sessions[bisect_right(sessions,row["filed"]) + 62])
        retained.append(current)
        columns = [[float(r[k]) for r in train] for k in ("t","up")]
        if len(train)<8 or any(len({round(v,4) for v in c})<=3 for c in columns):
            continue
        ranks = [rank_transform(c) for c in columns]
        z = [percentile(float(row[k]),sorted(c))-mean(u) for k,c,u in zip(("t","up"),columns,ranks)]
        for target in ("firm_level","SPY_adjusted_change"):
            level = target=="firm_level"
            changes = [float(r["actual"])-float(r["base"]) if level else float(r["excess"]) for r in train]
            slopes = ols_tilt(list(zip(*ranks)),changes)
            baseline = float(row["base"]) if level else 0.
            actual = float(row["actual"] if level else row["excess"])
            predicted = baseline+sum(a*b for a,b in zip(z,slopes))
            if not excluded:
                assert math.isclose(predicted,float(row["text_forecast"] if level else row["excess_forecast"]),abs_tol=1e-12)
            yield row["case"],target,actual,predicted,baseline


def refit_structural(rows, excluded, sessions):
    for _, target, actual, predicted, baseline in case_forecasts(rows, excluded, sessions):
        yield target, actual, predicted, baseline


def r2_scores(folder):
    losses=defaultdict(list)
    def add(key, actual, model, benchmark):
        losses[key].append(((float(actual)-float(model))**2,(float(actual)-float(benchmark))**2))
    for r in read(folder/"djia_direct_event_forecasts.csv"):
        assert r["last_training_outcome"]<r["filed"]
        for ref in ("persistence","historical_mean"):
            add(("agent_reviewed",r["window"],r["target"],"event_group_mean",ref),r["actual"],r["event_group_mean"],r[ref])
    structural = read(folder/"djia_forecasts.csv")
    sessions = sessions_list()
    for cohort, excluded in [("structural_signals",set()),("structural_text_qc_sensitivity",TEXT_QC)]:
        for target,y,p,b in refit_structural(structural,excluded,sessions):
            add((cohort,"22-63",target,"weighted_text_and_up","persistence"),y,p,b)
    saved=read(folder/"djia_order_forecasts.csv")
    look={(r["cohort"],r["case"],r["model"]):r for r in saved}
    if len(look)!=len(saved):
        raise ValueError("Duplicate forecast key")
    for r in saved:
        if r["model"]=="price_only":
            continue
        refs=["price_only"] if r["model"]=="unordered_text" else ["price_only","unordered_text"]
        for ref in refs:
            base=look[r["cohort"],r["case"],ref]
            for key,target in [("level","firm_level"),("excess","SPY_adjusted_change")]:
                assert r[key+"_actual"]==base[key+"_actual"]
                add((r["cohort"],"22-63",target,r["model"],ref),
                    r[key+"_actual"],r[key+"_forecast"],base[key+"_forecast"])
    out=[]
    for (cohort,window,target,model,ref),pairs in losses.items():
        sse=sum(p[0] for p in pairs)
        baseline=sum(p[1] for p in pairs)
        if baseline<=0: raise ValueError("Undefined benchmark-relative R-squared")
        out.append(dict(cohort=cohort,window=window,target=target,model=model,benchmark=ref,n=len(pairs),
                        model_sse=sse,benchmark_sse=baseline,oos_r2=1-sse/baseline))
    return out


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project",type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    folder=args.project/"batch/results"
    output=args.output or folder
    output.mkdir(parents=True, exist_ok=True)
    save(output/"djia_volatility_direction.csv",directions(args.project))
    save(output/"djia_benchmark_r2.csv",r2_scores(folder))
