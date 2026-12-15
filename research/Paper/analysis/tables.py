"""Recreate the paper tables from compact inputs. Use --refresh only in the complete project."""
from pathlib import Path
import csv,math,sys,statistics
P=Path(__file__).resolve().parent
T=P.parent/'tables'
H=P.parents[1]/'post_presentation/programme'
def load(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def read(n):return load(P/(n+'.csv'))
def write(p,rows):
    with p.open('w',newline='') as f:
        wr=csv.DictWriter(f,rows[0].keys(),lineterminator='\n')
        wr.writeheader();wr.writerows(rows)
if '--refresh' in sys.argv:
    for dest,source in {'register':'validation/filing_register','readings':'consensus/results/votes','earlier':'consensus/results/replayed','forward':'windows/calendar','external':'replication/results/external_eight','alternatives':'validation/consensus_benchmarks','allocation':'../volatility_review/output/corrected_cost/budget_assignments','sensitivity':'../risk_extensions/output/scores'}.items():
        rec=load(H/(source+'.csv'))
        if dest=='sensitivity':rec=[r for r in rec if r['task'] in ('relative','spike125','spike150','spike200','down','idio','idio126','total') and r['model'] in ('price','combined','legacy_calm','stage_only','labels','types','severity','low_penalty','high_penalty','strict','omit_issuer','embargo','text','text_plus')]
        if dest=='register':
            rec=[{k:v for k,v in x.items() if k!='watchlist'} for x in rec]
        write(P/(dest+'.csv'),rec)
def num(x,k=3):return f'{float(x):.{k}f}' if x!='' else '--'
def val(x):return f'{100*float(x):.2f}'
def sign(x,k=2):return '$'+f'{float(x):+.{k}f}'+'$' if x!='' else '--'
def vote(x):return {'yes':'Y','no':'N','review':'R','':'--'}[x]
def triple(x):return '/'.join(vote(x[k]) for k in ('lead','alpha','beta'))
def table(dest,title,fmt,head,body):
    assert len(head.split('&'))==len(fmt)
    assert all(len(x)==len(fmt) for x in body)
    data='\n'.join(' & '.join(str(v) for v in x)+r'\\' for x in body)
    out=r'\smalltbl{'+title+'}{'+fmt+'}{'+head+'}{\n'+data+'}\n'
    (T/(dest+'.tex')).write_text(out)
# Keep the filing observations fixed. Resolve directory-only links and two direct 
# document addresses via public SEC links verified against their accession numbers.
SEC_URLS = {
    "https://www.sec.gov/Archives/edgar/data/19617/000001961723000231/": "https://www.sec.gov/Archives/edgar/data/19617/000001961723000231/0000019617-23-000231-index.htm",
    "https://www.sec.gov/Archives/edgar/data/19617/000001961724000225/": "https://www.sec.gov/Archives/edgar/data/19617/000001961724000225/jpm-20231231.htm",
    "https://www.sec.gov/Archives/edgar/data/19617/000001961725000270/": "https://www.sec.gov/Archives/edgar/data/19617/000001961725000270/jpm-20241231.htm",
    "https://www.sec.gov/Archives/edgar/data/886982/000088698223000003/": "https://www.sec.gov/Archives/edgar/data/886982/000088698223000003/gs-20221231.htm",
    "https://www.sec.gov/Archives/edgar/data/886982/000088698224000012/": "https://www.sec.gov/Archives/edgar/data/886982/000088698224000012/gs-20231231.htm",
    "https://www.sec.gov/Archives/edgar/data/886982/000088698225000005/": "https://www.sec.gov/Archives/edgar/data/886982/000088698225000005/gs-20241231.htm",
    "https://www.sec.gov/Archives/edgar/data/715957/000119312526063120/d-20251231.htm": "https://www.sec.gov/Archives/edgar/data/715957/000119312526063120/0001193125-26-063120-index.htm"
}
def file(t,u):return r'\href{'+SEC_URLS.get(u,u)+'}{'+t+'}'
panel=read('register')
dow=[x for x in panel if x['cohort']=='Dow']
b=[]
for t in sorted(set(x['ticker'] for x in dow)):
    z=[x for x in dow if x['ticker']==t]
    years={int(x['case'].split('-')[-1]):x for x in z}
    keys=[file(vote(years[y]['label']),years[y]['later_url']) if y in years else '--' for y in range(2022,2026)]
    b.append([t]+keys+[max(r['filed'] for r in z),sum(int(r['scored_63']) for r in z)])
assert len(b)==30 and sum(r[-1] for r in b)==49
table('universe','The fixed roster and decisions by later record key','lcccccr','Stock & 2022 & 2023 & 2024 & 2025 & Last filing & Scored',b)
z=[r for r in panel if r['cohort']=='FY26']
b=[[file(r['ticker'],r['later_url']),r['filed'],vote(r['label']),vote(r['second']),vote(r['local_recheck']),r['stage'],r['scored_21'],r['scored_63']] for r in z]
table('next','Next annual filings from the original roster','llcccrrr','Stock & Filed & First & Second & Local & Stage & Day 21 & Day 63',b)
b=[[r['case'].split('@')[0],r['asof'],int(r['unanimous'])]+[val(r[k]) for k in ['baseline','always','selective','actual']] for r in read('earlier') if r['sample']=='FY26']
table('seven','The seven complete cases underlying the earlier consensus result','llcrrrr','Stock & Day 21 & Apply & Price & Always & Selective & Actual',b)
a=sorted(read('arrivals'),key=lambda v:(v['filed'],v['case']))
ch={(r['case'],r['method']):r['assigned'] for r in read('allocation') if r['mode']=='slots_and_words'}
for i,v in enumerate([a[:26],a[26:]],1):
    b=[[x['case'].split('-')[0],x['filed'],vote(x['label']),f"{int(x['words']):,}",num(x['score']),ch.get((x['case'],'score'),'--'),int((x['case'],'price') in ch),int((x['case'],'volume_rank') in ch)] for x in v]
    table('queue'+str(i),'Arrival sequence, observations '+('1--26' if i==1 else '27--49'),'llcrrlcc','Ticker & Arrival & Label & Words & Score & Assigned & Price & Count',b)
votes={r['case']:r for r in read('readings')}
z=[x for x in read('predictions') if x['method']=='regression' and x['target']=='down']
for co in ['Feb','Offcycle']:
    b=[]
    for r in sorted([x for x in z if x['cohort']==co],key=lambda x:(x['asof'],x['case'])):
        v=votes[r['case']]
        url=next(i['later_url'] for i in panel if i['case']==r['case'])
        b.append([file(v['ticker'],url),v['filed'][5:],r['asof'][5:],triple(v)]+[val(r[k]) for k in ('price','agreement','cap','actual')]+[sign(100*(abs(float(r['actual'])-float(r['price']))-abs(float(r['actual'])-float(r['cap']))))])
    table(co,'Downside regression, '+('February 2026' if co=='Feb' else 'June to September 2026')+' issuers','lllcrrrrr','Stock & Filed & Day 21 & Votes & Price & Agreed & Cap & Actual & Saved',b)
b=[]
v={r['case']:r for r in read('other_dates')}
for r in votes.values():
    if r['sample']=='External':continue
    k=r['case']
    b.append([{'NewDates':'Additional','Historical':'Earlier','Repaired':'Recovered'}[r['sample']],r['ticker'],r['filed'],triple(r)]+([val(v[k][t]) for t in ['price','full']]+[val(v[k]['price'] if v[k]['group']=='split' else v[k]['full']),val(v[k]['actual'])] if k in v else ['--']*4))
table('other','Additional dates with the original rolling benchmark','llllrrrr','Series & Stock & Filed & Votes & Base & Full & Agree & Actual',b)
b=[[x['ticker'],x['filed'],x['window'].replace('–','--'),x['sessions'],x['remaining'],x['scheduled_close']] for x in read('forward')]
table('calendar','Open windows as of the US close on 11 December 2026','llcrrl','Stock & Filed & Target & Observed & Left & Scheduled end',b)
z=read('queue')
name={'fifo':'Arrival','price':'Price','score':'Disclosure','original':'Prior text','volume_rank':'Changes','longest':'Longest','shortest':'Shortest'}
b=[]
for method in name:
    for mode in ['slots_only','words_only','slots_and_words']:
        v=[x for x in z if x['mode']==mode and x['method']==method and x['judgment']=='label']
        assert len(v)==3
        b.append([name[method],{'slots_only':'Slots','words_only':'Words','slots_and_words':'Both'}[mode]]+[x['yes']+'/'+x['selected'] for x in v]+[f"{int(v[1]['words_used']):,}"])
table('budgets','Positive decisions recovered per selected pair count','llcccr','Priority & Constraint & 20\\% & 40\\% & 60\\% & Words at 40\\%',b)
cohort={'Dow':'Dow','FY26':'Next Dow','Feb':'February','Offcycle':'Later'}
timing={'first':'1--21','later':'22--63','refresh':'Update'}
for task in ('down','idio','spike150'):
    z=[x for x in read('family') if x['task']==task]
    assert len(z)==12
    b=[[cohort[x['cohort']],timing[x['window']],x['n'],num(x['reference_loss'],4),num(x['model_loss'],4),sign(x['gain_pct']),x['periods'],num(x['period_flip_p'],2),num(x['holm_36'],2)] for x in z]
    table(task,'Paired results for '+{'down':'downside volatility','idio':'market-model residual volatility','spike150':'the 1.5 times volatility indicator'}[task],'llrrrrrrr','Group & Window & N & Price & Event & Gain (\\%) & Blocks & $p$ & Holm',b)
names={'rolling':'Rolling','published_price':'Regression','vix_model':'VIX','text':'Text','regression':'Regression','market':'VIX','median':'Median'}
z=read('alternatives')
b=[['Down' if x['target']=='down' else 'Total',names[x['reference']]]+[num(x[k]) for k in ['reference_mae_pp','always_mae_pp','half_mae_pp','consensus_mae_pp']]+[sign(x['gain_vs_reference_pct']),num(x['two_sided_block_p'],2)] for x in z]
table('alternatives','Same 55 cases, alternative reference forecasts','llrrrrrr','Target & Base & Price/text & Full & Half & Agreed & Gain (\\%) & $p$',b)
z=read('cap_controls')
b=[];c=[]
for t in ['down','total']:
    for m in ['rolling','regression','market','median']:
        v=[r for r in z if r['target']==t and r['method']==m]
        label=['Down' if t=='down' else 'Total',names[m]]
        b.append(label+[sign(x['gain_gate']) for x in v])
        r=v[1];assert float(r['limit'])==.10
        s=next(x for x in read('secondary') if x['target']==t and x['method']==m)
        c.append(label+[s['cap_binds'],r['wins'],r['losses'],num(r['p_by_cohort'],2),num(100*float(r['random_as_good']),3),num(100*float(s['random_period_and_label']),3)])
table('caps','Reduction in MAE against each starting point, percent','llrrrr','Target & Base & 5\\% limit & 10\\% limit & 15\\% limit & 20\\% limit',b)
table('capproof','Company outcomes and conditional allocation frequencies at the 10\\% limit','llrrrrrr','Target & Base & Bound & Wins & Losses & $p$ & Period (\\%) & Both (\\%)',c)
b=[]
for x in read('losses'):
    if x['cohort']!='All':continue
    b.append(['Down' if x['target']=='down' else 'Total',names[x['method']]]+[num(x[k]) for k in ('price','cap','trained','trained_agreement','w_min','w_max')])
table('weight','Comparison with a training-only weight, 55 companies','llrrrrrr','Target & Base & Original & 10\\% cap & Fitted & Fitted + vote & Min $w$ & Max $w$',b)
z=read('sensitivity')
b=[]
for m,lab in [('labels','Yes and Review'),('stage_only','Stage'),('severity','Stage and amount'),('types','Drivers'),('combined','Combined'),('strict','Stricter coding'),('low_penalty','Penalty 20'),('high_penalty','Penalty 240'),('omit_issuer','Omit same company'),('embargo','30-day delay'),('text','Generic text'),('text_plus','Text and events')]:
    b.append([lab]+[sign(next(r['gain_pct'] for r in z if r['model']==m and r['cohort']==g and r['task']=='down' and r['window']=='refresh')) for g in cohort])
table('variants','Adjusted downside forecasts, reduction in MAE against regression (percent)','lrrrr','Specification & Dow & Next Dow & February & Later',b)
print('Verified',len(list(T.glob('*.tex'))),'table sources.')

