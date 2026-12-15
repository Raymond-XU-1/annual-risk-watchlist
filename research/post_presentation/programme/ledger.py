"""Reconcile the two prediction books and grade only complete adjusted-close windows."""
from pathlib import Path
from datetime import date,timedelta
import sys,json,csv,hashlib,math,subprocess,tempfile,shutil,statistics
from collections import Counter
HERE=Path(__file__).resolve().parent
POST=HERE.parent
P=POST.parent
CUT='2026-12-11'
T=POST/'forecast_transfer'
F=POST/'fy2026_validation'
E=POST/'risk_extensions'
# Scheduled exchange holidays from https://www.nyse.com/trade/hours-calendars
# In scope from 24 September 2026 through 31 March 2027. Half-days still count.
closed={'2026-11-26','2026-12-25','2027-01-01','2027-01-18','2027-02-15','2027-03-26'}
def dates(start,end):
    a=date.fromisoformat(start);b=date.fromisoformat(end)
    assert '2026-09-24'<=start<=end<='2027-03-31'
    while a<=b:
        s=a.isoformat()
        if a.weekday()<5 and s not in closed:yield s
        a+=timedelta(days=1)
def rows(f):
    with f.open(encoding='utf-8-sig',newline='') as h:return list(csv.DictReader(h))
def write(f,z):
    with f.open('w',encoding='utf8',newline='') as h:
        w=csv.DictWriter(h,fieldnames=z[0]);w.writeheader();w.writerows(z)
