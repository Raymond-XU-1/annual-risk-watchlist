"""Tests that decisions at a cutoff remain unchanged if later data are masked."""
from copy import deepcopy
from datetime import date
import numpy as np
from statistics import mean
from pathlib import Path
from tableio import DATA, typed, START, read, write
import attention, forecasting, desk

def run(items,dest):
    rows=typed(DATA/'events.csv')
    grid=typed(DATA/'grid.csv')
    byid={r['case']:r for r in rows}
    attention.make_items(rows)
    for t in items:
        r=byid[t['case']]
        r['take']=t['take']
    forecasting.market(rows,grid)
    # Replace unobservable targets, including same-day outcomes, and remove non-mature grid rows.
    def truncated(row,at21):
        cut=row['end_short' if at21 else 'filed']
        case=row['case']
        q=deepcopy(byid[case])
        candidates=[g for g in grid if g['end_main']<cut]
        q['short']=q['medium']=999.
        if not at21:
            for col in ('stock21','spy21','f_end5','m_end5','f_post_return','m_post_return'):
                q[col]=100.
        forecasting.market([q],candidates)
        old=[dict(v) for v in rows if v['filed']<cut and v['case']!=case]
        for x in old:
            for field,end in [('short','end_short'),('medium','end_main')]:
                if x[end]>=cut:x[field]=555.
        forecasting.add_models(old,[q])
        names=['refresh','refit'] if at21 else ['p_medium','p_short']
        for h in (['update'] if at21 else ['short','medium']):
            names.extend(h+'_'+s for s in ('text','selective','agent','events','equal','selected_control'))
        gaps=[abs(float(q[k])-float(row[k])) for k in names]
        assert max(gaps)<1e-10,(case,at21,max(gaps))
        return len(gaps),max(gaps)
    checks=[]
    for a in items:
        if a['filed']<START:continue
        for flag in (False,True):
            n,delta=truncated(a,flag)
            checks.append(dict(case=a['case'],origin='day21' if flag else 'filing',predictions=n,max_delta=delta))
    late=[x for x in items if x['filed']>=START]
    decisions=0
    for strategy in ('fifo','price','original','volume_rank','score'):
        for mode in ('daily','week_expiry','friday'):
            allreads=desk.dispatch(late,strategy,2,mode)
            for cutoff in sorted(set(x['filed'] for x in late)):
                subset=[dict(x,label='review',second='',recheck='',short=999,medium=999) for x in late if x['filed']<=cutoff]
                # A Friday's queue can still receive later submissions before the session closes.
                through=str(desk.due(cutoff,mode)) if mode!='friday' else cutoff
                observed={k:v for k,v in desk.dispatch(subset,strategy,2,mode).items() if v[0]<=through}
                assert observed=={k:v for k,v in allreads.items() if v[0]<=through}
                decisions+=1
    write(dest/'timing.csv',checks)
    return dict(dated_replays=len(checks),masked_predictions=sum(x['predictions'] for x in checks),
                max_delta=max(x['max_delta'] for x in checks),queue_prefixes=decisions)

