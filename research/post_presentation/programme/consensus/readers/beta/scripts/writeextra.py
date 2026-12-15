from readextra import M,D
import pickle,sys,hashlib,csv,re,collections
from pathlib import Path
db=pickle.load(open('extra.pickle','rb'))
def quote(s,id):
 spec,_,finish=id.partition('#');j,_,start=spec.partition('.'); line=s[int(j)]
 if start:
  off=line.lower().index(start.lower())
 else:off=0
 match=list(re.finditer(r'\S+',line[off:]))
 end=line[off:].lower().index(finish.lower())+len(finish) if finish else len(line)-off
 txt=line[off:off+end]
 assert len(re.findall(r"\b\w+\b",txt))>=4,(txt,id)
 return txt
rows={}
for line in Path('extra_judgments.txt').read_text().splitlines():
 if not line.strip():continue
 i,score,driver,x,y,why=line.split('|'); i=int(i)
 assert i not in rows
 (a,b),d=db[i-1]
 ak,bk=quote(a,x),quote(b,y)
 vote='review' if score=='?' else 'no' if score=='0' else 'yes'
 stage=int(score[0]) if vote=='yes' else 0
 amount=int(score.endswith('$'))
 assert driver in 'policy legal operations commercial macro technology'.split()
 assert stage in range(4) and (not amount or vote=='yes')
 assert ak in (D/M[i-1]['a']).read_text() and bk in (D/M[i-1]['b']).read_text()
 rows[i]=[M[i-1]['case'],vote,ak,bk,why,stage,driver,amount]
 if 'print' in sys.argv or str(i) in sys.argv:print(i,vote,ak,'->',bk)
with open('additional.csv','w',newline='') as f:
 w=csv.writer(f);w.writerow('case,decision,earlier_anchor,later_anchor,reason,stage,driver,amount'.split(','))
 for k in sorted(rows):w.writerow(rows[k])
print(len(rows),collections.Counter(r[1] for r in rows.values()))
if len(rows)==len(M):
 assert list(range(1,len(M)+1))==sorted(rows)
 assert [r[0] for r in csv.reader(open('additional.csv'))][1:]==[p['case'] for p in M]
 dig=hashlib.sha256(Path('additional.csv').read_bytes()).hexdigest()
 Path('additional.csv.sha256').write_text(dig+'  additional.csv\n')
 print(dig)
