"""Small offline results reader with paired controls."""
from sections import read
from pathlib import Path
import json
def build(dst):
    data={}
    for r in read(dst/'scores.csv'):
        key=r['task']+'_'+r['window']
        item=data.setdefault(key,{}).setdefault(r['cohort'],{})
        item[r['model']]=[float(r['model_loss']),int(r['n']),int(r['events']) if r['events'] else None]
    cases={}
    for r in read(dst/'forecasts.csv'):
        cases.setdefault(r['task']+'_'+r['window'],[]).append([r['cohort'],r['case'],r['label'],int(r['stage']),
            *[float(r[k]) for k in ['actual','price','combined']]])
    template=Path(__file__).with_name('viewer.html').read_text()
    text=template.replace('/*SCORES*/',json.dumps(data,separators=(',',':'))).replace('/*CASES*/',json.dumps(cases,separators=(',',':')))
    (dst/'Risk_forecasts.html').write_text(text)
