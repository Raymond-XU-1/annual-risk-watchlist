"""Reconstruct the main results by observation, with independent cohort checks."""
from pathlib import Path
from collections import Counter
from statistics import mean
import csv, math, sys, hashlib
from itertools import product
root=Path(__file__).resolve().parents[1]
src=root/'study'
def read(n):
    with ((root if '/' in n else src)/(n+'.csv')).open(encoding='utf8',newline='') as f:
        return list(csv.DictReader(f))
def choose(data,**kw):
    rows=[r for r in data if all(r[k]==v for k,v in kw.items())]
    assert rows,kw
    return rows
def filt(data,**kw):
    z=choose(data,**kw)
    assert len(z)==1,(len(z),kw)
    return z[0]
def tick(z): return {r['ticker'] for r in z}
def mae(rows,k):return 100*mean(abs(float(r[k])-float(r['actual'])) for r in rows)
def r2(rows,k):
    s=lambda col:sum((float(r[col])-float(r['actual']))**2 for r in rows)
    return 1-s(k)/s('reference')
def f(x):return format(float(x),".3f")
def pct(x,y):return 100*(x-y)/x
def ratio(x,y):return f'{pct(x,y):.2f}'+r'\%'
def form(row,keys,emph=True):
    vals=[mae(row,k) for k in keys]
    return [r'\st{'+f(a)+'}' if emph and a==min(vals) else f(a) for a in vals]
def out(name,title,cols,h,b,small=True):
    assert all(len(line)==len(cols) for line in b),name
    assert len(h.split('&'))==len(cols),name
    lines=[('\\smalltbl' if small else '\\tbl')+'{'+title+'}{'+cols+'}{'+h+'}{']
    lines+=[' & '.join(map(str,line))+r'\\' for line in b]
    (src/(name+'.tex')).write_text('\n'.join(lines)+'}\n')
def match(a,b,tol=1e-8):assert abs(float(a)-float(b))<tol,(a,b)
for item in read('provenance'):
    assert len(read(item['extract'][:-4]))==int(item['included_rows'])
    if '--project' in sys.argv:
        path=Path(sys.argv[sys.argv.index('--project')+1])/item['source_relative_to_private_project']
        assert hashlib.sha256(path.read_bytes()).hexdigest()==item['source_sha256'],path
hist=read('history')
reg=choose(read('analysis/register'),cohort='Dow')
assert {r['case']:r['label'] for r in hist}=={r['case']:r['label'] for r in reg}
assert len(tick(hist))==30 and Counter(r['label'] for r in hist)==dict(yes=55,no=51,review=13)
assert Counter(int(r['stage']) for r in reg)=={0:64,1:10,2:15,3:30}
for dataset,first,second,agree,n in [('rechecks','first','second',15,24),('sensitivity_read','original','second',14,16)]:
    z=read(dataset)
    assert len(z)==n and sum(r[first]==r[second] for r in z)==agree
    p=sum(sum(r[first]==v for r in z)*sum(r[second]==v for r in z) for v in ('yes','no','review'))/n**2
    print(dataset,agree,n,'kappa',round((agree/n-p)/(1-p),4))
z=[r for r in read('rechecks') if 'review' not in (r['first'],r['second'])]
assert len(z)==17 and sum(r['first']==r['second'] for r in z)==14
rank=read('rankings')
z=choose(rank,sample='all_prior')
later=[r for r in z if r['filed']>='2025']
assert len(later)==49 and len(tick(later))==30
keys='price original change_volume independent_text'.split()
def top(data,k,n,unique=False):
    seen=set()
    rows=[]
    for r in sorted(data,key=lambda r:(-float(r[k]),r['case'])):
        if unique and r['ticker'] in seen:continue
        rows.append(r);seen.add(r['ticker'])
        if len(rows)==n:break
    assert len(rows)==n
    return sum(r['label']=='yes' for r in rows)
def auc(rows,k):
    a=[float(r[k]) for r in rows if r['label']=='yes']
    b=[float(r[k]) for r in rows if r['label']=='no']
    return mean((x>y)+.5*(x==y) for x,y in product(a,b))
