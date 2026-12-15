"""Check continuous rendered source offsets and construct the extra filing packet."""
from collect import *
import json,re
def make(raw,known,out):
 out.mkdir(exist_ok=True,parents=True)
 a={r['id']:r for r in read(F/'sources.csv')};b={r['id']:r for r in read(O/'source_audit.csv')}
 result=[];trail=[]
 for v in read(D/'intake.csv'):
  k=v['case'];t=v['ticker'];l=v['new'];path=raw/(t+'.jsonl')
  if not path.exists():continue
  z=[json.loads(w) for w in path.read_text().splitlines()];n=z[0][0]
  assert [i for i,_ in z]==list(range(n,n+len(z)))
  def clean(s):
   s=re.sub(r'【\d+†([^】]*)】',r'\1',s)
   return ' '.join(s.replace('|',' ').replace('\u200b','').replace('\xad','').split())
  first=clean(z[0][1]);last=clean(z[-1][1])
  assert ('risk factors' in first.lower() and ('unresolved' in last.lower() or (t=='CAH' and last=='Cybersecurity'))),(first,last)
  lines=[s for _,w in z[:-1] if (s:=clean(w)) and not re.fullmatch(r'(?:\d+|table of contents|\* \* \*|index)',s,re.I)]
  new=((' ' if len(z)>2600 or t=='AEP' else '\n').join(lines)+'\n').encode()
  assert len(new.split())>1500
  if l=='a':
   old=(known/(k+'-b.txt')).read_bytes() if (known/(k+'-b.txt')).exists() else (known/(t+'-a.txt')).read_bytes()
   assert sha(old)==b[t+'-a']['sha256'] and b[t+'-a']['filed']==v['later']
  else:
   old=(known/(k+'-a.txt')).read_bytes() if (known/(k+'-a.txt')).exists() else (known/(t+'@'+v['prior']+'.txt')).read_bytes()
   assert sha(old)==a[t+'@'+v['prior']]['text_sha']
  pre,post=(new,old) if l=='a' else (old,new)
  assert pre!=post
  (out/(k+'-a.txt')).write_bytes(pre);(out/(k+'-b.txt')).write_bytes(post)
  row=dict(case=k,prior=v['prior'],later=v['later'],a=k+'-a.txt',a_sha=sha(pre),a_source=v['prior_url'],b=k+'-b.txt',b_sha=sha(post),b_source=v['later_url'])
  result.append(row)
  trail.append(dict(case=k,document=l,first=n,stop=z[-1][0],start_marker=first,end_marker=last,words=len(new.split()),render_sha=sha(path.read_bytes()),text_sha=sha(new)))
  print(t,len(new.split()),new.decode().count('�'),last[:16])
 write(out/'manifest.csv',result);write(D/'supplement.csv',result);write(D/'boundaries.csv',trail)
if __name__=='__main__':make(*map(Path,sys.argv[1:]))
