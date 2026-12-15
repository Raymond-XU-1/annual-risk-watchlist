"""Optional re-fetch in a new directory. Research use only."""
from pathlib import Path
import datetime as dt
import subprocess,json,time,sys,csv
from urllib.parse import urlencode
day=lambda d:int(dt.datetime.fromisoformat(d).replace(tzinfo=dt.timezone.utc).timestamp())
base='https://query1.finance.yahoo.com/v8/finance/chart/'
syms="MATX AEP AAL DAL KEX XEL R SO LUV UAL UNP CSX NSC D CAR JBHT ATO VZ EXPD NEE ALK PEG EIX LSTR ODFL FE SRE CHRW ED FDX UPS EXC JBLU DUK AWK VST".split()
out=Path(sys.argv[1])
out.mkdir(exist_ok=True)
for t in sorted(syms):
    path=out/(t+'.csv')
    if path.exists():continue
    time.sleep(.85)
    url=base+t+'?'+urlencode(dict(period1=day('2021-01-01'),period2=day('2026-12-12'),interval='1d',events='div,splits',includeAdjustedClose='true'))
    r=subprocess.run(['curl','--max-time','28','--user-agent','HKUST IEDA4000H academic research','--fail','--show-error','--silent',url],capture_output=True)
    if r.returncode:
        print(t,r.stderr.decode()[:140],flush=True)
        continue
    x=json.loads(r.stdout)['chart']['result'][0]
    assert x['meta']['symbol']==t and x['indicators']['adjclose'][0]['adjclose'] and x['meta']['currency']=='USD'
    z=[(dt.datetime.fromtimestamp(ts,dt.timezone.utc).date().isoformat(),val) for ts,val in zip(x['timestamp'],x['indicators']['adjclose'][0]['adjclose'],strict=True) if val and val>0]
    assert len(z)==len(set(d for d,v in z)) and max(z)[0]<='2026-12-11'
    with path.open('w',newline='') as f:
        csv.writer(f).writerows([('date','adjusted_close')]+z)
    print(t,len(z),z[0][0],z[-1][0],flush=True)
