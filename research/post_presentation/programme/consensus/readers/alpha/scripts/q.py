from scan import *
cache=pickle.load(open('cache','rb'))
def select(i,n=10,lim=360):
 a,b,out=cache[i]
 print('===',i,cases[i]['case'],len(out))
 for score,k,j,nv in out[:n]:
  s=b[k]
  if len(s)>lim:
   m=next((m for m in hit.finditer(s) if m[0].lower() not in (a[j].lower() if j>=0 else '')),None)
   z=max(0,min(m.start()-lim//2,len(s)-lim)) if m else 0
   s=('...' if z>0 else '')+s[z:z+lim]+('...' if len(s)>z+lim else '')
  print('%s/%s'%(k,j),s)
def show(i,side,q,n=99,lim=800):
 a,b,out=cache[i]
 print('---',i,side)
 for k,s in enumerate(a if side=='a' else b):
  if isinstance(q,str):
   m=re.search(q,s,re.I)
   if not m:continue
   z=max(0,min(m.start()-lim//2,len(s)-lim))
  else:
   if k not in q:continue
   z=0
  print(k,('...' if z>0 else '')+s[z:z+lim]+('...' if len(s)>z+lim else ''))
  n-=1
  if n<=0:break
def both(i,q,n=99,lim=450):
 for side in 'ab':show(i,side,q,n,lim)
def run(i,j,n=9,lim=320):
 for ix in range(i,j+1):select(ix,n,lim)
if __name__=='__main__':exec(sys.argv[1])
