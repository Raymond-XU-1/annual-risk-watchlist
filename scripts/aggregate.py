"""Reduce local research exports to the fixed, unlabelled numeric tables used by Pages."""
import argparse
import csv
from collections import Counter
import json
from pathlib import Path
from statistics import fmean

METHODS=('score','volume_rank','price','original','fifo','shortest','longest')
MODES=('slots_and_words','slots_only','words_only')
COSTS=(20,40,60)


def summarize(folder):
    def rows(name,**conditions):
        with (folder/(name+'.csv')).open(encoding='utf-8-sig',newline='') as f:
            return [r for r in csv.DictReader(f) if all(r[k]==v for k,v in conditions.items())]
    def unique(z,fields):
        mapped={tuple(r[k] for k in fields.split()):r for r in z}
        if len(mapped)!=len(z):raise ValueError('Duplicate observation')
        return mapped
    def mae(z,fields):
        return [round(100*fmean(abs(float(r[k])-float(r['actual'])) for r in z),7) for k in fields.split()]
    def numeric(z,fields):
        return [int(z[f]) for f in fields.split()]
    labels=Counter(r['label'] for r in rows('analysis/register',cohort='Dow'))
    out={'labels':[labels[k] for k in ('yes','no','review')]}
    q=unique(rows('analysis/queue',judgment='label'),'mode capacity_pct method')
    out['budgets']=[[[numeric(q[m,str(b),k],'selected yes unresolved words_used') for k in METHODS]
                    for b in COSTS] for m in MODES]
    for key,w,h,rule,price in [('short','1_21','short','Robust','win126'),('later','22_63','medium','Q','multi')]:
        a=unique(rows('study/five_models',window=w,rule=rule),'case')
        b=unique(rows('study/trials',window=h),'case')
        if a.keys()!=b.keys() or any(abs(float(a[k]['actual'])-float(b[k]['actual']))>1.e-9 for k in a):
            raise ValueError('Different evaluation samples')
        out[key]=[len(a),*mae(a.values(),'A B C Label D'),*mae(b.values(),price+' '+price+'_event20')]
    all_rows=rows('analysis/matched_prices')
    matched=[r for r in all_rows if r['matched']=='1']
    count=Counter(r['ticker'] for r in matched)
    balanced=[r for r in matched if count[r['ticker']]==4]
    tasks=[unique(rows('study/large',origin='refresh',task=h),'ticker filed') for h in ('total','down')]
    for name,items in [('all',all_rows),('wide',matched),('balanced',balanced)]:
        keys=unique(items,'ticker filing_date')
        out[name]=[len(items),*mae(items,'filed_blend blend')]
        if name!='all':
            if any(set(tasks[i])!=set(unique(matched,'ticker filing_date')) for i in (0,1)):
                raise ValueError('Incorrect price and text match')
            for t in tasks:out[name]+=mae([t[k] for k in keys],'vix_model text')
    emp=[unique(rows('analysis/predictions',target='down',method=m),'case') for m in ('rolling','regression')]
    if emp[0].keys()!=emp[1].keys():raise ValueError('Unmatched external cases')
    out['transfer']=[len(emp[0]),*mae(emp[0].values(),'price full agreement'),*mae(emp[1].values(),'price full agreement cap')]
    return out


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('paper',type=Path)
    cli.add_argument('destination',type=Path)
    args=cli.parse_args()
    record=summarize(args.paper)
    with args.destination.open('x') as f:
        json.dump(record,f,allow_nan=False,indent=2)
        f.write('\n')