b=[]
for label,data,n,u in [('Full ranks',choose(rank,sample='all_full'),20,False),('Definite only',choose(rank,sample='binary_full'),20,False),('Earlier ranks',z,20,False),('Later test',later,20,False),('One per issuer',later,20,True),('Filed in 2025',[r for r in later if r['filed']<'2026'],10,False)]:
    assert len(tick(data))==30
    b.append([label,len(data),n]+[top(data,k,n,u) for k in keys])
assert b[3][3:]==[10,10,14,16] and b[4][3:]==[8,10,14,13]
out('static','Positive decisions recovered when the complete list is visible','lrrrrrr','Ranking sample & Pairs & Slots & Price & Original & Count & Content',b)
print('AUC',[f(auc(later,k)) for k in keys])
five=read('five_models'); small=read('small')
keys=['A','B','C','Label','D']
windows=['1_21','22_63'];rules=['Q','Blend','Year','Robust']
pools=[];b=[];c=[]
for w,n,mm,rule,lab in zip(windows,[98,95],[75,68],['Robust','Q'],['1--21','22--63']):
    base=choose(five,window=w,rule=rule)
    pools.append(base)
    assert len(base)==len(set(r['case'] for r in base))==n and len(tick(base))==30
    expected=set()
    for r in hist:
        if r['eligible']!='1':continue
        end='end_short' if w=='1_21' else 'end_main'
        train=[i for i in hist if i['eligible']=='1' and i[end]<r['filed']]
        if len(train)<8 or len({i['event'] for i in train})<2:continue
        expected.add(r['case'])
        a=filt(base,case=r['case'])
        assert int(a['n_training'])==len(train) and a['latest_outcome']==max(i[end] for i in train)
    assert expected=={r['case'] for r in base}
    for p in ['Q','Robust']:
        subset=choose(small,window=w,rule=p)
        assert all(r['latest_outcome']<r['filed'] for r in subset)
        assert len(tick(subset))==25 and len(subset)==5*mm
        q=[choose(subset,model=key) for key in keys]
        assert all({(r['case'],r['actual']) for r in z}=={(r['case'],r['actual']) for r in q[0]} for z in q)
        v=[mae(z,'prediction') for z in q]
        b.append([lab,p,mm]+[r'\st{'+f(x)+'}' if x==min(v) else f(x) for x in v])
        print('25',lab,p,'D',f(r2(q[-1],'prediction')),f(v[-1]))
    for p in rules:
        z=choose(five,window=w,rule=p)
        assert len(z)==n and {r['case'] for r in z}==expected
        c.append([lab,p,n]+form(z,keys))
out('nov','Price history and filing information on the original 25 companies','llrrrrrr','Days & Prices & Pairs & A & B & C & Label & D',b)
out('grid','All 30 companies, with the price history held fixed within each row','llrrrrrr','Days & Prices & Pairs & A & B & C & Label & D',c)
b=[]
for k,lab in zip(keys,['A. Prices','B. A plus text','C. B plus order','B plus decision','D. B plus evidence']):
    row=[lab]
    for z in pools:row.extend([f(mae(z,k)),f(r2(z,k)),ratio(mae(z,'A'),mae(z,k)) if k!='A' else '--'])
    b.append(row)
out('baselines','Matched changes relative to price model A on the full Dow roster','lrrrrrr',r'Method & MAE$_{1}$ & $R^2_1$ & Gain$_1$ & MAE$_{2}$ & $R^2_2$ & Gain$_2$',b)
print('full',b)
b=[];stock=sorted(tick(hist));win=[0,0]
for t in stock+['Pooled']:
    row=[t]
    for j,z in enumerate(pools):
        obs=z if t=='Pooled' else choose(z,ticker=t)
        row+=[len(obs)]+form(obs,['A','B','D'],False)
        if t!='Pooled':win[j]+=mae(obs,['D','B'][j])<mae(obs,'A')
    b.append(row)
