from trace import *
def pick(s,q):
 assert q.lower() in s.lower(),(s,q)
 w=list(re.finditer(r'\S+',s))
 pos=s.lower().index(q.lower());j=next(i for i,m in enumerate(w) if m.end()>pos)
 a=min(max(0,len(w)-19),max(0,j-6));return s[w[a].start():w[min(a+18,len(w)-1)].end()]
def lead():
 votes=[];p=load()
 for line in (D/'lead.txt').read_text().splitlines():
  part,r,note=line.split('|')
  i,v,x,y,h,l,q=part.split(' ',6);i=int(i);a,b=p[i]
  assert i==len(votes)
  votes.append(dict(case=R[i]['case'],decision=v,earlier_anchor=pick(a[int(x)],q),later_anchor=pick(b[int(y)],r),reason=note,stage=l,driver=h,amount='0'))
 assert len(votes)==len(p)
 return votes
if __name__=='__main__':
 write(D/'lead.csv',lead())