def digest(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def default_price(t):
    folder=T/'inputs/prices' if t=='ATO' else T/'inputs/new_prices' if t in ('BDX','CPB') else F/'inputs/prices'
    return folder/(t+'.csv')
def run(out,source=None,asof=CUT):
    if not __debug__:raise RuntimeError('Do not disable checks.')
    assert CUT<=asof<='2027-03-31'
    if not source and asof!=CUT: raise ValueError('A later cutoff needs updated adjusted closes.')
    if out.exists():raise FileExistsError('Choose a fresh destination.')
    m=T/'output/frozen_pending.csv';n=E/'output/pending.csv'
    for f in (m,n):assert digest(f)==(f.parent/'pending.sha256').read_text().split()[0]
    old=rows(m);recent=rows(n);assert (len(old),len(recent))==(31,72)
    distinct={(r['ticker'],r['filed']) for r in old}
    assert len(distinct)==6
    # Check all directly comparable predictions across both locks.
    lookup={(r['case'],r['task'],r['window']):r for r in recent}
    common=0
    for r in old:
        if r['ticker']=='ATO' or r['method'] not in ('incumbent','blend','agent_gate'):continue
        h={'short':'first','medium':'later','update':'refresh'}[r['task']]
        rec=lookup[r['case'],'relative' if h=='first' else 'total',h]
        key={'incumbent':'price','blend':'mix','agent_gate':'legacy_calm'}[r['method']]
        assert abs(float(rec[key])-float(r['forecast']))<1e-9 and r['origin']==rec['origin'] and rec['remaining']==r['remaining_sessions']
        common+=1
    schedule=[];price_calendar={};grades=[]
    expected=list(dates('2026-09-24',asof))
    with tempfile.TemporaryDirectory() as work:
        folder=Path(work)
        for t in sorted({t for t,_ in distinct}|{'SPY'}):
            file=source/(t+'.csv') if source else default_price(t)
            z=rows(file)
            assert [q['date'] for q in z]==sorted({q['date'] for q in z}),t+' dates must be strictly increasing'
            assert all(q['date']<=asof and math.isfinite(float(q['adjusted_close'])) and float(q['adjusted_close'])>0 for q in z),t
            assert [q['date'] for q in z if q['date']>='2026-09-24']==expected,t+' calendar mismatch or missing price'
            price_calendar[t]={q['date']:float(q['adjusted_close']) for q in z}
            shutil.copyfile(file,folder/(t+'.csv'))
        subprocess.run([sys.executable,'-B',T/'src/pending.py',folder,folder/'old.csv'],check=True)
        subprocess.run([sys.executable,'-B',E/'score_pending.py',folder,folder/'expanded.csv'],check=True)
        x=rows(folder/'old.csv');y=rows(folder/'expanded.csv')
        assert len(x)==31 and len(y)==72*27
        by={r['case']:(r['ticker'],r['filed']) for r in old}
        for t,d in sorted(distinct):
            sessions=list(dates(d,'2027-03-31'))[1:]
            assert d in expected
            n0=sum(s<=CUT for s in sessions)
            now=sum(s<=asof for s in sessions)
            assert {int(r['observed_sessions']) for r in old if r['ticker']==t}=={n0}
            for end in (21,63):
                if n0>=end:continue
                def horizon(row):return 21 if row.get('window')=='first' or row['task']=='short' else 63
                def pick(z):return [r for r in z if by[r['case']][0]==t and horizon(r)==end]
                a,b=pick(x),pick(y)
                assert a and bool(b)==(t!='ATO')
                last=sessions[end-1]
                for row in a+b:
                    actual=row['actual']
                    assert bool(actual)==(now>=end)
                    if not actual:continue
                    assert row.get('completed',row.get('end'))==last
                    # Horizon determines dates. Only the relative task subtracts the market.
                    idx=([d]+sessions[:21]) if end==21 else sessions[20:63]
                    def returns(sym,ds):
                        s=price_calendar[sym]
                        return [math.log(s[v]/s[u]) for u,v in zip(ds,ds[1:])]
                    def sd(z):return statistics.stdev(z)*math.sqrt(252)
                    st=returns(t,idx);mk=returns('SPY',idx)
                    kind=row['task'];target=sd(st)
                    if kind in ('relative','short'):
                        spread=float(a[0]['preceding_spread'])
                        target-=sd(mk)+spread
                    elif kind=='down':target=math.sqrt(252*statistics.mean(min(0,x)**2 for x in st))
                    elif kind.startswith(('idio','spike')):
                        m=126 if kind=='idio126' else 63
                        ds=sorted(k for k in price_calendar['SPY'] if k<d)[-m-1:]
                        assert len(ds)==m+1
                        equity=returns(t,ds);market=returns('SPY',ds)
                        if kind.startswith('spike'):target=float(target>=sd(equity)*int(kind[5:])/100)
                        else:
                            beta=statistics.covariance(equity,market)/statistics.variance(market)
                            target=sd([u-beta*v for u,v in zip(st,mk)])
                    else:assert kind in ('total','medium','update')
                    assert abs(float(actual)-target)<1e-8,(t,kind,end,target,actual)
                    loss=(float(row['forecast'])-target)**2 if kind.startswith('spike') else 100*abs(float(row['forecast'])-target)
                    assert abs(loss-float(row.get('loss',row.get('absolute_error_pp'))))<1e-6
                schedule.append(dict(ticker=t,filed=d,window='1–21' if end==21 else '22–63',through=expected[-1],
                    sessions=now,remaining=max(end-now,0),scheduled_close=last,transfer_estimates=len(a),
                    extension_rows=len(b)//27,eligible='scored' if now>=end else 'pending',
                    scope='Price only' if t=='ATO' else 'Both studies'))
        schedule.sort(key=lambda z:(z['scheduled_close'],z['ticker']))
        assert len(schedule)==9 and common==21
        out.mkdir(parents=True)
        write(out/'calendar.csv',schedule)
        shutil.copyfile(folder/'old.csv',out/'transfer.csv')
        shutil.copyfile(folder/'expanded.csv',out/'extensions.csv')
        result=dict(as_of=expected[-1],calendar='https://www.nyse.com/trade/hours-calendars',
            transfer_rows=len(x),extension_rows=len(recent),matched_estimates=common,
            issuers=len(distinct),targets=len(schedule),newly_complete=sum(r['eligible']=='scored' for r in schedule),
            pending=sum(r['eligible']=='pending' for r in schedule),price_files={s:digest(folder/(s+'.csv')) for s in price_calendar})
        (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
        print('Matched estimates',common,'newly complete',result['newly_complete'],'open',result['pending'])
    return schedule
if __name__=='__main__':
    if len(sys.argv) not in (2,4):raise SystemExit('Usage: ledger.py NEW_FOLDER [PRICE_DIRECTORY YYYY-MM-DD]')
    run(Path(sys.argv[1]),Path(sys.argv[2]) if len(sys.argv)==4 else None,sys.argv[3] if len(sys.argv)==4 else CUT)