out('company','Company MAE by target for three matched information sets','lrrrrrrrr',r'Stock & $n_1$ & A$_1$ & B$_1$ & D$_1$ & $n_2$ & A$_2$ & B$_2$ & D$_2$',b)
print('Issuer wins',win)
tr=read('trials');scores=read('mae_grid')
b=[];q=[]
for w,z,ref,best,alternate in zip(['short','medium'],pools,['old_D','old_B'],['win126_event20','multi'],['win126','multi_event20']):
    rows=choose(tr,window=w);g=choose(scores,window=w);lab='1--21' if w=='short' else '22--63'
    assert len(rows)==len(z) and len(g)==471 and len(choose(read('search'),window=w))==468
    for r in rows:
        old=filt(z,case=r['case'])
        for k in ['A','B','D']:match(old[k],r['old_'+k])
        match(old['actual'],r['actual'])
        assert r['latest_training']<r['filed'] and r['grid_end']<r['filed']
    for key in list(rows[0])[7:]:
        if key in ('latest_training','n_training','grid_end','priority'):continue
        saved=filt(g,model=key)
        match(mae(rows,key),saved['mae']);match(r2(rows,key),saved['r2'])
    assert min(g,key=lambda r:float(r['mae']))['model']==best
    for k,name in zip([ref,'win126' if w=='short' else 'multi','win126_event20' if w=='short' else 'multi_event20'],['Earlier '+ref[-1],('Clipped returns' if w=='short' else 'Log regression'), 'With event flags']):
        b.append([lab,name,len(rows),f(mae(rows,k)),f(r2(rows,k)),ratio(mae(rows,ref),mae(rows,k)) if k!=ref else '--'])
    for part,data in [('All',rows),('From 2025',[r for r in rows if r['filed']>='2025'])]:
        names=['earlier_choice','earlier_choice_T80','earlier_choice_D80']
        gate=[dict(r,policy=r[names[2] if float(r['priority'])>=.8 else names[1]]) for r in data]
        q.append([lab,part,len(data)]+form(data,names,False)+[f(mae(gate,'policy')),sum(float(r['priority'])>=.8 for r in gate)])
        if part=='All':match(mae(gate,'policy'),filt(read('load_rule'),window=w,min_score='0.8')['MAE'])
    print(w, f(filt(read('search'),window=w,method=best)['p_max']))
out('trial','Best observed combinations and their matched price controls','llrrrr',r'Days & Specification & Pairs & MAE & $R^2$ & Gain vs.\ earlier',b)
out('rolling','Choosing a price model from outcomes already observed','llrrrrrr','Days & Filings & Pairs & Price & Text & Both & Routed & Reads',q)
print('trial',b,'rolling',q)

assert Counter(r['decision'] for r in read('msft'))==dict(no=12,review=2)
early=read('early_list')
for v,k in [(early,'text_score'),([r for r in early if r['past_text_score']],'past_text_score')]:
    print('Pilot',len(v),len(tick(v)),[(top(v,i,20),f(auc(v,i))) for i in (k,'trailing_vol')])
laterp=read('later')
assert {r['case'] for r in later}=={r['case'] for r in laterp}
b=[]
for k,label in zip(['carry','','_terms','_order','_labels','_events','_full','_judged','_revised'],['Carry forward','Prices','Text','Text and order','Decision indicators','Event evidence','Text and events','Revised events','Text and revised events']):
    row=[label]
    for task in ('short','medium','update'):
        z=choose(laterp,task=task,mode='rolling')
        assert len(z)==49 and len(tick(z))==30
        col='reference' if k=='carry' else 'incumbent'+k
        row.extend([f(mae(z,col)),f(r2(z,col))])
    b.append(row)
out('later','Historical evaluation on the same 49 pairs, including six Review cases','lrrrrrr',r'Information & MAE$_1$ & $R^2_1$ & MAE$_2$ & $R^2_2$ & MAE$_u$ & $R^2_u$',b)
print('49',b)
b=[]
for mode,lab in [('rolling','Rolling'),('frozen','Fixed training'),('gap30','30-day gap'),('leave_issuer','Other issuers')]:
    z=choose(laterp,mode=mode,task='short')
    v=[]
    for rule in ['always','lt16','lt18','lt20','lt22','lt24','inverse20']:
        k=filt(read('conditional'),training=mode,rule=rule)
        check=[dict(x,mix=x['incumbent_events'] if rule=='always' or (float(x['previous_vix'])>=20 if rule=='inverse20' else float(x['previous_vix'])<int(rule[-2:])) else x['incumbent']) for x in z]
        match(k['mae'],mae(check,'mix'))
        v.append(f(k['mae']))
    b.append([lab]+v)
