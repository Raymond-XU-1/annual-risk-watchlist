"""Rebuild the additional comparisons from compact copies of archived predictions."""
from pathlib import Path
import argparse, csv, statistics as st
from collections import Counter, defaultdict
root=Path(__file__).resolve().parents[1]
src=root/'study'
parser=argparse.ArgumentParser()
parser.add_argument('--project',type=Path,help='Optional private project folder for an exact comparison of the receipts')
parser.add_argument('--refresh',action='store_true',help='Recreate selected inputs from the original research archive')
args=parser.parse_args()
if args.refresh:assert args.project
def load(f):
    with f.open(encoding='utf-8-sig',newline='') as fp:return list(csv.DictReader(fp))
def select(z,**key):return [r for r in z if all(r[k]==v for k,v in key.items())]
def get(name,origin,keys,keep=lambda r:True):
    path=src/(name+'.csv')
    if args.project:
        import hashlib
        rr=[{k:r[k] for k in keys.split()} for r in load(args.project/'post_presentation'/(origin+'.csv')) if keep(r)]
        if args.refresh:
            with path.open('w',newline='') as fp:
                w=csv.DictWriter(fp,fieldnames=list(rr[0]));w.writeheader();w.writerows(rr)
        assert rr==load(path),name
        raw=args.project/'post_presentation'/(origin+'.csv')
        if args.refresh:
            prov=src/'provenance.csv'
            prior=load(prov)
            prior=[r for r in prior if r['extract']!=name+'.csv']
            with prov.open('w',newline='') as fp:
                w=csv.writer(fp);w.writerow(list(prior[0]))
                for r in prior:w.writerow(list(r.values()))
                w.writerow([name+'.csv','post_presentation/'+origin+'.csv',len(rr),hashlib.sha256(raw.read_bytes()).hexdigest()])
    return load(path)
def table(n,title,labels,rows):
    ar='l'+'r'*(len(rows[0])-1)
    assert all(len(r)==len(ar) for r in rows) and len(labels.split('&'))==len(ar)
    output=r'\smalltbl{'+title+'}{'+ar+'}{'+labels+'}{\n'
    output+='\n'.join(' & '.join(map(str,r))+r'\\' for r in rows)+'}\n'
    (src/(n+'.tex')).write_text(output)
def num(x):return f'{x:.3f}'
def mean(z,key='actual'):return st.mean(float(r[key]) for r in z)
def loss(r,k,actual='actual'):return 100*abs(float(r[k])-float(r[actual]))
def mae(z,k,actual='actual'):return st.mean(loss(r,k,actual) for r in z)
def rate(a,b):return 100*(1-b/a)
def pct(a,b):return f'{rate(a,b):.2f}'+r'\%'
def scores(z,cols):return [num(mae(z,k)) for k in cols.split()]
def same(a,b):assert abs(float(a)-float(b))<1e-8,(a,b)
def limits(z,split,key,output):
    gs=sorted({r[split] for r in z})
    subsets=[[r for r in z if r[split]!=v] for v in gs]
    gains=[rate(mae(g,key),mae(g,output)) for g in subsets]
    return min(gains),max(gains)
def block(z):
    hi='';b=0
    for r in sorted(z,key=lambda t:t['start']):
        if r['start']>hi:b+=1
        hi=max(hi,r['end']);r['block']=b
    return b
def equal(z,k):
    groups=defaultdict(list)
    for r in z:groups[r[k]].append(r)
    return rate(*[st.mean(mae(t,c) for t in groups.values()) for c in ['filed_blend','blend']])
