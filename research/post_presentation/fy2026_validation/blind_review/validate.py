"""Validate source bytes and evidence without access to any outcomes or prior decisions."""
from pathlib import Path
import sys,csv,hashlib
sys.dont_write_bytecode=True
from check_evidence import check
root=Path(__file__).resolve().parent
def read(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def verify(t=None):
    manifest={r['ticker']:r for r in read(root/'manifest.csv')}
    if t is not None and t not in manifest:raise ValueError('Unknown issuer')
    for ticker,r in manifest.items():
        if t and t!=ticker:continue
        paths=[]
        for side in ['earlier','later']:
            file=root/'texts'/(ticker+'_'+side+'.txt')
            if hashlib.sha256(file.read_bytes()).hexdigest()!=r[side+'_hash']:raise ValueError('Input changed '+file.name)
            paths.append(file)
        if t:
            folder=root/'responses'/t
            check(paths[0],paths[1],folder)
            candidates=read(folder/'candidates.csv')
            if not candidates:raise ValueError('Empty evidence')
            label=next(x for x in ('yes','review','no') if any(y['decision']==x for y in candidates))
            if (folder/'filing_decision.txt').read_text().strip()!=label:raise ValueError('Incorrect filing-level aggregation')
            print('PASS',t,label)
            return label
    print('Sources verified for',len(manifest),'issuers.')
if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('Use --inputs or a ticker')
    verify(None if sys.argv[1]=='--inputs' else sys.argv[1])

