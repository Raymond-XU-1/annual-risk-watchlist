"""Recompute Home Depot consolidated margins from the income statements before checking reference values."""
import argparse,re,csv,hashlib,json
from pathlib import Path
from fractions import Fraction as Q
from decimal import Decimal
from datetime import datetime,timezone
def need(x,m):
    if not x: raise ValueError(m)
def rows(p):
    with p.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def calculate(base):
    before=[]
    for year in (2022,2023):
        raw=(base/f'{year}-8.txt').read_text().splitlines()
        a=next(i for i,l in enumerate(raw) if l.strip().upper()=='CONSOLIDATED STATEMENTS OF EARNINGS' and any(k.startswith('Net sales |') for k in raw[i:i+10]))
        extract=[]
        for k in ['Net sales','Gross profit','Selling, general and administrative','Depreciation and amortization','Operating income']:
            loc=next(j for j in range(a,a+30) if raw[j].lower().startswith(k.lower()+' |'))
            f=[int(v.replace(',','')) for v in re.findall(r'\b\d[\d,]*\b',raw[loc])]
            if year==2023:need(f[1]==before[0][len(extract)],'prior-year comparative column')
            extract.append(f[0])
            print(year,'Item 8 line',loc+1,k,f[0],'million USD')
        s,g,sg,d,op=extract
        need(g-sg-d==op,'operating income crossfoot')
        before.append(extract)
    rates=[[Q(100*i,f[0]) for i in [f[1],f[2],f[3],f[4]]] for f in before]
    for i,k in enumerate(['Gross','SG&A','D&A','Operating']):
        print(k,'percent',*(f'{float(r[i]):.6f}' for r in rates),'change pp',f'{float(rates[1][i]-rates[0][i]):+.6f}')
    return before,rates
def main(base,run):
    before,rates=calculate(base)
    if not run:return
    manifest=json.loads((base/'case.json').read_text())
    files={k:base/Path(p).name for k,p in manifest['sources'].items()}
    files['kpis']=base/'kpis.csv'
    need({k:sha(v) for k,v in files.items()}==manifest['sha256'],'changed input')
    for i,r in enumerate(sorted(rows(files['kpis']),key=lambda r:r['fy'])):
        z=before[i]
        need([int(r[k]) for k in ['fy','net_sales','gross_profit','operating_income']]==[2022+i,z[0],z[1],z[-1]],'KPI mismatch')
    m=sorted(rows(run/'metrics.csv'),key=lambda r:r['fy'])
    need(len(m)==2,'two metric rows')
    for i,r in enumerate(m):
        for k,idx in [('gross_margin_pct',0),('operating_margin_pct',3)]:
            need(int(r['fy'])==2022+i and Q(Decimal(r[k]))==round(rates[i][idx],2),'margin')
    n=0
    for j,r in enumerate(rows(run/'watchlist.csv'),1):
        for f in ['prior','current','check']:
            k=r[f+'_source'];s=r[f+'_anchor']
            if not k:continue
            need(bool(s) and s in files[k].read_text(),'missing anchor')
            print('watchlist',j,k,'line',next(i for i,l in enumerate(files[k].read_text().splitlines(),1) if s in l))
            n+=1
    print('Verified two income statements, prior-year comparative column, both operating bridges, six inputs, four margins and',n,'anchors.')
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('base',type=Path)
    p.add_argument('run',type=Path,nargs='?')
    a=p.parse_args()
    main(a.base,a.run)
