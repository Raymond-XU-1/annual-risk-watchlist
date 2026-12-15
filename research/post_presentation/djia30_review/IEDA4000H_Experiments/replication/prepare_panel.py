"""Build an extract from the private, frozen IEDA4000H research directory.
No network calls. Requires the supplied research code, NumPy and archived HTML.
Run with -B. Write only to a fresh directory. See README.md.
"""
import argparse, csv, hashlib, json, math, re, sys
from collections import Counter
from datetime import date
from pathlib import Path
from statistics import mean

def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def rows(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))

def write(path, items):
    with path.open("w", newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(items[0]))
        w.writeheader()
        w.writerows(items)

def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()

def require(ok, context):
    if not ok: raise ValueError(context)

def detail_boundary(lines, key):
    # Only a positive textual marker allows stripping a summary for headings.
    labels = [key(x) for x in lines]
    for i,s in enumerate(labels):
        if s == "the following are detailed descriptions of our risk factors summarized above":
            return i+1
        if (s == "risk factors" and "summary risk factors" in labels[:i]
                and i+1<len(labels) and labels[i+1].startswith("the risks below are not the only ones")):
            return i+1
    return 0

def selected_headings(text, raw, order):
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    start = detail_boundary(lines, order.key)
    lines = lines[start:]
    counts = Counter(order.key(x) for x in lines)
    parser = order.StyledHeadings({s for s,n in counts.items() if n==1 and len(s.split())>=6})
    parser.feed(raw.read_text(encoding="utf-8",errors="replace"))
    parser.close()
    parser.flush()
    result={}
    for line in lines:
        s=order.key(line)
        if (s in parser.found and counts[s]==1
                and not re.search(r"\b(form 10 k|annual report|table of contents|forward looking statements)\b",s)
                and not re.match(r"^(item \d|risk factors? related to|risks related to|risks relating to)",s)):
            result[s]=line
    lines=[x for x in lines if not x.isdigit()]
    bodies={}
    for title,body in zip(lines,lines[1:]):
        k=order.key(title)
        if k in result and order.key(body) not in result:
            words=order.WORDS.findall(body.lower())
            if len(words)>=8: bodies[k]=Counter(words)
    return result,bodies,start

def document_source(root, doc, rec, rep, folder):
    src=root/rec["text"]
    raw=root/"batch/local_djia_raw"/(doc+".htm")
    if not raw.is_file(): raw=Path(rec.get("provenance","").replace("_Item1A_full.txt","_10K.htm"))
    period=fy=""
    if rep:
        require(rep["status"]=="verified" and all(rep[a]==rec[a] for a in ("accession","filed","cik")),doc)
        src=root/rep["text"]
        raw=folder/"raw"/(doc+".htm")
        if not raw.is_file(): raw=Path(rep["raw_path"])
        require(digest(src)==rep["text_sha256"] and digest(raw)==rep["raw_sha256"],doc+" changed files")
        recent=load(folder/"raw/edgar_meta"/("CIK"+rec["cik"].zfill(10)+".json"))["filings"]["recent"]
        i=recent["accessionNumber"].index(rec["accession"])
        period=recent["reportDate"][i]
        require(recent["form"][i]=="10-K" and recent["filingDate"][i]==rec["filed"]
                and period==rep["period_end"] and rep["official_url"].endswith(recent["primaryDocument"][i]), doc+" metadata")
        # Manifest labels use period-end years for HD and early JNJ.
        fy=int(period[:4]) - int(rec["ticker"]=="HD" or (rec["ticker"]=="JNJ" and period<"2023-01-01"))
    require(src.is_file() and raw.is_file(),doc+" missing input")
    return src,raw,period,fy

def setup(root):
    batch=root/"batch"
    sys.path[:0]=[str(root/"post_presentation"),str(batch/"results/agent_evidence_20261123"),str(batch)]
    import djia_order_test as order, experiment as exp, run_checks as checks
    import djia_signal as signal
    return batch,order,exp,checks,signal

