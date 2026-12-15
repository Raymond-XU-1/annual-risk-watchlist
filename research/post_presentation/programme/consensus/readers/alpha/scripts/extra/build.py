from q import *
def anchor(i,side,ref):
 t=read(i)[side]
 k,h=ref.split(' ',1)
 s=cache[i][side][int(k)]
 z=s.lower().find(h.lower())
 if z==-1:raise Exception((ref,s))
 st=s[:z].rfind(' ')+1
 en=s.find(' ',z+len(h))
 if en<0:en=len(s)
 w=s.split()
 p=len(s[:st].split());r=len(s[:en].split())
 p0=max(0,p-max(0,14-r+p)//2)
 e0=min(len(w),max(p0+14,r))
 p0=max(0,min(p0,e0-14))
 slices=list(re.finditer(r'\S+',s))
 while True:
  out=s[slices[p0].start():slices[e0-1].end()]
  if t.count(out)==1 or (p0==0 and e0==len(slices)):break
  p0=max(0,p0-1);e0=min(len(w),e0+1)
 assert out in t
 if t.count(out)!=1 or len(out.split())<4:print("please inspect",i,ref,out,t.count(out))
 return out
rows=[]
for line in open('choices.txt'):
 if not line.strip() or line.startswith('#'):continue
 tag,earlier,later,reason=line.strip().split('|')
 i,mode,driver=tag.split();i=int(i)
 decision='yes' if mode[0] in '123' else 'review' if mode=='r' else 'no'
 stage=int(mode[0]) if decision=='yes' else 0
 amount=int('+' in mode)
 assert driver in 'policy legal operations commercial macro technology'.split()
 assert mode in ('1','2','3','3+','n','r')
 rows.append([cases[i]['case'],decision,anchor(i,0,earlier),anchor(i,1,later),reason,stage,driver,amount])
if __name__=='__main__':
 print(len(rows),'votes')
 assert len(set(r[0] for r in rows))==len(rows)
 if len(rows)==14:
  assert [r[0] for r in rows]==[d['case'] for d in cases]
  with open('../additional.csv','w') as f:
   writer=csv.writer(f);writer.writerow('case decision earlier_anchor later_anchor reason stage driver amount'.split());writer.writerows(rows)
  path=pathlib.Path('../additional.csv')
  digest=hashlib.sha256(path.read_bytes()).hexdigest()
  pathlib.Path('../additional.csv.sha256').write_text(digest+'  additional.csv\n')
  print(digest)