out('thresholds','First-month MAE by previous VIX close and estimation rule','lrrrrrrr',r'Training & All & $<16$ & $<18$ & $<20$ & $<22$ & $<24$ & $\geq20$',b)
wide=read('large');prices=read('analysis/matched_prices')
b=[];c=[]
for t,task in [('total','Total'),('down','Downside')]:
    for origin,clock in [('later','Filing'),('refresh','Day 21')]:
        z=choose(wide,task=t,origin=origin)
        assert len(z)==219 and len(tick(z))==91 and len({r['case'] for r in z})==219
        assert all(r['asof']<r['start']<=r['end'] for r in z)
        assert all(bool(x['decision'])==(x['cohort']!='History') for x in z)
        assert {(r['ticker'],r['filed']) for r in z}=={(r['ticker'],r['filing_date']) for r in prices if r['matched']=='1'}
        b.append([task,clock,len(z),f(mae(z,'vix_model')),f(mae(z,'text')),ratio(mae(z,'vix_model'),mae(z,'text'))])
        for group,sub in [('All',[r for r in z if r['decision']]),('External',[r for r in z if r['cohort'] in ('Feb','Offcycle')])]:
            assert len(sub)==(111 if group=='All' else 55)
            c.append([task if task=='Total' else 'Down',clock,len(sub)]+form(sub,['vix_model','text','labels','stage','events','text_events']))
out('broad','Text versus a market benchmark on 219 matched filing pairs','llrrrr','Outcome & Origin & Pairs & Market & With text & Gain',b,False)
out('broad_ev','Incremental information on the 111 labeled pairs and 55 external pairs','llrrrrrrr','Risk & Origin & Pairs & Market & Text & Label & Stage & Event & Both',c)
print('Broad',c)
b=[]
for group,lab in [('prior49','Historical Dow'),('FY2026','Next Dow'),('external','Expanded archive'),('new_dates','Additional dates'),('all','Pooled')]:
    z=prices if group=='all' else choose(prices,group=group)
    if group!='all':
        zz=filt(read('timing_all'),group=group)
        for k in ['filed_blend','roll63','simple_mean','blend']:match(mae(z,k),zz[k])
    sub=choose(z,matched='1')
    cells=lambda d:[len(d),f(mae(d,'filed_blend')),f(mae(d,'blend')),ratio(mae(d,'filed_blend'),mae(d,'blend'))]
    b.append([lab]+cells(z)+cells(sub))
out('timing_both','Total volatility on days 22--63 with and without a document match','lrrrrrrrr',r'Panel & $n_p$ & Filing & Day 21 & Gain & $n_m$ & Filing & Day 21 & Gain',b)
print('Timing',b)
for k in ['short','medium']:
    y=choose(read('price_lock'),window=k)
    match(filt(y,model='lock_price')['mae'],filt(y,model='lock_all')['mae'])
for r in read('frozen'):
    assert int(r['apply'])==int(r['lead']==r['alpha']==r['beta'])
    assert r['last_target']<r['day21']<r['day63']
for r in read('older_votes'):
    assert int(r['unanimous'])==int(len(set(r['readings'].split('/')))==1)
    match(r['gate'],r['original' if int(r['unanimous']) else 'baseline'])
    if r['sample']=='FY26':
        z=filt(read('analysis/register'),cohort='FY26',ticker=r['case'].split('@')[0])
        assert r['readings'].split('/')==[z[k] for k in ['label','second','local_recheck']],(r,z)
print('Full results reconciliation complete. All matched comparisons passed.')
assert len(read('adjudications'))==22 and sum(int(q['changed']) for q in read('adjudications'))==7
b=[]
for key,name in [('verdict','Decision only'),('plus_financial','Add financial language'),('plus_amount','Add an amount'),('plus_adverse','Add adverse wording'),('drop_financial','Omit financial language'),('drop_amount','Omit the amount'),('drop_adverse','Omit adverse wording'),('full','All five indicators')]:
    b.append([name]+[f(filt(read('phrases'),penalty=a,rule=s,features=key)['mae']) for a in ['20','80','240'] for s in ['always','lt20']])
