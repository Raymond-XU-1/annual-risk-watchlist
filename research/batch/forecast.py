"""Evaluate date-ordered forecasts after verified agent decisions are available."""
from statistics import mean


def compare(panel, sessions, drop_ambiguous=False):
    rows = sorted((r for r in panel if r["agent_status"]=="anchors_checked" and
                   r["price_status"]=="complete"), key=lambda r:r["filed"])
    eligible = []
    forecasts = []
    skipped = []
    for r in rows:
        if drop_ambiguous and not int(r["yes"]) and int(r["review"]):
            skipped.append((r["case"],"unresolved zero"))
            continue
        current = dict(case=r["case"],filed=r["filed"],flag=int(int(r["yes"])>0),
                       base=float(r["trailing_63"]),target=float(r["future_22_63"]))
        following = [d for d in sessions if d > r["filed"]][:63]
        if len(following) != 63:
            raise ValueError(f"Missing outcome maturity for {r['case']}")
        current['matured'] = following[-1]
        train = [s for s in eligible if s['matured'] < r['filed']]
        group = [s for s in train if s['flag'] == current['flag']]
        if set(s['flag'] for s in train) == {0,1}:
            base = current['base']
            forecasts.append(dict(case=r["case"],filed=r["filed"],signal=current["flag"],
                                  training_cases=len(train),training_group=len(group),
                                  actual=current['target'],persistence=base,
                                  price_only=max(0,base+mean(s['target']-s['base'] for s in train)),
                                  price_and_text=max(0,base+mean(s['target']-s['base'] for s in group))))
        else:
            skipped.append((r["case"],"prior matured training set lacks both signal classes"))
        eligible.append(current)
    return forecasts,skipped