E='evidence_lab/output/'
R='forecast_transfer/output/'
F='programme/local_run/output/'
lab=get('lab_cases',E+'later_predictions','task case ticker filed origin outcome_end actual incumbent old_events price locked_text locked_order locked_agent locked_combined')
choices=get('lab_grid',E+'specifications','task family spec completed_development development_mae later_n later_mae development_selection')
market=get('lab_controls',E+'market_predictions','task ticker origin forecast_at outcome_end actual incumbent ensemble')
contrasts=get('lab_losses',E+'contrasts','task base alternative mae_base mae_new holm')
assert len(choices)==3206 and len(lab)==147 and len(market)==141 and len(contrasts)==33
assert all(float(r['holm'])>.05 for r in contrasts)
b=[];c=[];case_sets=[]
for task,tit,want,dev in [('short','First month',300,62),('medium','Later, initial',300,59),('update','Later, revised',302,59)]:
    y=select(choices,task=task); z=select(lab,task=task); q=select(market,task=task)
    assert len(y)==want+768 and len(select(y,family='price'))==want and len(z)==49 and len(q)==47
    assert all(int(r['completed_development'])==dev and int(r['later_n'])==49 for r in y)
    assert all(r['origin']<r['outcome_end'] for r in z) and all(r['forecast_at']<r['outcome_end'] for r in q)
    assert len({r['ticker'] for r in z})==30
    case_sets.append({r['case'] for r in z})
    b.append([tit,want,len(y)-want]+scores(z,'incumbent old_events locked_text locked_order locked_agent locked_combined price'))
    c.append([tit.replace('initial','day 0')]+scores(q,'incumbent ensemble')+[pct(mae(q,'incumbent'),mae(q,'ensemble'))]+[num(mae(select(q,origin=date),'ensemble')) for date in sorted({r['origin'] for r in q})])
    if task=='medium':
        old=mae(z,'incumbent');assert num(mae([r for r in z if r['filed'].startswith('2026')],'incumbent'))=='4.421'
    if task=='update':
        assert pct(old,mae(z,'price'))==r'8.66\%' and pct(mae(z,'incumbent'),mae(z,'price'))==r'1.78\%'
        z26=[r for r in z if r['filed'].startswith('2026')]
        print('Annual slice',len(z26),scores(z26,'incumbent price'))
assert case_sets[0]==case_sets[1]==case_sets[2]
assert Counter(r['origin'] for r in q)=={'2026-06-02':24,'2026-08-03':23}
table('lab_table','Development choices and later errors on the same 49 Dow cases','Target & P & F & Base & Old & Text & Order & Event & Joint & Prices',b)
table('lab_check','A separate check at two regular forecast origins in 2026','Target & Base & Ensemble & Gain & June & August',c)
price=get('revisions',R+'revision_cases','group case ticker filing_date start_long end_main actual filed updated filed_blend simple_mean blend')
raw=load(root/'analysis/timing.csv')
b=[]
for group,name,n in [('prior49','Historical Dow',49),('FY2026','Next Dow',7),('external','External archive',143),('new_dates','Later external',25),('calendar','Calendar controls',72)]:
    z=select(price,group=group)
    assert len(z)==n
    for k in ['filed','updated','filed_blend','simple_mean','blend']:
        same(mae(z,k),select(raw,group=group)[0][k])
    b.append([name,n]+scores(z,'filed updated')+[pct(mae(z,'filed'),mae(z,'updated'))]+scores(z,'simple_mean blend')+[pct(mae(z,'simple_mean'),mae(z,'blend'))])
table('revisions_table','A price revision and a comparison at the same information date','Group & Pairs & Filing & Day 21 & Gain & Mean & Blend & Gain',b)
panel=select(load(root/'analysis/matched_prices.csv'),matched='1')
for row in panel:
    row['month']=row['filing_date'][:7];row['start']=row['start_long'];row['end']=row['end_main']