out('words','Which parts of the quotation contribute to the first-month result?','lrrrrrr',r'Features & All$_{20}$ & Low$_{20}$ & All$_{80}$ & Low$_{80}$ & All$_{240}$ & Low$_{240}$',b)
b=[]
for rule,label in [('always','Every filing'),('lt20','VIX below 20')]:
    for cluster in ['year','quarter']:
        p=filt(read('placebo'),rule=rule,shuffle_within=cluster)
        q=filt(read('quotes_test'),rule=rule,shuffle_within=cluster)
        assert q['draws']==p['reps']=='2000'
        b.append([label,cluster.title(),f(p['observed_gain']),f"{100*float(p['p_best_of_family']):.2f}"+r'\%',f(q['increment']),f"{100*float(q['family_tail']):.2f}"+r'\%'])
out('shuffles','Event and quotation shuffles within calendar groups','llrrrr','Application & Group & Event gain & Tail & Quote gain & Tail',b)
b=[]
for subset,lab in [('1','Includes 9 April'),('0','Other windows'),('','All observations')]:
    z=choose(read('shock'),contains_peak=subset) if subset else read('shock')
    for r in z:
        assert (r['start']<='2025-04-09'<=r['end'])==(r['contains_peak']=='1')
        match(filt(laterp,task='medium',mode='rolling',case=r['case'])['incumbent'],r['price'])
    b.append([lab,len(z),sum(float(x['price'])<float(x['actual']) for x in z)]+[f(mae(z,k)) for k in ['price','factor_iv','unavailable_future_spy']])
out('marketday','Forecast errors on days 22--63 by overlap with 9 April 2025','lrrrrr','Windows & Pairs & Under & Price & Implied & Future SPY',b)
b=[]
for name,txt in [('','Market inputs'),('_terms','Text'),('_order','Text and order'),('_labels','Decision indicators'),('_events','Event evidence'),('_full','Text and events')]:
    b.append([txt]+[f(mae(choose(laterp,mode='rolling',task=task),k+name)) for task in ['short','medium','update'] for k in ['incumbent','pool']])
out('pooled','Alternative market forecasts with the filing adjustment held fixed','lrrrrrr',r'Specification & P$_1$ & Pool$_1$ & P$_2$ & Pool$_2$ & P$_u$ & Pool$_u$',b)
b=[]
for k,txt in [('rolling','Rolling price'),('blend','Price blend'),('regression','Price regression'),('multi_vix','Market and VIX'),('embargo','Training gap'),('other_issuer','Other issuers'),('smoother_20','Penalty 20'),('smoother_240','Penalty 240')]:
    line=[txt]
    for group in ['Development','Dow','FY26']:
        if k=='multi_vix' and group=='Development':
            line+=['--','--','--'];continue
        row=filt(read('gate_stress'),variant=k,sample=group)
        old=float(row['baseline_mae']);new=float(row['model_mae'])
        match(pct(old,new),row['mae_gain'])
        line.extend([f(old),f(new),f'{pct(old,new):.2f}'])
    b.append(line)
out('agreements','Price and agreement MAE under the early sensitivity specifications','lrrrrrrrrr',r'Rule & P$_8$ & A$_8$ & \% & P$_{10}$ & A$_{10}$ & \% & P$_7$ & A$_7$ & \%',b)
b=[]
for k,txt in [('any','Count only'),('decision','Vote category'),('block','Market period'),('block_and_decision','Period and vote')]:
    row=[txt]
    for group in ['Dow','FY26']:
        x=filt(read('gate_sets'),sample=group,control=k)
        row.extend([x['choices'],x['tied_or_better']])
    b.append(row)
out('sets','How often could a different subset do as well?','lrrrr','Preserved feature & Sets (10) & As good & Sets (7) & As good',b)
b=[]
for x in read('wide_tests'):
    line=[x['task'].title(),dict(timing='Update',same_date='vs. rolling',event='Events',increment='On text')[x['test']]]
    match(pct(float(x['baseline_mae']),float(x['model_mae'])),x['mae_gain'])
    line.extend([f(x['baseline_mae']),f(x['model_mae']),f"{float(x['mae_gain']):.2f}",x['wins'],x['blocks'],f(x['holm8'])])
    b.append(line)
out('external8','Eight paired tests for the same 55 external stocks','llrrrrrr',r'Risk & Change & Base & New & Gain (\%) & Wins & Blocks & Holm $p$',b)
print('Additional tests reconciled.')

