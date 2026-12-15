"""Inspect the seven-day dispatch log and solve a hindsight upper bound.

This diagnostic deliberately sees the outcomes. It must not be used as an
arrival-time forecaster. It requires cumulative (not daily) allowances, one
slot per pair and a common value of one for each positive. No outside inputs.
"""
from datetime import date
from itertools import combinations
from collections import Counter
from math import comb
from application_checks import read, replay


def budget(rows,t):
    arrivals=[r for r in rows if r["filed"]<=t]
    return (2*len(arrivals)+2)//5, 2*sum(int(r["words"]) for r in arrivals)//5


def dates(row,calendar,age):
    return [t for t in calendar if 0 <=
            (date.fromisoformat(t)-date.fromisoformat(row["filed"])).days <= age]


def perfect(rows,age=7,enumerate_subsets=False):
    """Delay each known positive to its last admissible dispatch date.

    Doing so can only decrease the number and cost of reviews charged at
    earlier deadlines. State k is the least total words for k jobs that
    respect every allowance up to and including the last processed job.
    """
    calendar=sorted({r["filed"] for r in rows})
    limits={t:budget(rows,t) for t in calendar}
    possible=sorted((max(dates(r,calendar,age)),int(r["words"]),r["case"])
                    for r in rows if r["label"]=="yes")
    best={0:0}
    for t,words,_ in possible:
        slots,allowance=limits[t]
        for k,spent in sorted(best.items(),reverse=True):
            if k+1<=slots and spent+words<=allowance:
                best[k+1]=min(best.get(k+1,float("inf")),spent+words)
    optimum=max(best)
    if enumerate_subsets:
        # Independent check. Test cumulative costs directly for every subset
        # of size at least optimum against every relevant dispatch deadline.
        def permissible(chosen):
            for t in {x[0] for x in chosen}:
                due=[w for deadline,w,_ in chosen if deadline<=t]
                if len(due)>limits[t][0] or sum(due)>limits[t][1]:
                    return False
            return True

        for n in range(len(possible),optimum-1,-1):
            feasible=[s for s in combinations(possible,n) if permissible(s)]
            print(n, "jobs:",len(feasible),"feasible out of",comb(len(possible),n))
            if n>optimum:
                assert not feasible
            else:
                assert min(sum(w for _,w,_ in s) for s in feasible)==best[n]
                print("Optimal subsets containing Apple:",
                      sum(any(c=="AAPL-2024-2025" for _,_,c in s) for s in feasible))
    return optimum,best[optimum]


def diagnose():
    rows=read("arrivals")
    calendar=sorted({r["filed"] for r in rows})
    registry={r["case"]:r for r in read("register")}
    costs={r["case"]:int(r["words"]) for r in rows}
    answers={r["case"]:r["label"] for r in rows}
    positive={k for k in costs if answers[k]=="yes"}
    assert len(positive)==20 and sum(costs[c] for c in positive)==545849
    active=[{k:v for k,v in r.items() if k!="label"} for r in rows]
    print("All positive cases by stage:",Counter(registry[c]["stage"] for c in positive))
    for method in ("volume_rank","price","score"):
        chosen,spent=replay(active,method,7)
        assert all(registry[c]["label"]==answers[c] for c in chosen)
        print(method,len(chosen),spent,Counter(registry[c]["stage"] for c in positive & chosen.keys()))
    blocked=[]
    for r in rows:
        key=r["case"]
        if key in chosen or key not in positive:
            continue
        usable=False
        for t in dates(r,calendar,7):
            first=[c for c,d in chosen.items() if d<t]
            slots,allowance=budget(rows,t)
            left=allowance-sum(costs[c] for c in first)
            if slots>len(first) and left>=costs[key]:
                usable=True
            if key=="AAPL-2024-2025":
                print(t,"slots left",slots-len(first),"words left",left,"shortfall",costs[key]-left)
        if not usable:
            blocked.append(key)
    assert len(blocked)==4 and "AAPL-2024-2025" in blocked
    print("Never affordable given prior assignments:",*blocked)
    for age in (0,2,7,14):
        k,cost=perfect(rows,age,age==7)
        if age==7:
            assert (k,cost)==(16,387020)
        print("Hindsight only:",age,"days",k,"positives",cost,"minimum words")
    print("PASS dispatch feasibility and exact hindsight comparison.")


if __name__=="__main__":
    diagnose()

