"""Independent reconstruction. Uses saved inputs plus NumPy, without the estimator modules."""
import csv,math,json,hashlib,argparse,statistics as st,re
from pathlib import Path
from datetime import datetime
import numpy as np
from functools import lru_cache
B=Path(__file__).resolve().parents[1];I=B/'inputs'
def table(f):
    with f.open(encoding='utf-8-sig',newline='') as j:return list(csv.DictReader(j))
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def verify(p,out):
    if not __debug__:raise RuntimeError('Do not use -O')
    def rows(f):return table(out/(f+'.csv'))
    def vec(g,k):return np.array([float(z[k]) for z in g])
    def loss(g,k,t):return 100*abs(vec(g,k)-vec(g,t))
    def close(x,y):assert abs(float(x)-float(y))<1e-8,(x,y)
    e=p/'post_presentation'
    archive=e/'decision_study/data';prev=e/'volatility_review'
    for k,h in json.loads((I/'evidence_lock.json').read_text()).items():assert sha(B/k)==h
    assert sha(I/'evidence_lock.json')=='d04aedf6099d027795bfaab959cf9032d47996299d62ac6ec3fbf8dd8789a63a'
    for k,h in json.loads((I/'lock.json').read_text()).items():assert sha(B/'PROTOCOL.md' if k=='protocol' else p/k)==h
    for rec in table(I/'prices/manifest.csv'):assert sha(I/'prices'/(rec['ticker']+'.csv'))==rec['adjusted_sha']
    src=table(I/'sources.csv');data=rows('case_forecasts')
    assert len(set(r['ticker'] for r in table(I/'universe.csv')))==30
    assert len(src)==len(data)==11
    elig={r['ticker']:r for r in rows('eligibility')}
    # Compute market statistics directly with a second implementation.
    @lru_cache(None)
    def prices(f):return {r['date']:float(r['adjusted_close']) for r in table(f)}
    folder=p/'research/local_inputs'
    old=prices(folder/'SPY.csv');new=prices(I/'prices/SPY.csv')
    trading=sorted(set(old).union(new))
    quotes={datetime.strptime(x['DATE'],'%m/%d/%Y').date().isoformat():float(x['CLOSE']) for x in table(prev/'local_inputs/VIX_History.csv')}
    cases={r['ticker']:r for r in data}
    history=table(archive/'events.csv')
    evidence={r['case']:r for r in table(e/'evidence_lab/inputs/features.csv')}
    def sd(a):return st.stdev(a)*math.sqrt(252)
    def clipped(a):
        med=st.median(a);delta=st.median(abs(x-med) for x in a)*2.5*1.4826
        return sd([min(med+delta,max(med-delta,x)) for x in a])
    def xvec(x):return [float(x[k]) for k in ['yes','unresolved','fin','amount','adverse']]
    def base(x):return 0. if int(float(x['fallback'])) else float(x['fwin126'])-float(x['mwin126'])-float(x['fv63'])+float(x['mv63'])
    n=0
    for s in src:
        t=s['ticker'];z=cases[t];a=elig[t]
        assert s['current_filed']==z['filed']==a['filed'] and s['prior_filed']<z['filed']
        assert sha(p/s['prior_file'])==s['prior_sha'] and sha(B/s['new_file'])==s['sha256']
        A=(p/s['prior_file']).read_text(encoding='utf-8-sig');Z=(B/s['new_file']).read_text()
        proof=table(I/'readings'/t/'candidates.csv')
        for pair in proof:
            assert pair['earlier_anchor'] in A and pair['later_anchor'] in Z;n+=2
        assert z['label']==next(k for k in ('yes','review','no') if any(x['decision']==k for x in proof))
        assert int(a['yes'])==int(z['label']=='yes') and int(a['unresolved'])==int(z['label']=='review')
        time=trading.index(z['filed'])
        past=trading[time-127:time];next_days=trading[time:time+64]
        assert len(past)==127 and past[-1]==a['last_pre']
        close(a['vix'],quotes[past[-1]])
        file=I/'prices'/(t+'.csv');stock=prices(file if file.exists() else folder/a['source'])
        spy=new if max(stock)>max(old) else old
        def returns(prices,ds):return [math.log(prices[b]/prices[a]) for a,b in zip(ds,ds[1:])]
        hs,hm=returns(stock,past),returns(spy,past);fs,fm=returns(stock,next_days),returns(spy,next_days)
        gap=sd(hs[-63:])-sd(hm[-63:])
        raw=clipped(hs)-clipped(hm)-gap
        close(raw,z['price'])
        if len(fs)>=21:
            assert z['end_short']==next_days[21]
            close(z['short'],sd(fs[:21])-sd(fm[:21])-gap)
        else:assert not z['short'] and not z['end_short']
        if len(fs)>=63:
            assert z['end_main']==next_days[63];close(z['medium'],sd(fs[21:]))
        else:assert not z['medium'] and not z['end_main']
        learn=[r for r in history if r['end_short']<z['filed']]
        y=np.array([float(r['short'])-base(r) for r in learn])
        for nfeat,col in [(5,'s_evidence'),(2,'s_labels')]:
            X=np.array([xvec(evidence[r['case']])[:nfeat] for r in learn]);m=X.mean(0);stdev=np.maximum(X.std(0),.15)
            Y=np.concatenate([y,np.zeros(nfeat)])
            b=np.linalg.lstsq(np.vstack([(X-m)/stdev,np.eye(nfeat)*math.sqrt(80)]),Y,rcond=None)[0]
            yhat=raw+((np.array(xvec(a)[:nfeat])-m)/stdev)@b
            close(z[col],yhat)
            if nfeat==5:close(z['conditional'],yhat if quotes[past[-1]]<20 else raw)
    assert n==46
    for x in rows('scores'):
        if x['sample']!='FY2026':continue
        t=x['task']
        g=[r for r in data if r['issuer_fy']=='2026' and r[t]]
        assert int(x['n'])==len(g)==(9 if t=='short' else 7)
        if x['method']=='reference':a=100*abs(vec(g,'short'))
        elif x['method']=='mref':a=loss(g,'mref',t)
        else:a=loss(g,x['method'],t)
        b=loss(g,'price' if t=='short' else 'mprice',t)
        close(x['mae'],a.mean());close(x['price_mae'],b.mean());close(x['pct'],100*(1-a.mean()/b.mean()))
        if t=='short':close(x['r2'],1-sum(a*a)/(vec(g,t)**2).sum()/10000)
    files=rows('sensitivity_predictions')
    for x in rows('sensitivity'):
        k=x['test'];g=files
        if k.startswith('omit_'):g=[r for r in files if r['ticker']!=k[5:]];k='conditional'
        if k.startswith('review_'):
            g=[dict(r,temp=r['abstain'] if k[7:]==r['ticker'] else r['conditional']) for r in files]
            k='temp'
        close(x['mae'],loss(g,k,'short').mean())
    assert len(rows('historical_search'))==546
    for x in rows('training_dates'):assert x['latest']<x['origin'] and x['extension_in_train']=='0'
    for x in rows('post_medium_details'):assert x['origin']<x['first_target']
    for x in rows('post_medium'):
        g=[r for r in rows('post_medium_details') if all(r[k]==x[k] for k in ['sample','base','overlay'])]
        close(x['mae'],loss(g,'forecast','actual').mean())
    for x in rows('post_short'):
        if x['sample'] not in ['original_49','FY2026']:continue
        g=[r for r in rows('post_short_details') if all(r[k]==x[k] for k in ['sample','model'])]
        close(x['mae'],loss(g,'forecast','actual').mean())
    print('PASS | 30 issuers, 11 new filings, 46 quoted passages, 9 short and 7 medium FY2026 outcomes. Independent price and ridge check passed.')
if __name__=='__main__':
    cmd=argparse.ArgumentParser()
    cmd.add_argument('--project',type=Path,default=B.parents[1])
    cmd.add_argument('--output',type=Path,default=B/'output')
    args=cmd.parse_args();verify(args.project,args.output)