import statistics
b=[]
for label,ids in [('Original forecasts',{r['case'] for r in small if r['window']=='22_63'}),('Full roster',{r['case'] for r in hist}),('Later filings',{r['case'] for r in later})]:
    z=[x for x in read('path') if x['case'] in ids]
    assert len(z)==len(ids)
    delta=lambda k:[float(x[k])-float(x['prior']) for x in z]
    a,c=delta('first'),delta('later')
    b.append([label,len(z),sum(i<0 for i in a),f'{statistics.median(a):.2f}',sum(i<0 for i in c),f'{statistics.median(c):.2f}',sum(i<0<j for i,j in zip(a,c))])
out('direction_summary','Individual volatility relative to the 63 trading days before filing','lrrrrrr','Sample & Pairs & Below$_1$ & Median$_1$ & Below$_2$ & Median$_2$ & Reversal',b)
b=[]
for w,label in [('1-21','1--21'),('22-63','22--63')]:
    for t,task in [('firm_level','Stock'),('SPY_adjusted_change','Relative')]:
        rows=choose(read('direct'),window=w,target=t)
        b.append([label,task,84]+[f(filt(rows,model=k)['mae_pp']) for k in ('persistence','historical_mean','event_group_mean','centered_event','past_validated_event')])
        a=filt(read('mean_scores'),window=w,target=t);z=choose(read('mean_forecasts'),window=w,target=t)
        assert len(z)==103 and len({r['case'].split('-')[0] for r in z})==30
        assert all(r['last_training_outcome']<r['filed'] for r in z)
        for k in ['persistence','historical_mean','event_group_mean']:match(mae(z,k),a[k+'_mae_pp'])
        b.append([label,task,103]+[f(a[k+'_mae_pp']) for k in ['persistence','historical_mean','event_group_mean']]+['--','--'])
out('simple','Early tests of the filing decision as a forecast input','llrrrrrr','Days & Target & Pairs & Carry & Mean & By label & Centered & Selected',b)
b=[]
for w,lab in [('1-21','1--21'),('22-63','22--63')]:
    for key,name in [('round1','Size and scale'),('round2','Partial corrections'),('round3','Weighting history')]:
        z=choose(read('experiments3'),window=w) if key=='round3' else choose(read('experiments12'),round=key,window=w)
        events=[r for r in z if '_w' in r['model'] and 'control' not in r['model']]
        assert len(events)==dict(round1=36,round2=12,round3=48)[key]
        best=min(events,key=lambda x:float(x['mae_pp']))
        b.append([lab,name,len(events),f(best['baseline_mae_pp']),format(float(best['mae_pp']),'.4f'),sum(float(x['mae_change_pp'])<0 for x in events),sum(float(x['mae_change_pp'])<0 and float(x['oos_r2_vs_persistence'])>0 for x in events)])
out('ninety','Fixed event specifications in the 84-pair historical comparison','llrrrrr','Days & Variation & Tried & Carry & Lowest & Wins & Both',b)
b=[]
for w in windows:
    for t in ('level','excess'):
        z=choose(read('presentation'),window=w,target=t)
        best=min(z,key=lambda x:float(x['mae']))
        print('November',w,t,len(z),best['model'],best['mae'])
        b.append([w.replace('_','--'),'Stock' if t=='level' else 'Relative',best['n']]+[f(filt(z,model=k)['mae']) for k in ('A','B','C_content_20','B+label_20','D_evidence_20')]+[f(best['mae'])])
out('cross','Crossing the two horizons and the two targets in the presentation archive','llrrrrrrr','Days & Target & Pairs & A & B & C & Label & D & Low',b)
for group in [r for r in small if r['rule']=='Q']:
    k=filt(read('presentation'),window=group['window'],target=group['target'],model=group['original_model'])
    assert int(k['n']) in (68,75)
print('Checked early comparisons and return paths.')
b=[]
for k,n in [('price_only','Price'),('unordered_text','Text'),('text_plus_paragraph_order','Text and paragraph order'),('text_plus_heading_order','Text and heading order')]:
    row=[n]
    for h in ['paragraph','verified_headings']:
        if k=='text_plus_heading_order' and h=='paragraph':row+=['--','--'];continue
        x=filt(read('early_orders'),cohort=h,model=k)
        row+=list(map(f,[x['level_mae_pp'],x['excess_mae_pp']]))
    b.append(row)
