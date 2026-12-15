"""Delete all later price targets or later text records and test the real-time transforms."""
from disclosures import read,save,R
from priority import columns,screens
from forecasts import decode,price
from pathlib import Path
import sys,json
def test(out):
 text=columns();full=screens(text)
 past={z['case']:z for z in full}
 cuts=sorted({z['filed'] for z in full})
 gap=0;nf=0
 for date in cuts:
  partial=[v for v in text if v['filed']<=date]
  for v in partial:
   if v['filed']==date:v['label']='review'
  for q in screens(partial):
   if q['filed']==date:
    for k in ('independent_text','original'):
     gap=max(gap,abs(q[k]-past[q['case']][k]));nf+=1
 M=[decode(x) for x in read(R/'inputs/market.csv')]
 G=[decode(x) for x in read(R/'inputs/grid.csv')]
 f=read(out/'forecasts.csv')
 px={(x['case'],x['window']):x for x in read(out/'price_grid.csv')};n=0
 for h,end in [('medium','end_main'),('short','end_short')]:
  check={r['case'] for r in f if r['window']==h}
  for date in sorted({r['filed'] for r in f if r['window']==h}):
   rows=[dict(q,medium=float('nan'),short=float('nan')) for q in M if q['filed']==date and q['case'] in check]
   hist=[q for q in G if q[end]<date]
   if not rows:continue
   predictions,info=price(rows,hist,h)
   for k,v in predictions.items():
    saved=px[k,h];assert int(saved['grid_n'])==len(hist)
    for name,x in v.items():
     e=abs(x-float(saved[name]));assert e<1e-8,(date,k,h,name)
     gap=max(gap,e);n+=1
 assert nf==222 and gap<1e-8
 return dict(status='PASS',text_scores=nf,price_forecasts=n,max_abs_delta=gap,scope='Removed later filings and masked same-day labels for both text scores. Deleted unmatured grid rows and masked current market outcomes for each price forecast. Separate refits audit residual chronology.')
if __name__=='__main__':print(json.dumps(test(Path(sys.argv[1])),indent=2))