assert len(panel)==219 and block(panel)==11
print('Matched. Equal firm and month weights, then dates omitted',equal(panel,'ticker'),equal(panel,'month'),limits(panel,'block','filed_blend','blend'))
ext=select(price,group='external')
for row in ext:row.update(start=row['start_long'],end=row['end_main'])
assert block(ext)==11
print('External issuer and block deletion',*[limits(ext,k,'filed_blend','blend') for k in ('ticker','block')])
no_shock=[r for r in ext if not r['start']<='2025-04-09'<=r['end']]
print('Removing 9 April windows',len(no_shock),pct(mae(no_shock,'filed_blend'),mae(no_shock,'blend')))
bands=get('ranges',R+'intervals','case ticker group actual method nominal low high n_errors forecast',lambda r:r['group']=='external' and r['task']=='update')
c=[]
for x in ['0.8','0.9']:
    for model in ['incumbent','blend']:
        z=select(bands,method=model,nominal=x)
        assert {r['case'] for r in z}=={r['case'] for r in ext} and len(z)==143
        for r in z:
            w=select(ext,case=r['case'])[0]
            same(w['actual'],r['actual']);same(w['updated' if model=='incumbent' else 'blend'],r['forecast'])
            assert float(r['low'])<=float(r['high']) and int(r['n_errors'])>=100
        lo=sum(float(r['low'])>float(r['actual']) for r in z);hi=sum(float(r['high'])<float(r['actual']) for r in z)
        c.append(['Regression' if model=='incumbent' else 'Blend',str(int(float(x)*100))+r'\%',143-lo-hi,lo,hi,f'{100*(143-lo-hi)/143:.1f}'+r'\%',f"{100*(mean(z,'high')-mean(z,'low')):.2f}"])
table('ranges_table','Realized coverage of 143 day-21 external forecasts','Model & Target & Inside & Below & Above & Coverage & Width',c)
h=load(src/'conditional.csv')
u=get('new_cutoffs','fy2026_validation/output/sensitivity_predictions','ticker short price conditional gate_16 gate_18 gate_20 gate_22 gate_24 gate_linear gate_inverse gate_always verdict_only')
assert len(u)==9
b=[]
for oldkey,newkey,label in [('always','always','Always'),('lt16','16','Below 16'),('lt18','18','Below 18'),('lt20','20','Below 20'),('lt22','22','Below 22'),('lt24','24','Below 24'),('linear15to25','linear','Linear'),('inverse20','inverse','At least 20')]:
    row=select(h,training='rolling',rule=oldkey,subset='all')[0]
    assert int(row['n'])==49
    before=float(row['price_mae']);after=float(row['mae'])
    same(rate(before,after),row['pct'])
    p=mae(u,'price','short');q=mae(u,'gate_'+newkey,'short')
    b.append([label,int(row['applied']),num(after),pct(before,after),sum(float(t['price'])!=float(t['gate_'+newkey]) for t in u),num(q),pct(p,q)])
print('New decision only',num(mae(u,'verdict_only','short')),pct(p,mae(u,'verdict_only','short')))
table('regimes_table','Alternative VIX rules on the original and subsequent Dow cases','Rule & Active$_{49}$ & MAE$_{49}$ & Gain$_{49}$ & Active$_9$ & MAE$_9$ & Gain$_9$',b)
m=get('voted_forecasts',F+'matched_cases','task window anchor ticker case asof start end train_n latest_train decision_match reference actual original prior local mean unanimous',lambda r:(r['task'],r['window'],r['anchor']) in [('relative','first','price'),('total','later','price'),('total','refresh','price'),('down','refresh','price'),('down','refresh','mix'),('down','refresh','rolling')])
b=[]
for task,win,key,name in [('relative','first','price','First, filing'),('total','later','price','Total, filing'),('total','refresh','price','Total, update'),('down','refresh','price','Down, regression'),('down','refresh','mix','Down, blend'),('down','refresh','rolling','Down, rolling')]:
    z=select(m,task=task,window=win,anchor=key)
    assert len(z)==(9 if win=='first' else 7)
    for r in z:
        assert r['latest_train']<r['asof']<r['start']<=r['end']
        same(st.mean(float(r[k]) for k in ['original','prior','local']),r['mean'])
        same(r['unanimous'],r['mean' if r['decision_match']=='1' else 'reference'])
    b.append([name,len(z)]+scores(z,'reference original prior local mean unanimous')+[pct(mae(z,'reference'),mae(z,'unanimous'))])
table('votes_table','The same next Dow filings under three separate readings','Target & Pairs & Base & First & Second & Third & Mean & Rule & Gain',b)
assert block(z)==2
print('Next omission',*[limits(z,k,'reference','unanimous') for k in ['ticker','block']])
print('Seven-case results',b[-1])
print('Verified the additional main-text exhibits.')

