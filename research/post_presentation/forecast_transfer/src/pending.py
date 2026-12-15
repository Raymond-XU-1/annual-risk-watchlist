"""Freeze unscored decisions with point-in-time data. A later scoring pass cannot refit."""
from market import *
from forecast import Bank
def make(project,out,h,c,ext,grid):
    import panel,models
    pp=project/'post_presentation';fy=pp/'fy2026_validation/inputs/prices'
    s=prices(fy/'SPY.csv');cal=sorted(s);day='2026-12-11';assert max(cal)==day
    vix={dt.datetime.strptime(q['DATE'],'%m/%d/%Y').date().isoformat():float(q['CLOSE']) for q in read(pp/'volatility_review/local_inputs/VIX_History.csv')}
    pending=[r for r in c+ext if not r['end_main']]
    for row in read(data/'next_edgar.csv'):
        if row['ticker'] not in ('CPB','BDX'):continue
        x=dict(case=row['ticker']+'@'+row['filed'],ticker=row['ticker'],filed=row['filed'],fallback=0)
        u=prices(data/'new_prices'/(row['ticker']+'.csv'))
        x.update(panel.market(x,cal,u,s));update(x,cal,u,s)
        x['price']=x['fwin126']-x['mwin126']-x['fv63']+x['mv63'];x['vix']=vix[x['last_pre']]
        pending.append(x)
    assert sorted(x['ticker'] for x in pending)==['AAPL','ATO','BDX','CPB','DIS','V']
    banks={t:Bank(grid,t) for t in ['short','medium','update']}
    rows=[]
    for r in pending:
        t=r['ticker'];n=len(cal)-bisect_right(cal,r['filed'])
        where=data/'prices' if t=='ATO' else data/'new_prices' if t in ('BDX','CPB') else fy
        u=prices(where/(t+'.csv'))
        i=bisect_right(cal,r['filed'])
        for task in ['short','medium','update']:
            if task=='short' and n>=21:continue
            if task=='update' and n<21:continue
            origin=r['end_short'] if task=='update' else r['filed']
            p=banks[task].predict(r)
            frozen=dict(incumbent=p['incumbent'],blend=p['blend'])
            if task=='short' and 'yes' in r:
                frozen['agent_gate']=models.predict_adjust(h,r) if r['vix']<20 else r['price']
            if task=='update':
                j=cal.index(origin)
                frozen['roll63']=panel.sd(np.diff(np.log([u[q] for q in cal[j-63:j+1]])))
                frozen['simple_mean']=(frozen['roll63']+r['stock21'])/2
            last=21 if task=='short' else 63
            for m,value in frozen.items():
                rows.append(dict(case=r['case'],ticker=t,filed=r['filed'],origin=origin,task=task,method=m,forecast=value,
                    observed_sessions=n,remaining_sessions=last-n,price_cut=day,preceding_spread=r['fv63']-r['mv63'],
                    start_close=cal[i-1],history_stock=sha((where/(t+'.csv')).read_bytes())))
    write(out/'frozen_pending.csv',rows)
    (out/'pending.sha256').write_text(sha((out/'frozen_pending.csv').read_bytes())+'  frozen_pending.csv\n')
def later(project,locked,folder,result):
    """Read adjusted-close CSVs for SPY and six stocks. Verify overlapping log returns, never splice price levels."""
    assert sha((locked/'frozen_pending.csv').read_bytes())==(locked/'pending.sha256').read_text().split()[0]
    fy=project/'post_presentation/fy2026_validation/inputs/prices';m=prices(folder/'SPY.csv')
    cal=sorted(m);rows=[]
    def compare(old,cur,d):
        assert all(q in cur for q in old if q>=d)
        common=sorted(q for q in old if q>=d)
        diff=np.diff([math.log(old[q]/cur[q]) for q in common])
        assert len(common)>=12 and max(abs(diff))<.00025
    for r in read(locked/'frozen_pending.csv'):
        t=r['ticker'];u=prices(folder/(t+'.csv'))
        prior=data/'prices' if t=='ATO' else data/'new_prices' if t in ('BDX','CPB') else fy
        assert sha((prior/(t+'.csv')).read_bytes())==r['history_stock']
        compare(prices(prior/(t+'.csv')),u,r['start_close']);compare(prices(fy/'SPY.csv'),m,r['start_close'])
        i=cal.index(r['start_close']);assert cal[i]<=r['filed']<cal[i+1]
        first,stop=(0,21) if r['task']=='short' else (21,63)
        assert bisect_right(cal,r['price_cut'])-i-1==int(r['observed_sessions'])
        assert not set(cal[i:i+stop+1])-set(u)
        actual=err=completed=''
        if i+stop<len(cal):
            days=cal[i+first:i+stop+1]
            def sd(source):return np.std(np.diff(np.log([source[q] for q in days])),ddof=1)*math.sqrt(252)
            actual=sd(u) if first else sd(u)-sd(m)-float(r['preceding_spread'])
            err=100*abs(actual-float(r['forecast']));completed=cal[i+stop]
        rows.append(dict(r,completed=completed,actual=actual,absolute_error_pp=err))
    if result.exists():raise FileExistsError(result)
    write(result,rows)
if __name__=='__main__':
    if sys.flags.optimize:raise SystemExit('Enable assertions.')
    later(root.parents[1],root/'output',Path(sys.argv[1]),Path(sys.argv[2]))

