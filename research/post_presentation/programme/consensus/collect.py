"""Assemble the review packet without any reading, forecast or market fields."""
from pathlib import Path
import hashlib,csv,sys,collections
D=Path(__file__).resolve().parent
Q=D.parents[1]; F=Q/'forecast_transfer/inputs'; O=Q/'risk_extensions/inputs'
def read(f):
 with f.open(encoding='utf-8-sig',newline='') as h:return list(csv.DictReader(h))
def write(f,ls):
 with f.open('w',encoding='utf-8',newline='') as h:
  w=csv.DictWriter(h,fieldnames=list(ls[0]));w.writeheader();w.writerows(ls)
def sha(b):return hashlib.sha256(b).hexdigest()
def collect(root,first,later):
 root.mkdir(exist_ok=True,parents=True)
 a={r['id']:r for r in read(F/'sources.csv')};b={r['id']:r for r in read(O/'source_audit.csv')}
 pairs=[r for r in read(F/'eligibility.csv') if r['status']=='verified pair']
 prev=[r for r in pairs if r['filed']<'2026']
 feb=[r for r in pairs if r['filed']>='2026']
 extra=[r for r in prev if r['ticker'] in ['FDX','ATO']]
 for y in ['2023','2024','2025']:
  extra+=sorted([r for r in prev if r['ticker'] not in ['FDX','ATO'] and r['filed'].startswith(y)],key=lambda r:sha(('IEDA-date-'+r['case']).encode()))[:2]
 packet=[]
 def add(x,y,group):
  c=y['ticker']+'@'+y['filed']; row=dict(case=c,prior=x['filed'],later=y['filed'])
  for k,t in [('a',x),('b',y)]:
   src=(first if 'text_sha' in t else later)/(t['id']+'.txt')
   raw=src.read_bytes();h=sha(raw)
   assert h==t.get('text_sha',t.get('sha256'))
   name=c+'-'+k+'.txt';(root/name).write_bytes(raw)
   row[k]=name;row[k+'_sha']=h;row[k+'_source']=t['url']
  packet.append(row)
 for r in feb:add(a[r['previous']],a[r['case']],'Feb')
 for t in sorted({r['ticker'] for r in b.values()}):
  if b[t+'-b']['filed']<='2026-09-10':add(b[t+'-a'],b[t+'-b'],'Offcycle')
 assert len(packet)==55
 for r in extra:add(a[r['previous']],a[r['case']],'Dates')
 assert len(packet)==67
 write(root/'manifest.csv',packet);write(D/'manifest.csv',packet)
 print(len(packet),root,[r['case'] for r in packet[55:]])
if __name__=='__main__':collect(*map(Path,sys.argv[1:]))
