"""Operational illustrations. Descriptive replays on existing samples only.

Run with Python 3.10+ and the local CSV extracts. No network or third party
modules are needed. Neither the age limits nor the alert levels tune a model.
"""
from pathlib import Path
from datetime import date
from collections import Counter
import csv
from math import isclose
from statistics import mean

ROOT = Path(__file__).resolve().parent


def read(name):
    with (ROOT / (name + ".csv")).open(encoding="utf-8-sig", newline="") as src:
        return list(csv.DictReader(src))


def replay(items, key, expiry):
    """Select on arrival dates with no access to the label. Return dates by ID."""
    selected = {}
    cost = 0
    for now in sorted({r["filed"] for r in items}):
        arrived = [r for r in items if r["filed"] <= now]
        slots = (2 * len(arrived) + 2) // 5
        budget = 2 * sum(int(r["words"]) for r in arrived) // 5
        pending = [r for r in arrived if r["case"] not in selected and
                   (date.fromisoformat(now) - date.fromisoformat(r["filed"])).days <= expiry]
        for r in sorted(pending, key=lambda x: (-float(x[key]), x["filed"], x["case"])):
            if len(selected) == slots:
                break
            if cost + int(r["words"]) <= budget:
                cost += int(r["words"])
                selected[r["case"]] = now
        assert cost <= budget and len(selected) <= slots
    return selected, cost


def delay_test():
    rows = read("arrivals")
    assert len({r["case"] for r in rows}) == len(rows) == 49
    answers = {r["case"]: r["label"] for r in rows}
    items = [{k: v for k, v in row.items() if k != "label"} for row in rows]
    filed = {r["case"]: date.fromisoformat(r["filed"]) for r in rows}
    baseline = read("allocation")
    results = []
    for expiry in [0, 1, 2, 3, 5, 7, 10, 14]:
        for key in ["score", "volume_rank", "price"]:
            selected, cost = replay(items, key, expiry)
            if expiry == 7:
                saved = {r["case"]:r["assigned"] for r in baseline
                         if r["method"] == key and r["mode"] == "slots_and_words"}
                assert selected == saved
            delays = [ (date.fromisoformat(s) - filed[c]).days
                        for c, s in selected.items() if answers[c] == "yes" ]
            results.append((expiry, key, len(selected), cost, len(delays),
                            delays.count(0), sum(d <= 2 for d in delays)))
    return results


def forecasts():
    samples = [r for r in read("predictions") if r["target"] == "down"
               and r["method"] == "regression"]
    assert len({r["case"] for r in samples}) == len(samples) == 55
    assert all(r["latest"] < r["asof"] for r in samples)
    for k, goal in (("price", 8.967), ("cap", 8.828)):
        mae = mean(100 * abs(float(r["actual"]) - float(r[k])) for r in samples)
        assert abs(mae - goal) < .000501
    for r in samples:
        assert abs(float(r["cap"]) - float(r["price"])) <= .1 * float(r["price"]) + 1e-10
        if r["group"] == "split":
            assert isclose(float(r["cap"]),float(r["price"]))
    return samples


def thresholds():
    samples = forecasts()
    totals = []
    changed = []
    for level in range(10,36,5):
        counts = Counter()
        for r in samples:
            y,b,c = (float(r[k]) >= level / 100 for k in ("actual","price","cap"))
            counts["high"] += y
            for k, f in (("price", b), ("cap", c)):
                counts[k+"FP"] += f and not y
                counts[k+"FN"] += y and not f
                counts[k+"TP"] += f and y
            if b != c:
                counts["switch"] += 1
                counts["fixed"] += c == y
                changed.append((level, r["case"], r["asof"],
                                *(round(100*float(r[k]),4) for k in ("price","cap","actual")),
                                "corrected" if c == y else "introduced"))
        c = counts
        assert c["high"] == c["priceTP"] + c["priceFN"] == c["capTP"] + c["capFN"]
        assert c["switch"] - 2*c["fixed"] == (c["capFP"]+c["capFN"]-c["priceFP"]-c["priceFN"])
        totals.append((level, c["high"], c["priceFP"], c["priceFN"], c["capFP"],
                       c["capFN"], c["switch"], c["fixed"]))
    return totals, changed


def policies():
    """Error counts at every level under three policies and four price models."""
    for method in ("regression","rolling","market","median"):
        samples = [r for r in read("predictions") if r["target"] == "down"
                   and r["method"] == method]
        assert len(samples)==55
        for level in range(10,36,5):
            nwrong = [0,0,0]
            diffs = []
            for r in samples:
                b,y,c,f = (100*float(r[k]) for k in ("price","actual","cap","full"))
                always = min(1.1*b,max(.9*b,f))
                assert isclose(c,b if r["group"]=="split" else always)
                for i,fc in enumerate([b,always,c]):
                    nwrong[i]+=int((fc >= level) != (y >= level))
                if (always >= level) != (c >= level):
                    diffs.append((r["case"],*(round(x,4) for x in (b,always,c,y))))
            yield (method,level,*nwrong,diffs)


def operating_bridge():
    from statement_inputs import apple,home_depot
    (s0,s1),_,(c0,c1),_,_=home_depot()
    expense = 100*(c1-c0)/s1
    sales = 100*c0*(1/s1-1/s0)
    assert isclose(expense+sales,100*(c1/s1-c0/s0))
    inputs=apple()
    product, combined = inputs[0][1]*.001, inputs[4][1]*.001
    assert isclose(combined-product, inputs[1][1]*.001)
    return expense, sales, 100*sales/(sales+expense), (c1-c0*s1/s0), product, combined, combined-product


if __name__ == "__main__":
    print("Maximum days, ranking, assigned, words, hits, hits on arrival, hits by day two")
    for result in delay_test():
        print(*result)
    print("Level, actual high, price FP/FN, capped FP/FN, switches, corrections")
    summary, switches = thresholds()
    for result in summary + switches:
        print(*result)
    print("Model, level, errors (prices / cap all / cap on agreement), changes due to agreement")
    for result in policies():
        print(*result)
    print("SG&A expense and sales terms (pp), sales term share (%), gap ($m), Apple Products, total and difference ($m)")
    print(*operating_bridge())