out('ordering','Paragraph and heading placement in the earlier panels','lrrrr',r'Method & Stock$_{110}$ & Relative$_{110}$ & Stock$_{94}$ & Relative$_{94}$',b)
for r in read('presentation'):
    a=[q for q in small if q['rule']=='Q' and r['window']==q['window'] and r['target']==q['target'] and r['model']==q['original_model']]
    if a:match(mae(a,'prediction'),r['mae'])
print('All archived forecast comparisons reconciled.')
b=[]
for t in stock+['Pooled']:
    shot=choose(tr,window='short');med=choose(tr,window='medium')
    if t!='Pooled':shot=choose(shot,ticker=t);med=choose(med,ticker=t)
    b.append([t,len(shot)]+form(shot,['old_D','win126','win126_event20'],False)+[f(mae(shot,'win126')-mae(shot,'win126_event20')),len(med)]+form(med,['old_B','multi'],False))
out('gain_by_stock','Price and event adjustments for each of the 30 stocks','lrrrrrrrr',r'Stock & $n_1$ & Old D & Clip & Flags & Saved & $n_2$ & Old B & Log',b)
print('Incremental wins',sum(mae(choose(tr,window='short',ticker=t),'win126')>mae(choose(tr,window='short',ticker=t),'win126_event20') for t in stock))
b=[]
for r in read('adjudications'):
    if r['changed']=='1':
        b.append([r['case'],r['first'].title(),r['alternative'].title()])
out('changes','Sensitivity coding for the seven challenged decisions','lll','Filing pair & Original & Alternative',b)

b=[]
for suffix,description in [('', 'Prices only'),('_S20','Content, 20'),('_S80','Content, 80'),('_T20','Text, 20'),('_T80','Text, 80'),('_event20','Events, 20'),('_event80','Events, 80'),('_D20','Both, 20'),('_D80','Both, 80')]:
    line=[description]
    for horizon in ['short','medium']:
        scores={r['model']:float(r['mae']) for r in choose(read('mae_grid'),window=horizon) if not r['model'].startswith('old_')}
        names=[k for k in scores if k+'_S20' in scores]
        assert len(names)==52 and len(scores)==468
        results=[scores[k+suffix] for k in names]
        line.extend([f(min(results)),f(statistics.median(results)),sum(scores[k+suffix]<scores[k] for k in names) if suffix else '--'])
    b.append(line)
out('families','All 468 combinations per horizon, grouped by the filing correction','lrrrrrr',r'Correction & Low$_1$ & Median$_1$ & Wins$_1$ & Low$_2$ & Median$_2$ & Wins$_2$',b,False)
b=[]
for horizon in ['short','medium']:
    for k in ['year','issuer']:
        z=choose(read('orders'),window=horizon,dimension=k,operation='omit')
        vs=sorted(set(r['slice'] for r in z))
        def gains(name):return [float(filt(z,slice=c,model=name)['mae'])-float(filt(z,slice=c,model='earlier_choice_D80')['mae']) for c in vs]
        one=gains('earlier_choice');two=gains('earlier_choice_T80')
        b.append(['1--21' if horizon=='short' else '22--63',k.title(),len(vs),f(min(one)),f(max(one)),f(min(two)),f(max(two))])
