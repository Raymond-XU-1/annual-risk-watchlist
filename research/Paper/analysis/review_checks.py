"""Independent arithmetic checks of reported tables. Use only the standard library."""
from pathlib import Path
from statistics import mean
from math import isclose
from collections import Counter
import csv

HERE = Path(__file__).resolve().parent

def read(name):
    with (HERE / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))

def close(x, y, tol=1e-10):
    if not isclose(x, y, abs_tol=tol, rel_tol=0.0):
        raise ValueError(f"{x} does not match {y}")

def bridge():
    # Apple FY2025 Form 10-K, Items 7 and 8. USD millions.
    from statement_inputs import apple, home_depot, ROOT
    product, service, gross_p, gross_s, sales, gross, income = [list(row) for row in apple()]
    if [a+b for a,b in zip(product,service)] != sales or [a+b for a,b in zip(gross_p,gross_s)] != gross:
        raise ValueError("Apple does not reconcile")
    def ratio(a,b):
        return [v/w for v,w in zip(a,b)]
    def delta(x):
        return (x[1]-x[0])*100
    p, s, w = ratio(gross_p, product), ratio(gross_s, service), ratio(service, sales)
    tot = ratio(gross, sales)
    for x in [p, s, w, tot, ratio(income, sales)]:
        print("Apple FY24 FY25, change (pp)", *(f"{v*100:.6f}" for v in x), f"{delta(x):+.6f}")
    effects = [(1-mean(w))*delta(p), mean(w)*delta(s), (mean(s)-mean(p))*delta(w)]
    close(sum(effects), delta(tot))
    print("Products, Services, mix, sum (pp)", *(f"{v:+.7f}" for v in effects+[sum(effects)]))
    # Home Depot FY2023 Form 10-K, Item 8, in USD millions.
    sales, *rows = home_depot()
    for g,a,d,i in zip(*rows):
        close(g-a-d,i)
    g,a,d,i = [delta(ratio(r,sales)) for r in rows]
    close(g-a-d,i)
    print("HD gross, SG&A, D&A, operating (pp)", *(f"{x:+.6f}" for x in [g,-a,-d,i]))
    with (ROOT/'post_presentation/forecast_transfer/inputs/prices/CAR.csv').open() as f:
        levels = {r['date']:round(float(r['adjusted_close']),2) for r in csv.DictReader(f)}
    print("CAR close return (%)",round(100*(levels['2026-04-23']/levels['2026-04-22']-1),6))

def selection_overlap():
    records = [r for r in read("allocation.csv") if r["mode"]=="slots_and_words"]
    def positive(method):
        return {r["case"] for r in records if r["method"]==method and r["label"]=="yes"}
    proposed = positive("score")
    for mode in ("price","volume_rank"):
        alt = positive(mode)
        counts = len(alt & proposed),len(proposed - alt),len(alt - proposed)
        if counts!=(6,6,3):
            raise ValueError(f"{mode} membership mismatch")
        print(mode,"common, disclosure only, comparator only",*counts)

def votes_forecasts():
    rows = [r for r in read("inputs.csv") if r["cohort"] in ("Feb","Offcycle") and r["task"]=="down"]
    votes = {r["case"]: (r["lead"],r["alpha"],r["beta"]) for r in read("votes.csv")}
    if len({r["case"] for r in rows}) != 55 or len(rows) != 55:
        raise ValueError("Expected 55 unique issuers")
    keys = [votes[r["case"]] for r in rows]
    count = lambda i,j: sum(v[i]==v[j] for v in keys)
    hit = count(1,2)/len(keys)
    one,two = [Counter(v[i] for v in keys) for i in [1,2]]
    chance = sum(one[x]*two[x] for x in one)/len(keys)**2
    print("Readers match, initial vs A, vs B, expected, kappa",count(1,2),count(0,1),count(0,2),chance,(hit-chance)/(1-chance))
    close((hit-chance)/(1-chance),0.647,0.0005)
    losses = []
    for r,v in zip(rows,keys):
        clean = len(set(v))==1
        close(int(clean),int(r["unanimous"]))
        b,a,y = [float(r[k])*100 for k in ("published_price","old_events","actual")]
        c = min(1.1*b,max(0.9*b,a))
        losses.append((v[0] if clean else "split",r["cohort"],*[abs(y-f) for f in (b,a,c,a if clean else b,c if clean else b)]))
    totals = [mean(x) for x in list(zip(*losses))[2:]]
    print("Price, full, capped all, full unanimous, capped unanimous", *(round(x,6) for x in totals))
    for value,target in zip(totals,[8.967,8.996,8.898,8.874,8.828]):
        close(value,target,0.0005)
    print("Relative improvement (%)",100*(1-totals[-1]/totals[0]))
    print("Group N improved worsened price MAE final MAE contribution (pp/55) capped-all contribution")
    for group in ("yes","no","split","Feb","Offcycle","all"):
        rr = [z for z in losses if group in z[:2] or group=="all"]
        diff = [z[2]-z[-1] for z in rr]
        print(group, len(rr), sum(x>0 for x in diff),sum(x<0 for x in diff),
              *(round(x,6) for x in (mean(z[2] for z in rr),mean(z[-1] for z in rr),
                                       sum(diff)/55,sum(z[2]-z[4] for z in rr)/55)))
    family = read("family.csv")
    if len(family)!=36 or min(float(z["holm_36"]) for z in family)<0.05:
        raise ValueError("Check multiple comparisons")
    print("Holm family",len(family), "smallest adjusted p",min(float(z["holm_36"]) for z in family))
if __name__=="__main__":
    bridge()
    selection_overlap()
    votes_forecasts()
