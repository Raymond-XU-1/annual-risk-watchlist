"""Reconcile selected results with case rows. No network, new votes or model fits."""
import argparse
import csv
from collections import Counter
import json
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
PRIMARY = ("A", "B", "C_content_20", "B+label_20", "D_evidence_20")
SHORT = ("price_drift", "calibrated_B", "calibrated_C_content_20",
         "calibrated_B+label_20", "calibrated_D_evidence_20")

def read(path):
    with path.open(newline="", encoding="utf-8-sig") as src:
        return list(csv.DictReader(src))

def get(key):
    return read(HERE / (key + ".csv"))

def extract():
    old = PROJECT / "batch/results/agent_evidence_20261123/predictions.csv"
    keep = [r for r in read(old) if
            (r["window"] == "1_21" and r["target"] == "excess" and r["model"] in SHORT) or
            (r["window"] == "22_63" and r["target"] == "level" and r["model"] in PRIMARY)]
    assert len(keep) == 715
    with (HERE / "presentation.csv").open("w", newline="") as out:
        w = csv.DictWriter(out, keep[0].keys(), lineterminator="\n")
        w.writeheader()
        w.writerows(keep)
    path = PROJECT / "post_presentation/programme/validation/checks.json"
    rec = json.loads(path.read_text())
    keys = ["snapshot", "market_cut", "status", "historical_panel", "all_pairs", "unique_issuers",
            "evidence", "consensus", "verified_replay", "replication", "recomputed_score_rows",
            "locked_rows", "cross_study_forecast_matches", "unscored_stock_windows"]
    (HERE/"programme_receipt.json").write_text(json.dumps({k:rec[k] for k in keys}, indent=2)+"\n")

def archived():
    snapshot = get("presentation")
    assert len(snapshot)==715
    for models, n, expected in [
        (PRIMARY,68,[8.899,8.694,8.933,8.915,8.954]),
        (SHORT,75,[6.236,6.332,6.427,6.350,6.195])]:
        errors=[]
        comparable=None
        for model in models:
            rows=[r for r in snapshot if r["model"]==model]
            cases={r["case"]:r["actual"] for r in rows}
            assert len(cases)==len(rows)==n and len({r["ticker"] for r in rows})==25
            assert all(r["latest_outcome"] < r["filed"] for r in rows)
            if comparable is None: comparable=cases
            assert cases==comparable
            errors.append(100*mean(abs(float(r["actual"])-float(r["prediction"])) for r in rows))
        assert [round(x,3) for x in errors]==expected,errors
        print("PASS November", n, "cases", [round(x,3) for x in errors])
    assert round(100*(1-errors[-1]/errors[1]),2)==2.16

def decisions():
    registry=get("register")
    assert len(registry)==186 and len({r["ticker"] for r in registry})==87
    assert Counter(r["cohort"] for r in registry)=={"Dow":119,"FY26":10,"Feb":30,"Offcycle":27}
    assert [sum(int(r[k]) for r in registry) for k in ("scored_21","scored_63")]==[114,111]
    assert len(get("forward"))==9
    for mode, counts in [("slots_and_words",[12,9,9]), ("slots_only",[15,11,15])]:
        trial={r["method"]:r for r in get("queue") if r["mode"]==mode and
               r["judgment"]=="label" and r["capacity_pct"]=="40"}
        assert [int(trial[m]["yes"]) for m in ["score","price","volume_rank"]]==counts
        assert all(r["selected"]=="20" for r in trial.values())
        if mode=="slots_and_words":
            assert all(int(r["words_used"])<=int(r["word_cap"])==439490 for r in trial.values())
    print("PASS 186 records, 87 issuers, 9 unscored windows, both reading comparisons.")

def recompute():
    votes=get("votes")
    active={v["case"] for v in votes if v["lead"]==v["alpha"]==v["beta"]}
    rows=[r for r in get("inputs") if r["cohort"]!="Dow" and r["task"]=="down"]
    assert {v["case"] for v in votes}=={r["case"] for r in rows}
    assert len(rows)==len(votes)==55 and len(active)==26
    assert all(r["filed"]<r["asof"]<r["start"]<r["end"]<="2026-12-11" for r in rows)
    # Calculate from price and unrestricted columns only. No use of derived predictions.csv.
    for ref,adj,expected in [("rolling","old_rolling_events",[10.419,10.695,10.598,10.399]),
        ("published_price","old_events",[8.967,8.996,8.874,8.828])]:
        errors=[]
        for r in rows:
            y,b,a=[float(r[k]) for k in ("actual",ref,adj)]
            u=r["case"] in active
            bounded=min(1.1*b,max(.9*b,a))
            errors.append([100*abs(y-x) for x in (b,a,a if u else b,bounded if u else b)])
        out=[mean(v) for v in zip(*errors)]
        assert [round(x,3) for x in out]==expected,out
        print("PASS",ref,"price, unconditional, unanimous, bounded",expected)
    assert round(100*(1-out[-1]/out[0]),2)==1.55
    assert [sum(f(r[0],r[-1]) for r in errors) for f in (float.__gt__,float.__lt__,float.__eq__)]==[15,11,29]
    for key,n,expected in [("Dow",10,7.039),("FY26",7,4.218)]:
        vals=[abs(float(r["selective"])-float(r["actual"])) for r in get("earlier") if r["sample"]==key]
        assert len(vals)==n and round(100*mean(vals),3)==expected
    print("PASS 15 improvements, 11 deteriorations and 29 unchanged. Early comparisons kept separate.")

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--refresh",action="store_true",help="Private project only. Import dated inputs.")
    if parser.parse_args().refresh: extract()
    archived()
    decisions()
    recompute()