out('omit','Minimum and maximum MAE savings from the rolling evidence rule','llrrrrr','Days & Omit & Runs & Price min & Price max & Text min & Text max',b)
print('Reconciled 936 specification scores and deletion comparisons.')
# Calendar-year summaries use the filing year even when the observation ends later.
year_rows=[]; by_dow=[];by_price=[];by_text=[]
for year in ['2022','2023','2024','2025','2026']:
    use=lambda items:[r for r in items if (r.get('filed') or r['filing_date']).startswith(year)]
    for horizon,z,task in [('1--21',use(pools[0]),'short'),('22--63',use(pools[1]),'medium')]:
        if not z:continue
        trial=use(choose(tr,window=task))
        assert {r['case'] for r in trial}=={r['case'] for r in z}
        cols=['win126','win126_event20'] if task=='short' else ['multi','multi_event20']
        by_dow.append([year,horizon,len(z),len(tick(z))]+form(z,['A','B','D'],False)+form(trial,cols,False))
        if task=='short':
            for m0,ref,q in [('Prior vs. new','old_D','win126_event20'),('Flags vs. price','win126','win126_event20')]:
                year_rows.append([year,m0,len(z),mae(trial,ref)-mae(trial,q)])
    obs=use(prices)
    if not obs:continue
    mat=choose(obs,matched='1')
    fixed=use(choose(wide,task='total',origin='refresh'))
    new=use(choose(wide,task='down',origin='refresh'))
    assert len(fixed)==len(mat)==len(new)
    by_price.append([year,len(obs),len(mat),len(tick(mat)),f(mae(mat,'filed_blend')),f(mae(mat,'blend')),ratio(mae(mat,'filed_blend'),mae(mat,'blend')),sum(abs(float(r['blend'])-float(r['actual']))<abs(float(r['filed_blend'])-float(r['actual'])) for r in mat)])
    by_text.append([year,len(fixed)]+form(fixed,['vix_model','text'],False)+[ratio(mae(fixed,'vix_model'),mae(fixed,'text'))]+form(new,['vix_model','text'],False)+[ratio(mae(new,'vix_model'),mae(new,'text'))])
assert sum(x[2] for x in by_price)==219 and sum(x[1] for x in by_price)==224
assert sum(x[7] for x in by_price)==142
assert sum(x[2] for x in by_dow)==193
out('dow_years','Forecast errors across filing years in the 30-company study','llrrrrrrr','Filed & Days & Pairs & Firms & A & B & D & New price & With flags',by_dow)
out('time_years','Effect of waiting for 21 trading days by filing year','lrrrrrrr','Filed & Prices & Matched & Firms & At filing & Updated & Gain & Wins',by_price)
out('text_years','Adding Item 1A to the day-21 market model by filing year','lrrrrrrr','Filed & Pairs & Total & Text & Gain & Down & Text & Gain',by_text)
with (src/'years_plot.csv').open('w',newline='') as h:
    wr=csv.writer(h,lineterminator='\n')
    wr.writerow(('year','comparison','n','gain'));wr.writerows(year_rows)
print('Annual partitions checked for 98, 95, 224 and 219 observations.')
matched=choose(prices,matched='1')
yrs=['2023','2024','2025','2026']
consistent=set.intersection(*(tick([r for r in matched if r['filing_date'].startswith(y)]) for y in yrs))
assert len(consistent)==30 and not (consistent & tick(hist))
balanced=[r for r in matched if r['ticker'] in consistent]
assert len(balanced)==120==len({(r['ticker'],r['filing_date'][:4]) for r in balanced})
assert {r['group'] for r in balanced}=={'external'}
b=[]
for y in yrs+['Pooled','Excl. 2025']:
    zz=[r for r in balanced if r['filing_date'].startswith(y) or y=='Pooled' or (y=='Excl. 2025' and not r['filing_date'].startswith('2025'))]
    bb=[r for r in wide if r['origin']=='refresh' and r['task']=='down' and (r['ticker'],r['filed']) in {(v['ticker'],v['filing_date']) for v in zz}]
    assert len(zz)==len(bb)
    b.append([y,len(zz),f(mae(zz,'filed_blend')),f(mae(zz,'blend')),ratio(mae(zz,'filed_blend'),mae(zz,'blend')),f(mae(bb,'vix_model')),f(mae(bb,'text')),ratio(mae(bb,'vix_model'),mae(bb,'text'))])
out('balanced','Thirty external issuers observed in each of four filing years','lrrrrrrr','Year & Pairs & Filing & Day 21 & Gain & Down & Text & Gain',b)
before=[r for r in matched if not r['filing_date'].startswith('2025')]
assert (len(before),f(mae(before,'filed_blend')),f(mae(before,'blend')))==(153,'6.960','6.609')
gain=lambda z:(mae(z,'filed_blend')-mae(z,'blend'))*len(z)
print('2025 share of total savings',100*(gain(matched)-gain(before))/gain(matched))
sd=[r for r in tr if r['window']=='short' and r['filed'][:4]!='2025']
assert (len(sd),f(mae(sd,'win126')),f(mae(sd,'win126_event20')))==(71,'5.139','5.221')
print('Balanced check',b[-2:])

