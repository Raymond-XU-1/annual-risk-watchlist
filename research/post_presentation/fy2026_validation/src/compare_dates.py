"""Summarize different information sets and a strict post-window subset."""
from models import *
def run(h,c,out):
    study=read(out/'post_medium_details.csv')
    records=[]
    for s in ['original_49','FY2026']:
        by={(r['filed'],r['ticker'],r['base']):r for r in study if r['sample']==s and r['overlay']=='plain'}
        group=[dict(r,updated=by[day,t,'refresh']['forecast'],carry=by[day,t,'mref']['forecast']) for (day,t,b),r in by.items() if b=='mprice']
        for r in group:r['fv63']=float(r['carry'])
        for benchmark in ['carry','forecast']:
            o=[metrics([v for v in group if v is not q],'updated',benchmark,'actual')['pct'] for q in group]
            records.append(dict(sample=s,comparator=benchmark,without_one_min=min(o),without_one_max=max(o),**metrics(group,'updated',benchmark,'actual')))
    write(out/'update_comparison.csv',records)
    latest=max(x['end_short'] for x in h)
    price_candidates=read(out/'challenger_rows.csv')
    valid={r['ticker'] for r in c if r['filed']>latest and r['issuer_fy']==2026 and r['end_short']}
    results=[]
    for base in ['price','blend63','blend252']:
        for model in [base,'selected','best_nonzero','average']:
            g=[dict(x,short=x['outcome']) for x in price_candidates if x['base']==base and x['method']==model and x['ticker'] in valid]
            need(len(g)==len(valid))
            results.append(dict(base=base,model=model,**metrics(g,'forecast')))
    write(out/'challengers_after_old_windows.csv',results)

