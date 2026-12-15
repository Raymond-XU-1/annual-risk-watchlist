"""Compare the portable replay with the private archive, raw price windows and original NumPy code.
Requires the original project and NumPy. Pass a fresh output file path.
"""
import argparse,json,sys,math
from pathlib import Path
from collections import Counter
from statistics import mean
from replay import read,inputs,forecast,rank_queue,MODELS,TASKS,require
from prepare_panel import setup,load,digest,recalc

def verify(root,data):
    batch,order,exp,checks,signal=setup(root)
    import verify_metrics as std, screening_snapshot as screen
    orig=inputs(data/"control.csv")
    old=forecast(orig)
    lookup={(r["case"],r["window"],r["rule"]):r for r in old}
    prior=root/"post_presentation/results"
    old_csv=read(prior/"forecasts.csv")
    old_diff=[]
    for r in old_csv:
        q=lookup[r["case"],r["window"],r["rule"]]
        require(q["latest_outcome"]==r["latest_outcome"] and q["n_training"]==int(r["n_training"]),r["case"])
        old_diff.extend([abs(q[r["model"]]-float(r["prediction"])),abs(q["actual"]-float(r["actual"]))])
    require(len(old_csv)==len(old)*5==2860 and max(old_diff)<1e-10,"control replication")
    rec=inputs(data/"panel.csv")
    prices=checks.market.sessions_list()
    all_out=forecast(rec)
    values={(r["case"],r["window"],r["rule"]):r for r in all_out}
    sources={r["document"]:r for r in read(data/"sources.csv")}
    coverage={r["case"]:r for r in read(data/"flow.csv")}
    frozen={r["case"]:r for r in read(batch/"results/agent_evidence_20261123/features.csv")}
    source_raw=load(root/"batch/djia_universe.json")
    repair={r["document"]:r for r in load(root/"batch/hold_closure_20261119/recovery_manifest.json")}
    docs={}
    for k,s in sources.items():
        file=root/s["file"]
        require(digest(file)==s["text_sha256"],k+" text")
        raw=Path(repair[k]["raw_path"]) if k in repair else root/"batch/local_djia_raw"/(k+".htm")
        if not raw.is_file(): raw=Path(source_raw[k]["provenance"].replace("_Item1A_full.txt","_10K.htm"))
        require(digest(raw)==s["html_sha256"],k+" primary filing")
        text=file.read_text(encoding="utf-8-sig")
        docs[k]=dict(text=text,raw=raw,words=Counter(order.WORDS.findall(text.lower())))
    gaps=[];signal_diff=[];extra={}
    for r in rec:
        k=r["case"];t,y1,y2=k.split("-");a,b=docs[t+"-"+y1],docs[t+"-"+y2]
        stock,s1,s2,ds=std.windows(t,r["filed"],prices)
        spy,m1,_,dm=std.windows("SPY",r["filed"],prices)
        dx=0. if ds is None or dm is None else ds-dm
        gaps.extend([abs(stock-r["base"]),abs(s2-r["level"]),abs(s1-stock-m1+spy-r["excess"]),abs(dx-r["excess_Robust"])])
        sig=signal.pair_signal(a["text"],b["text"])
        signal_diff.extend([abs(float(sig[j])-r[j]) for j in ("t","realized_w")])
        if not r["eligible"]: continue
        if not int(coverage[k]["updated_heading_check"]):
            ordinal=float(frozen[k]["order"]);language=float(frozen[k]["language_share"])
        else:
            n,c,_,_=recalc(a,b,order,exp)
            _,_,ordinal,_=order.compare((a["words"],a["heads"]),(b["words"],b["heads"]))
            require(n>=4 and abs(c-r["content_order"])<1e-12,k+" headings")
            language=mean(bool(exp.TERMS.search(line)) for line in b["text"].splitlines() if len(order.WORDS.findall(line))>=8)
        extra[k]=dict(order=ordinal,language_share=language)
    require(max(gaps)<1e-10 and max(signal_diff)<1e-10,("inputs",max(gaps),max(signal_diff)))
    model_diff=[]
    for window,target,end in TASKS:
        for rule in checks.RULES:
            rows=[]
            for r in rec:
                if not r["eligible"]:continue
                base=r["base"] if target=="level" else 0.
                shift=r[target+"_"+rule] if rule!="Q" else 0.
                rows.append(dict(r,**extra[r["case"]],start=base+shift,residual=r[target]-base-shift))
            for r in rows:
                train=[q for q in rows if q[end]<r["filed"]]
                if len(train)<8 or len({q["event"] for q in train})!=2:continue
                pred=exp.fit_predict(train,r,"residual")
                row=values[r["case"],window,rule]
                require(max(x[end] for x in train)==row["latest_outcome"]<row["filed"],r["case"]+" chronology")
                for name,method in zip(MODELS,checks.TASKS[window][2]):
                    expected=r["start"]+pred[method]
                    if target=="level":expected=max(0.,expected)
                    model_diff.append(abs(row[name]-expected))
    require(max(model_diff)<1e-10 and len(model_diff)==len(values)*5,"model replay")
    checked=0
    for subset in [rec,[r for r in rec if r["label"]!="review"],orig]:
        for v,w in zip(rank_queue(subset),screen.scores(subset)):
            require(abs(v["text"]-w["text_score"])<1e-12,v["case"])
            require((v["past"]=="" and w["past_text_score"] is None) or abs(v["past"]-w["past_text_score"])<1e-12,v["case"])
            checked+=1
    return dict(status="PASS",control_predictions=len(old_csv),control_max_abs_diff=max(old_diff),
              panel_rows_checked=len(rec),max_outcome_or_robust_change_diff=max(gaps),max_screen_feature_diff=max(signal_diff),
              rank_rows_checked=checked,expanded_predictions=len(model_diff),expanded_max_abs_diff=max(model_diff),
              tolerance=1e-10,checks="Original NumPy fit versus portable scalar equations on shared features, alternate return windows, recomputed screen inputs, ranks, filing cutoffs. No independent semantic labels.")
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("project",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--data",type=Path,default=Path(__file__).resolve().parents[1]/"data")
    a=p.parse_args();result=verify(a.project.resolve(),a.data)
    with a.output.open("x") as f: f.write(json.dumps(result,indent=2)+"\n")
    print(result)
