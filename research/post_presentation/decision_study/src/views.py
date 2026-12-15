"""Build two private offline views. Source excerpts must stay in the private project."""
from tableio import ROOT, DATA, read, index
from pathlib import Path
import hashlib, json,sys

def render(template,blob,path):
    # Prevent an embedded document from closing the script element.
    data=json.dumps(blob,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
    path.write_text((ROOT/'src'/template).read_text().replace('/*DATA*/',data),encoding='utf-8')

def make(project,tables,out):
    out.mkdir(exist_ok=True,parents=True)
    prev=project/'post_presentation/djia30_review/IEDA4000H_Experiments'
    inventory={a['document']:a for a in read(prev/'inputs/sources.csv')}
    def source(key):
        row=inventory[key]
        p=project/row['file']
        assert hashlib.sha256(p.read_bytes()).hexdigest()==row['text_sha256']
        return p.read_text(encoding='utf-8-sig')
    reg=index(read(project/'batch/results/programme_cases.csv'))
    market=index(read(DATA/'events.csv'))
    cases=[]
    for r in read(tables/'predictions.csv'):
        if r['filed']<'2025': continue
        k=r['case']; t,a,b=k.split('-')
        row=market[k]
        subset={name:r[name] for name in ('case','ticker','filed','end_short','start_long','end_main','label','score',
           'short','medium','p_short','p_medium','refresh','short_events','medium_events','stock21')}
        subset.update({n:row[n] for n in ('link','earlier_link','pre_date','changed','consequence','money')})
        atext=source(t+'-'+a);btext=source(t+'-'+b)
        quotes=read(project/reg[k]['review_folder']/'candidates.csv')
        selected=next(q for q in quotes if q['decision']==r['label'])
        assert selected['earlier_anchor'] in atext and selected['later_anchor'] in btext
        subset.update({k:selected[k] for k in ['risk','earlier_anchor','later_anchor']})
        cases.append(subset)
    schedules={}
    for x in read(tables/'dispatch.csv'):
        if int(x['read']):
            key='|'.join(x[k] for k in ('policy','quota_per_5','method'))
            schedules.setdefault(key,{})[x['case']]=[x['selected_on'],int(x['days_waited'])]
    perf=[r for r in read(tables/'performance.csv') if r['sample'] in ('later','2025','partial_2026','all')]
    assert len(cases)==49 and len(schedules)==45
    update=[r for r in read(tables/'schedule_controls.csv') if r['order']=='case_id']
    titles={'language':'Disclosure score','alarm':'Price gap','joint':'Combined rule',
            'sentence_count':'Sentence changes','agent_priority':'Agent priority'}
    assert len(update)==5 and all(int(x['updated'])==18 and int(x['n'])==45 for x in update)
    bars=[['No update',float(update[0]['filing_mae'])],['Random, expected',float(update[0]['random_mae'])]]
    bars.extend([titles[r['policy']],float(r['mae'])] for r in update)
    render('desk.html',dict(cases=cases,schedules=schedules,perf=perf,updates=bars),out/'Risk Desk.html')
    records=[];text={}
    for a in read(prev/'review/selection.csv'):
        t,old,new=a['case'].split('-')
        earlier=t+'-'+old; later=t+'-'+new
        for k in (earlier,later):text[k]=source(k)
        records.append(dict(id=a['id'],case=a['case'],earlier=earlier,later=later,
                first=a['earlier_filed'],second=a['later_filed'],link1=a['earlier_SEC'],link2=a['later_SEC']))
    render('review.html',dict(records=records,text=text),out/'Evidence Review.html')

if __name__=='__main__':
    make(*map(Path,sys.argv[1:]))
