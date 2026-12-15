"""Trace the reported phase comparisons from the archived records, without a network or AI call."""
from pathlib import Path
from statistics import mean
from math import isclose
from collections import Counter
import csv
root = Path(__file__).resolve().parent

def rows(stem):
    with (root / (stem + ".csv")).open(encoding="utf-8-sig", newline="") as src:
        return list(csv.DictReader(src))

def near(x, y, tol=1e-10):
    assert isclose(x, y, rel_tol=0, abs_tol=tol), (x, y)

def indexed(items):
    items = list(items)
    obj = {a["case"]: a for a in items}
    assert len(items) == len(obj)
    return obj

case = "AAPL-2024-2025"
pilot = rows("pilot")
assert Counter(p["decision"] for p in pilot) == {"no": 12, "review": 2}
assert all(p["prior_found"] == p["later_found"] == "1" for p in pilot)
print("Microsoft pilot, archived checks only:", len(pilot), "candidates and", len(pilot)*2, "verified passages")
passages = rows("../evidence/apple_passages")
tags = [(p["issue"], p["decision_or_state"]) for p in passages if p["item"] == "1A"]
assert len(tags)==4 and all(sum(s in issue and tag == label for issue, tag in tags)==2
                            for s,label in [("commission","yes"), ("tariffs","review")])
all_rows = indexed(rows("register"))
assert (all_rows[case]["label"],all_rows[case]["stage"],all_rows[case]["cash_amount"]) == ("yes","1","0")
features = indexed(rows("screen_features"))
assert len(features) == 119
arrivals = indexed(rows("arrivals"))
assert len(arrivals)==49
names = "assertions consequence money conditional_link top mass density changed".split()
def rank(item, col, past):
    x = float(item[col])
    return mean((float(v[col]) < x) + 0.5*(float(v[col]) == x) for v in past)

for key, arrival in arrivals.items():
    record = features[key]
    assert arrival["filed"] == all_rows[key]["filed"]
    past = [v for k,v in features.items() if all_rows[k]["filed"] < arrival["filed"]]
    rk = [rank(record,col,past) for col in names]
    left, right = mean(rk[:4]), mean(rk[4:7])
    near((left+right)/2,float(arrival["score"]))
    near(rk[7],float(arrival["volume_rank"]))
    near(float(record["density"]),float(record["mass"])/int(record["sentences"]))
    if key == case:
        assert len(past)==97 and arrival["words"]=="19697"
        assert record["sentences"]=="318" and record["changed"]=="134"
        print("Apple past pairs",len(past), "ranks", [round(x,6) for x in rk])
        print("Components", left, right, "combined", (left+right)/2)
selected = {x["case"] for x in rows("allocation") if x["mode"]=="slots_and_words" and x["method"]=="score"}
assert case not in selected and len(selected)==20
assert sum(arrivals[k]["label"]=="yes" for k in selected)==12
print("49/49 historical scores and change-count ranks agree. The queue misses Apple.")
inputs = indexed(x for x in rows("inputs") if x["task"]=="down" and x["case"] in arrivals)
assert set(inputs)==set(arrivals)
methods = ["rolling","old_rolling_events","published_price","old_events"]
def errors(row):
    return [100*abs(float(row[k])-float(row["actual"])) for k in methods]
pair = inputs[case]
assert (pair["filed"],pair["asof"],pair["start"],pair["end"])==("2025-10-31","2025-12-02","2025-12-03","2026-02-03")
print("Apple actual and estimates, pp", [round(100*float(pair[k]),6) for k in ["actual"]+methods])
print("Absolute errors", [round(x,6) for x in errors(pair)])
err = [errors(row) for row in inputs.values()]
avg = [mean(values) for values in zip(*err)]
print("49 pair MAEs", [round(x,6) for x in avg])
for calc, reported in zip(avg,[9.032,9.353,8.392,8.580]):
    near(calc,reported,0.000501)
def direction(delta):
    return "tie" if abs(delta)<1e-9 else ("better" if delta<0 else "worse")
groups=Counter((direction(b-a),direction(d-c)) for a,b,c,d in err)
print("Joint change in absolute error, rolling then regression",dict(groups))
for idx in (0,2):
    diff=[row[idx+1]-row[idx] for row in err]
    print(methods[idx], "improvements", sum(x<0 for x in diff), "total pp saved", -sum(min(0,x) for x in diff),
          "total pp lost",sum(max(0,x) for x in diff))

assert groups == {("better","better"):18, ("worse","worse"):19,
                  ("better","worse"):3, ("worse","better"):9}
assert sum(float(item["money"])==0 and all_rows[k]["filed"]<arrivals[case]["filed"]
           for k,item in features.items())==60

# Retrospective policy replay, no refitting. Change a forecast only on a prior assignment.
from datetime import date
assignments = [r for r in rows("allocation") if r["mode"]=="slots_and_words"]
assert len(assignments)==7*20
lags=[]
for a in assignments:
    r=inputs[a["case"]]
    assert a["filed"]==r["filed"]==arrivals[a["case"]]["filed"]
    assert a["label"]==all_rows[a["case"]]["label"]
    assert a["filed"]<=a["assigned"]<r["asof"]<r["start"]
    lags.append((date.fromisoformat(r["asof"])-date.fromisoformat(a["assigned"])).days)
assert min(lags)==22
policies={"none":(0,9.032,8.392), "all":(20,9.353,8.580), "fifo":(8,9.259,8.540),
          "longest":(7,9.318,8.530), "shortest":(7,9.122,8.442), "original":(10,9.262,8.582),
          "volume_rank":(9,9.074,8.473), "price":(9,9.311,8.668), "score":(12,9.406,8.616)}
assert set(r["method"] for r in assignments)==set(policies)-{"none","all"}
for policy,reported in policies.items():
    use = {a["case"] for a in assignments if a["method"]==policy}
    if policy=="all":
        use=set(inputs)
    if policy not in ("all","none"):
        assert len(use)==20
    hits=sum(all_rows[k]["label"]=="yes" for k in use)
    assert hits==reported[0]
    results=[]
    for j in (0,2):
        mae=mean(errors(r)[j+int(k in use)] for k,r in inputs.items())
        delta=sum(errors(inputs[k])[j+1]-errors(inputs[k])[j] for k in use)
        near(mae,avg[j]+delta/49)
        near(mae,reported[1+j//2],.000501)
        wins=sum(errors(inputs[k])[j+1]<errors(inputs[k])[j] for k in use)
        if policy=="score":
            assert wins==(7 if j==0 else 10)
        results.append((round(mae,6),wins))
    print(policy,"selected",len(use),"hits",hits,"(MAE, wins)",results)
print("Joint review and forecast replay passed for 7 constrained policies and 2 controls.")
