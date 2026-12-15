"""Generate fictional, deterministic local inputs for a smoke test. No network access."""
import csv
from datetime import date, timedelta
import math
import random


def write(path, rows):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def create(root):
    rng=random.Random(8192)
    stocks=['SIM'+str(i).zfill(2) for i in range(12)]
    filings=[]; decisions=[]
    headings=['Rising freight charges may delay deliveries to customers',
              'Component shortages can disrupt regional production and sales',
              'Changing exchange rates could reduce consolidated operating income',
              'Changes to supplier terms may increase inventory costs',
              'Service interruptions could affect the availability of online orders']
    for i,t in enumerate(stocks):
        previous=None
        for j,year in enumerate(range(2021,2026)):
            name=t+'-'+str(year)
            sequence=headings.copy()
            rng.shuffle(sequence)
            topic=f'the fictional {year} routing system at plant {i}'
            warning=f'A delay in {topic} could increase our operating costs.'
            label=('review' if (i+j)%11==0 else 'yes' if (i+2*j)%3==0 else 'no')
            prev_topic=f'the fictional {year-1} routing system at plant {i}'
            later={'yes':f'A delay in {prev_topic} resulted in additional costs of USD {i+2} million.',
                   'review':f'Our partners have discussed delays involving {prev_topic} without identifying who incurred costs.',
                   'no':f'A delay in {prev_topic} could still increase future operating costs.'}[label]
            paragraphs=[f'Our contracts with regional carriers may need revision if the expected volume of deliveries changes in district {i}.',
                        f'We rely on {3+i+j} factories for seasonal production and disruptions may affect our customers.',
                        f'We settle shipments in {3+i} currencies and exchange rates may move before payment.',
                        f'We may need to replace {2+j} suppliers and increase reserves for slow moving materials.',
                        f'Our ordering system serves {i+j+6} stores and depends on a central distribution facility.']
            lines=[]; html=[]
            for h in sequence:
                body=paragraphs[headings.index(h)]
                if h==headings[0]:body+=' '+warning+' '+later
                if h==headings[1] and (i+j)%3==0:body+=' This year we expanded our warehouse network to serve more customers.'
                lines.extend([h,body])
                html.append(f'<p><b>{h}</b></p><p>{body}</p>')
            section=f'filings/{name}.txt'; raw=f'filings/{name}.htm'
            (root/'filings').mkdir(parents=True,exist_ok=True)
            (root/section).write_text('\n'.join(lines),encoding='utf-8')
            (root/raw).write_text('\n'.join(html),encoding='utf-8')
            filings.append(dict(document=name,ticker=t,year=year,period_end=f'{year}-12-31',
                                filed=str(date(year+1,2,3)+timedelta(days=i//2)),section=section,html=raw))
            if previous:
                case=f'{t}-{year-1}-{year}'
                candidates='evidence/'+case+'.csv'
                write(root/candidates,[dict(risk='Illustrative delivery delay',decision=label,earlier_anchor=previous,
                                            later_anchor=later,reason_en='Scripted example for testing the evidence interface.')])
                decisions.append(dict(case=case,decision=label,candidates=candidates))
            previous=warning
    write(root/'filings.csv',filings)
    write(root/'decisions.csv',decisions)
    start=date(2019,1,1)
    for t in ['SPY']+stocks:
        level=100
        rows=[]
        for i in range((date(2026,7,1)-start).days):
            d=start+timedelta(days=i)
            if d.weekday()>4:continue
            level*=math.exp(rng.gauss(.0001,.009 if t=='SPY' else .015))
            rows.append(dict(date=d,adjusted_close=round(level,7)))
        write(root/'prices'/(t+'.csv'),rows)
