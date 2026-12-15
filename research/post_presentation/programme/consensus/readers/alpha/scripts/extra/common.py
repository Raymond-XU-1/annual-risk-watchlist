import csv,hashlib,re,pathlib
source=(pathlib.Path(__import__('os').environ['WATCHLIST_READER_INPUT'])/'additional')
cases=list(csv.DictReader((source/'manifest.csv').open()))
def read(i):
 d=cases[i]
 p=[]
 for side in 'ab':
  f=source/d[side]
  assert f.parent==source
  by=f.read_bytes()
  assert hashlib.sha256(by).hexdigest()==d[side+'_sha']
  p.append(by.decode('utf-8'))
 return p
if __name__=='__main__':
 for i,d in enumerate(cases):
  a,b=read(i)
  print(i,d['case'],len(a),len(b),a.count('\n'),b.count('\n'))
 print(read(0)[0][:1600])