def documents(root, out, order):
    universe=load(root/"batch/djia_universe.json")
    folder=root/"batch/hold_closure_20261119"
    recovered={r["document"]:r for r in load(folder/"recovery_manifest.json")}
    require(len(universe)==150 and len(recovered)==25,"unexpected source counts")
    log=[]; docs={}
    for doc,r in sorted(universe.items()):
        rep=recovered.get(doc)
        src,raw,period,fy=document_source(root,doc,r,rep,folder)
        text=src.read_text(encoding="utf-8-sig")
        words=Counter(order.WORDS.findall(text.lower()))
        boundary=detail_boundary([x.strip() for x in text.splitlines() if x.strip()],order.key)
        # Retain the original heading features unless one input or section boundary changes.
        changed=bool(rep or boundary)
        log.append(dict(document=doc, file=src.relative_to(root).as_posix(), accession=r["accession"],
                        filed=r["filed"],period_end_checked=period,issuer_fy_checked=fy,
                        source="recovered" if rep else "original",summary_lines_ignored=boundary,
                        url=rep["official_url"] if rep else r["url"],text_sha256=digest(src),html_sha256=digest(raw)))
        docs[doc]=dict(text=text,raw=raw,words=words,changed=changed,meta=log[-1])
    write(out/"sources.csv",log)
    return docs

def recalc(a,b,order,exp):
    for d in (a,b):
        if "heads" not in d:
            d["heads"],d["bodies"],_=selected_headings(d["text"],d["raw"],order)
    _,n,_,moves=order.compare((a["words"],a["heads"]),(b["words"],b["heads"]))
    denom=sum(1/math.log2(i+1) for i in range(1,n+1))
    content=0.; matched=0
    for before,after,old,new in moves:
        x=a["bodies"].get(order.key(old)); y=b["bodies"].get(order.key(new))
        if x and y:
            gain=1/math.log2(after+1)-1/math.log2(before+1)
            content+=gain*exp.cosine_distance(x,y)/denom
            matched+=1
    return n,content,len(moves),matched

