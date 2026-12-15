"""Portable 10-K forecast and screening replay. Python 3.10+, standard library."""
import argparse, csv, math, random
from collections import Counter, defaultdict
from pathlib import Path
from statistics import fmean as avg
from bisect import bisect_left,bisect_right

MODELS=("A","B","C","Label","D")
TASKS=(("22_63","level","end_main"),("1_21","excess","end_short"))
RULES=("Q","Blend","Year","Robust")

def read(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))

def save(path,rows):
    with path.open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def require(ok,detail):
    if not ok: raise ValueError(detail)

def inputs(path):
    records=read(path)
    require(len({r["case"] for r in records})==len(records),"duplicate case")
    for row in records:
        require(row["filed"]<row["end_short"]<row["end_main"],row["case"]+" dates")
        for k,v in row.items():
            if k in ("case","filed","ticker","end_short","end_main","label") or v=="": continue
            row[k]=float(v)
            require(math.isfinite(row[k]),row["case"]+" non-finite "+k)
        if row["eligible"]:
            require(row["label"] in ("yes","no") and row["event"]==int(row["label"]=="yes")
                    and row["financial_anchor"] in (0,1) and row["financial_anchor"]<=row["event"]
                    and row["content_order"]!="",row["case"]+" features")
    return records

def rank(value, ordered):
    return (bisect_left(ordered,value)+bisect_right(ordered,value))/(2*len(ordered))

def centered(train,now,field,as_rank=False):
    xs=[x[field] for x in train]
    val=now[field]
    if as_rank:
        order=sorted(xs)
        xs=[rank(x,order) for x in xs]
        val=rank(val,order)
    mu=avg(xs)
    return [x-mu for x in xs],val-mu

def dot(x,y):
    return math.fsum(a*b for a,b in zip(x,y))

def diag(xs):
    s=dot(xs,xs)
    return s+20*max(.02,s/len(xs))

def predict(train,now,target,rule):
    """Centered rank slope, then scalar residual ridge equations for C, Label, D."""
    def shift(r):return 0. if rule=="Q" else r[target+"_"+rule]
    def ref(r):return r["base"] if target=="level" else 0.
    y=[r[target]-ref(r)-shift(r) for r in train]
    x,t=centered(train,now,"novelty",True)
    slope=dot(x,y)/dot(x,x) if dot(x,x)>1e-12 else 0.
    res=[v-slope*w for v,w in zip(y,x)]
    e,et=centered(train,now,"event")
    f,ft=centered(train,now,"financial_anchor")
    c,ct=centered(train,now,"content_order",True)
    a,b,d=diag(e),dot(e,f),diag(f)
    u,v=dot(res,e),dot(res,f)
    adjust=((d*u-b*v)*et+(a*v-b*u)*ft)/(a*d-b*b)
    A=ref(now)+shift(now)+(avg(y) if target=="excess" else 0.)
    B=A+slope*t
    forecasts=dict(A=A,B=B,C=B+ct*dot(c,res)/diag(c),Label=B+et*u/a,D=B+adjust)
    return {k:max(0.,v) if target=="level" else v for k,v in forecasts.items()}

def forecast(records):
    pool=[r for r in records if r["eligible"]]
    out=[]
    for window,target,end in TASKS:
        for r in pool:
            train=[q for q in pool if q[end]<r["filed"]]
            if len(train)<8 or len({q["event"] for q in train})<2: continue
            require(not r["fallback"],r["case"]+" lacks full price history")
            for rule in RULES:
                values=predict(train,r,target,rule)
                out.append(dict(case=r["case"],ticker=r["ticker"],filed=r["filed"],window=window,
                                target=target,rule=rule,n_training=len(train),latest_outcome=max(q[end] for q in train),
                                actual=r[target],reference=r["base"] if target=="level" else 0.,**values))
    return out

def quantile(seq,p):
    x=sorted(seq);u=p*(len(x)-1);i=int(u)
    return x[i]+(u-i)*(x[min(len(x)-1,i+1)]-x[i])

def paired(rows,model,control):
    by=defaultdict(list)
    for r in rows:
        by[r["ticker"]].append(100*(abs(r[model]-r["actual"])-abs(r[control]-r["actual"])))
    group=[(sum(by[t]),len(by[t])) for t in sorted(by)]
    rng=random.Random(11232026)
    sims=[]
    for _ in range(2000):
        draw=rng.choices(group,k=len(group))
        sims.append(sum(a for a,n in draw)/sum(n for a,n in draw))
    diffs=[d for ds in by.values() for d in ds]
    return dict(model=model,control=control,delta_mae_pp=avg(diffs),lo95=quantile(sims,.025),
                hi95=quantile(sims,.975),case_wins=sum(d<-1e-10 for d in diffs),
                issuer_wins=sum(avg(g)<-1e-10 for g in by.values()))

def score(out):
    scores=[]; contrasts=[]
    for window,target,_ in TASKS:
        for rule in RULES:
            group=[r for r in out if r["window"]==window and r["rule"]==rule]
            meta=dict(window=window,target=target,rule=rule,n=len(group),issuers=len(set(r["ticker"] for r in group)))
            require(len(group)==len({r["case"] for r in group}),"duplicate forecast")
            den=avg((r["reference"]-r["actual"])**2 for r in group)
            for model in MODELS:
                err=[r[model]-r["actual"] for r in group]
                mse=avg(v*v for v in err)
                scores.append(dict(**meta,model=model,mae_pp=avg(map(abs,err))*100,
                                   rmse_pp=math.sqrt(mse)*100,r2=1-mse/den))
            for model,base in [("B","A"),("C","B"),("D","B"),("D","A"),("D","Label")]:
                contrasts.append(dict(**meta,**paired(group,model,base)))
    return scores,contrasts

