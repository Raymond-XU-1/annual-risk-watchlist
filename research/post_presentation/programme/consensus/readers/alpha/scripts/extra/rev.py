from q import *
p=re.compile(r'\b(?:we (?:have|had|are now|experienced|incurred|recorded|received|agreed|paid|became|entered|were)|has|have been|required to|caused|incurred|resulted|increased|affected|impacted|decreased|imposed|ordered|began|applies to|was|were|took effect|became effective|now|subject to|experienced|entered into|recognized|authorized|obligation|obligated|mandat\w+|in effect|enacted|reduced|brought|received|shut|require[sd]|recent|triggered|filed|losses|costs|lower|paid|decline[ds]|higher)\b',re.I)
def check(i,maxnum=40,lim=200):
 a,b,out=cache[i]
 print(i,cases[i]['case'])
 num=0
 for sc,k,j,nv in out:
  s=b[k]
  m=next((m for m in p.finditer(s) if m[0].lower() not in (a[j].lower() if j>=0 else '')),None)
  if not m:continue
  if re.search(r'\b(could|would|might|may|will|if|possible)\b',s[:m.start()],re.I) and not re.search(r'\b(has|have|was|were|became|is required|did|received|increased|reduced|entered|now|202[456])\b',s,re.I):continue
  z=max(0,min(m.start()-lim//2,len(s)-lim))
  print('%d/%d'%(k,j),s[z:z+lim])
  num+=1
  if num>=maxnum:break
if __name__=='__main__':exec(sys.argv[1])