def extract(root,out,inspect_only=False):
    batch,order,exp,checks,signal=setup(root)
    docs=documents(root,out,order)
    reg={r["case"]:r for r in rows(batch/"results/programme_cases.csv")}
    heads={r["case"]:r for r in rows(batch/"results/djia_order_coverage.csv")}
    frozen={r["case"]:r for r in rows(batch/"results/agent_evidence_20261123/features.csv")}
    holds={r["case"] for r in rows(batch/"hold_closure_20261119/queue.csv") if r["task"]=="source_repair"}
    sessions=checks.market.sessions_list()
    require(sessions==sorted(set(sessions)),"invalid calendar")
    logs=[]; panel=[]; cnt=0
    for p in rows(batch/"results/djia_panel.csv"):
        case=p["case"]; ticker,start,end=case.split("-"); row=reg[case]
        a,b=[docs[ticker+"-"+year] for year in (start,end)]
        filed=p["filed"]
        require(filed==b["meta"]["filed"] and a["meta"]["filed"]<filed,case+" filing order")
        old,new=a["meta"]["period_end_checked"],b["meta"]["period_end_checked"]
        gap=(date.fromisoformat(new or filed)-date.fromisoformat(old or a["meta"]["filed"])).days if old and new else (date.fromisoformat(filed)-date.fromisoformat(a["meta"]["filed"])).days
        consecutive=300<=gap<=430
        updated=a["changed"] or b["changed"]
        if updated:
            n,c,moves,matched=recalc(a,b,order,exp)
        else:
            n=int(heads[case]["shared"])
            f=frozen.get(case,{})
            c=float(f["content_order"]) if f else None
            moves,matched=f.get("moved_headings",""),f.get("matched_paragraphs","")
        review=root/row["review_folder"]/"candidates.csv"
        quotes=rows(review)
        for q in quotes:
            require(q["earlier_anchor"].strip() and q["later_anchor"].strip() and
                    q["earlier_anchor"] in a["text"] and q["later_anchor"] in b["text"],case+" quote failed")
        cnt+=len(quotes)
        label=row["saved_decision"]
        require(label in ("yes","no","review") and row["model_decision"]==("" if label=="review" else label),case)
        state=("gap" if not consecutive else "review" if label=="review" else
               "headings" if n<4 else "eligible")
        original=("source" if case in holds else "review" if label=="review" else
                  "headings" if int(heads[case]["shared"])<4 else "eligible")
        require((case in frozen)==(original=="eligible"),case+" original cohort")
        logs.append(dict(case=case,ticker=ticker,filed=filed,label=label,original_filter=original,
                    original_shared=heads[case]["shared"],shared=n,updated_heading_check=int(updated),
                    promoted=moves,paired_bodies=matched,expanded_filter=state,
                    days_between=gap,gap_basis="period end" if old and new else "filing date",
                    candidates=len(quotes),candidate_sha256=digest(review)))
        if inspect_only or not consecutive: continue
        require(c is not None or state!="eligible",case+" C unavailable")
        event=int(label=="yes") if label!="review" else ""
        financial=int(bool(event and any(q["decision"]=="yes" and exp.TERMS.search(q["later_anchor"]) for q in quotes))) if label!="review" else ""
        novelty=exp.cosine_distance(a["words"],b["words"])
        if case in frozen:
            require(frozen[case]["event"]==str(event) and frozen[case]["financial_anchor"]==str(financial),case+" label")
        # Recompute both components on every pair with a changed source. Restore the frozen
        # deterministic score on all unchanged cases to avoid any dependence on later labels.
        sig=signal.pair_signal(a["text"],b["text"]) if updated else p
        market=checks.market.window_status_market(p,sessions)
        require(market is not None,case+" market")
        before=[d for d in sessions if d<filed][-253:]; after=[d for d in sessions if d>filed][:63]
        require(len(before)==253 and len(after)==63,case+" sessions")
        span=[d for d in sessions if before[-64]<=d<=after[-1]]
        stock,spy=[checks.history(name,before,span) for name in (ticker,"SPY")]
        fallback=not stock or not spy
        if not fallback:
            require(abs(stock["Q"]-market["trailing"])<1e-12 and abs(spy["Q"]-market["spy_trailing"])<1e-12,case+" price history")
        z=dict(case=case,ticker=ticker,filed=filed,label=label,event=event,financial_anchor=financial,
               novelty=novelty,content_order=c if n>=4 and state=="eligible" else "",
               eligible=int(state=="eligible"),t=float(sig["t"]),realized_w=float(sig["realized_w"]),
               base=market["trailing"],level=market["future_22_63"],
               excess=market["future_1_21"]-market["trailing"]-market["spy_1_21"]+market["spy_trailing"],
               end_short=after[20],end_main=after[62],fallback=int(fallback))
        for rule in ["Blend","Year","Robust"]:
            z["level_"+rule]=stock[rule]-stock["Q"] if not fallback else 0.
            z["excess_"+rule]=z["level_"+rule]-spy[rule]+spy["Q"] if not fallback else 0.
        panel.append(z)
    require(len(logs)==len(reg)==len({r["case"] for r in logs})==120 and cnt==373,"audit totals")
    write(out/"flow.csv",logs)
    print("Verified",len(docs),"documents in inventory,",cnt*2,"quote matches")
    print(Counter(r["expanded_filter"] for r in logs))
    for r in logs:
        if r["updated_heading_check"]:print(r["case"],r["original_shared"],"->",r["shared"],r["expanded_filter"])
    if not inspect_only:
        write(out/"panel.csv",panel)
        # The portable control shares market data with the extension. Use original
        # text features, scores and filter membership, including eight screen-only pairs.
        original_screen={r["case"]:r for r in rows(root/"post_presentation/results/screening.csv")}
        old_panel=[]
        for r in panel:
            k=r["case"]
            if k not in original_screen:continue
            z=dict(r,eligible=int(k in frozen))
            for key in ("t","realized_w"):z[key]=original_screen[k][key]
            for key in ("novelty","event","financial_anchor","content_order"):
                z[key]=frozen[k][key] if k in frozen else ""
            old_panel.append(z)
        require(len(old_panel)==92 and sum(x["eligible"] for x in old_panel)==84,"original control cohort")
        write(out/"control.csv",old_panel)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("project",type=Path);p.add_argument("out",type=Path)
    p.add_argument("--inspect-only",action="store_true")
    args=p.parse_args();args.out.mkdir(parents=True,exist_ok=False)
    extract(args.project.resolve(),args.out,args.inspect_only)
