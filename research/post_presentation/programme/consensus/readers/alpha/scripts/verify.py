import pathlib,csv,hashlib,collections,sys
name=sys.argv[1]
size={'votes':67,'additional':14}[name]
base=pathlib.Path(__import__('os').environ['WATCHLIST_READER_INPUT'])/('source' if name=='votes' else 'additional')
p=pathlib.Path(name+'.csv')
d=list(csv.DictReader((base/'manifest.csv').open()))
r=list(csv.DictReader(p.open()))
assert len(r)==size and len(set(x['case'] for x in r))==size and len(d)==size
assert list(r[0])=='case decision earlier_anchor later_anchor reason stage driver amount'.split()
for i,(m,x) in enumerate(zip(d,r)):
 assert x['case']==m['case']
 assert x['decision'] in ('yes','no','review')
 assert x['stage'] in '123' if x['decision']=='yes' else x['stage']=='0'
 assert x['amount'] in ('0','1') and (x['amount']=='0' or x['stage']=='3')
 assert x['driver'] in ('legal','policy','commercial','operations','macro','technology') and len(x['reason'])>30
 for l,t in zip('ab',['earlier','later']):
  f=base/m[l]
  assert f.parent==base
  raw=f.read_bytes()
  assert hashlib.sha256(raw).hexdigest()==m[l+'_sha']
  quote=x[t+'_anchor']
  assert raw.decode().count(quote)==1 and len(quote.split())>=4
 print(i,x['case'],x['decision'],x['stage'],x['earlier_anchor'],'→',x['later_anchor'])
digest=hashlib.sha256(p.read_bytes()).hexdigest()
assert digest==pathlib.Path(name+'.csv.sha256').read_text().split()[0]
print(digest,collections.Counter(x['decision'] for x in r),collections.Counter(x['stage'] for x in r))
