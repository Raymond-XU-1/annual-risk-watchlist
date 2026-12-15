"""Separate price component check after all event windows end. No simulated 10-Ks."""
from pathlib import Path
from read_pairs import table,dump
from markets import price_bank
from metrics import stats
import numpy as np

def run(project,rows,grid,seeds,out):
    import market
    root=project/'research/local_inputs'
    def series(fn):
        x=table(root/fn)
        dates=[r['date'] for r in x]
        assert dates==sorted(set(dates))
        return {r['date']:float(r['adjusted_close']) for r in x}
    spy=series('SPY.csv');calendar=list(spy)
    sessions=[r['date'] for r in table(root/'sessions.csv')]
    assert [d for d in calendar if sessions[0]<=d<=sessions[-1]]==[d for d in sessions if d>=calendar[0]]
    last=max(x['end_main'] for x in rows)
    i=next(j for j,s in enumerate(calendar) if s>last)
    tick=sorted({r['ticker'] for r in rows})
    starts=[i,i+42]
    panel=[];log=[];outcomes=set()
    for j in starts:
        before=calendar[j-253:j]
        after=calendar[j:j+64]
        assert len(before)==253 and len(after)==64
        assert not outcomes.intersection(after[22:])
        outcomes.update(after[22:])
        counts=0
        for t in tick:
            files=[t+'.csv',t+'_yahoo_2026_06.csv']
            good=None
            for fn in files:
                if not (root/fn).exists():continue
                z=series(fn)
                if all(d in z for d in before+after):
                    good=fn; break
            log.append(dict(origin=after[0],ticker=t,included=int(bool(good)),reason=good or 'Incomplete previous or subsequent price history'))
            if not good:continue
            assert [d for d in z if before[0]<=d<=after[-1]]==before+after
            counts+=1
            a,b=[np.diff(np.log([d[v] for v in before])) for d in (z,spy)]
            post=[np.diff(np.log([d[v] for v in after])) for d in (z,spy)]
            meas=market.measures(a,b)
            vol=lambda v:float(np.std(v,ddof=1)*np.sqrt(252))
            f,m=post
            item=dict(ticker=t,filed=after[0],last_pre=before[-1],end_short=after[21],start_long=after[22],end_main=after[-1],
                    stock21=vol(f[:21]),spy21=vol(m[:21]),f_end5=vol(f[16:21]),m_end5=vol(m[16:21]),
                    f_post_return=sum(f[:21]),m_post_return=sum(m[:21]),medium=vol(f[21:]),fallback=0,**meas)
            item['short']=item['stock21']-item['spy21']-item['fv63']+item['mv63']
            panel.append(item)
        assert counts>=20
    per=[];summary=[]
    for h in ('short','medium','update'):
        short=h=='short'
        names,bank,base,_=price_bank(panel,grid,h)
        assert base==seeds[h]['old']
        price=bank[:,base];combo=bank[:,seeds[h]['sel']].mean(axis=1)
        y=np.array([x['short' if short else 'medium'] for x in panel])
        ref=np.zeros(len(panel)) if short else np.array([x['fv63'] for x in panel])
        for j,r in enumerate(panel):
            per.append(dict(task=h,ticker=r['ticker'],origin=r['filed'],forecast_at=r['end_short'] if h=='update' else r['filed'],
                      outcome_end=r['end_short' if short else 'end_main'],actual=y[j],incumbent=price[j],ensemble=combo[j]))
        for dt in ['both',*(calendar[j] for j in starts)]:
            mask=np.array([dt=='both' or x['filed']==dt for x in panel])
            for nm,v in [('incumbent',price),('ensemble',combo)]:
                summary.append(dict(task=h,origin=dt,method=nm,**stats(y[mask],v[mask],ref[mask])))
    dump(out/'market_coverage.csv',log);dump(out/'market_predictions.csv',per);dump(out/'market_check.csv',summary)
    return dict(last_old_outcome=last,regular_origins=[calendar[j] for j in starts],priced_cases=len(panel),tickers=len(set(v['ticker'] for v in panel)))

