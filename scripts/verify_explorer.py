"""Allow only fixed aggregate fields. Build or verify the standalone results page."""
import argparse
import hashlib
import json
from pathlib import Path
import math
import re

BASE=Path(__file__).resolve().parents[1]/'site'
PANELS={
 'short':(98,5.876,5.858,5.898,5.879,5.820,5.218,5.205),
 'later':(95,8.136,8.056,8.287,8.152,8.293,7.605,7.788),
 'wide':(219,9.847,8.855,9.455,9.559,7.834,7.973),
 'all':(224,9.784,8.779),
 'balanced':(120,9.809,8.773,9.349,9.440,7.099,7.191),
 'transfer':(55,10.419,10.695,10.598,8.967,8.996,8.874,8.828),
}
CHECKS=[('short',5,7,10.56),('short',6,7,.24),('later',1,2,.97),
        ('wide',1,2,10.07),('all',1,2,10.27),('balanced',1,2,10.56),('transfer',4,7,1.55)]

def require(ok,message):
    if not ok:raise ValueError(message)

def verify(data):
    require(set(data)==set(PANELS)|{'labels','budgets'},'Unexpected data fields')
    require(data['labels']==[55,51,13],'Event distribution')
    q=data['budgets']
    require(type(q) is list and len(q)==3,'Constraint count')
    for mode in q:
        require(type(mode) is list and len(mode)==3,'Capacity count')
        for policies in mode:
            require(type(policies) is list and len(policies)==7,'Policy count')
            for r in policies:
                require(len(r)==4 and all(type(a) is int for a in r),'Expected aggregate counts only')
                n,h,u,words=r
                require(0<=h<=20 and 0<=u<=6 and h+u<=n<=49 and 0<words<=1098727,'Policy range')
    require([x[1] for x in q[0][1][:3]]==[12,9,9] and [x[1] for x in q[1][1][:3]]==[15,15,11],'Budget benchmark')
    for k,t in PANELS.items():
        scores=data[k]
        require(type(scores) is list and all(type(v) in (int,float) and math.isfinite(v) for v in scores),k)
        require(tuple(round(v,3) for v in scores)==t,k+' published MAE')
    for key,before,after,gain in CHECKS:
        v=data[key]
        require(round(100*(1-v[after]/v[before]),2)==gain,key+' error change')

def render(data):
    verify(data)
    html=(BASE/'template.html').read_text(encoding='utf-8')
    require(html.count('__TOTALS__')==1,'Expected one numeric payload')
    html=html.replace('__TOTALS__',json.dumps(data,allow_nan=False,separators=(',',':')))
    require(not re.search(r'\b(?:fetch|eval|XMLHttpRequest|localStorage|sessionStorage|sendBeacon)\b|<script[^>]*\bsrc=|data:|https?://(?!github.com/)',html,re.I),'Unexpected external resource')
    return html.encode()

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('published',type=Path,nargs='?')
    parser.add_argument('--build',type=Path)
    parser.add_argument('--paper',type=Path)
    a=parser.parse_args()
    data=json.loads((BASE/'summary.json').read_text())
    page=render(data)
    if a.paper:
        from aggregate import summarize
        require(summarize(a.paper)==data,'Mismatch with local paper extracts')
    if a.build:
        with a.build.open('xb') as f:f.write(page)
    if a.published:require(a.published.read_bytes()==page,'Unexpected hosted bytes')
    print('PASS. Six forecast panels, 63 aggregate policy cells and seven paired changes.')
    print('HTML SHA-256',hashlib.sha256(page).hexdigest())