def rank_queue(sample):
    rows=[]
    for x in sample:
        prior=[r for r in sample if r["filed"]<x["filed"]]
        def signal(src):
            return .5*sum(rank(x[k],sorted(r[k] for r in src)) for k in ("t","realized_w"))
        rows.append(dict(case=x["case"],ticker=x["ticker"],filed=x["filed"],label=x["label"],
                    text=signal(sample),price=x["base"],n_prior=len(prior),
                    past=signal(prior) if len(prior)>=8 else ""))
    return rows

def auc(rows,key):
    yes=[r[key] for r in rows if r["label"]=="yes"]
    no=sorted(r[key] for r in rows if r["label"]=="no")
    return avg(rank(v,no) for v in yes) if yes and no else None

def auc_difference(rows,key):
    groups=defaultdict(list)
    for r in rows: groups[r["ticker"]].append(r)
    units=sorted(groups); gen=random.Random(20261122)
    diffs=[]
    for _ in range(3000):
        draw=[r for t in gen.choices(units,k=len(units)) for r in groups[t]]
        a=auc(draw,key);b=auc(draw,"price")
        if a is not None and b is not None:diffs.append(a-b)
    return dict(n_draws=len(diffs),auc_text_minus_price=auc(rows,key)-auc(rows,"price"),
                lo95=quantile(diffs,.025),hi95=quantile(diffs,.975))

def screening(sample):
    definite=rank_queue([r for r in sample if r["label"]!="review"])
    all_rows=rank_queue(sample)
    prior=[r for r in definite if r["past"]!=""]
    sets=[("binary",definite,"text"),("past_ranks",prior,"past"),("all_including_review",all_rows,"text")]
    # At each year-end, rank available filings using prior-only scores. Retain abstentions.
    for year in ("2023","2024","2025"):
        batch=[r for r in all_rows if r["filed"][:4]==year]
        require(all(r["past"]!="" for r in batch),"prior ranks unavailable")
        sets.append(("year_"+year,batch,"past"))
    metrics=[];ranks=[];uncertainty=[]
    for name,group,key in sets:
        if name in ("binary","past_ranks"):
            uncertainty.append(dict(sample=name,**auc_difference(group,key)))
        for method,field in [("text",key),("price","price")]:
            s=sorted(group,key=lambda r:(-r[field],r["case"]))
            for i,r in enumerate(s,1):
                ranks.append(dict(sample=name,method=method,position=i,case=r["case"],filed=r["filed"],
                                 label=r["label"],score=r[field],prior_filings=r["n_prior"]))
            for k in ([5] if name.startswith("year_") else [10,20,30]):
                c=Counter(r["label"] for r in s[:k])
                metrics.append(dict(sample=name,n=len(group),issuers=len(set(r["ticker"] for r in group)),
                     method=method,review_slots=k,yes=c["yes"],no=c["no"],undecided=c["review"],
                     n_yes_total=sum(r["label"]=="yes" for r in group),yes_per_slot=c["yes"]/k,
                     precision_binary=c["yes"]/k if group in (definite,prior) else "",
                     auc_binary=auc(group,field) if group in (definite,prior) else "",
                     tie_at_cutoff=int(s[k-1][field]==s[k][field])))
    return metrics,ranks,uncertainty

def coverage(flow,pred):
    main={r["case"] for r in pred if r["window"]=="22_63"}
    short={r["case"] for r in pred if r["window"]=="1_21"}
    out=[]
    for ticker in sorted({r["ticker"] for r in flow}):
        ss=[r for r in flow if r["ticker"]==ticker]
        ids=[x["case"] for x in ss]
        out.append(dict(ticker=ticker,registered=len(ss),old_eligible=sum(x["original_filter"]=="eligible" for x in ss),
                        expanded_eligible=sum(x["expanded_filter"]=="eligible" for x in ss),
                        review=sum(x["expanded_filter"]=="review" for x in ss),
                        gap=sum(x["expanded_filter"]=="gap" for x in ss),
                        scored_22_63=sum(k in main for k in ids),scored_1_21=sum(k in short for k in ids)))
    return out

def run(data,dest):
    records=inputs(data/"panel.csv")
    preds=forecast(records)
    scores,diffs=score(preds)
    metrics,ranks,uncertainty=screening(records)
    flow=read(data/"flow.csv")
    coverage_rows=coverage(flow,preds)
    require(all(r["scored_22_63"] and r["scored_1_21"] for r in coverage_rows),"missing issuer")
    require(all(r["latest_outcome"]<r["filed"] for r in preds),"future training outcome")
    dest.mkdir(parents=True,exist_ok=False)
    for name,group in [("predictions",preds),("scores",scores),("paired",diffs),("screening",metrics),
                       ("screening_ranks",ranks),("screening_intervals",uncertainty),("coverage",coverage_rows)]:
        save(dest/(name+".csv"),group)
    print(len(coverage_rows),"issuers,",len(preds)*len(MODELS),"forecasts,",len(scores),"scores")
    for s in scores:
        if (s["window"],s["rule"]) in (("22_63","Q"),("22_63","Blend"),("1_21","Robust")):
            print(s["window"],s["rule"],s["model"],s["n"],"MAE %.4f R2 %.4f"%(s["mae_pp"],s["r2"]))
    for s in metrics:
        if s["review_slots"]==20: print(s["sample"],s["method"],s["yes"],"positives,",s["undecided"],"undecided")

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data",type=Path,default=Path(__file__).resolve().parents[1]/"data")
    parser.add_argument("--out",type=Path,required=True,help="A new directory")
    args=parser.parse_args()
    run(args.data,args.out)
