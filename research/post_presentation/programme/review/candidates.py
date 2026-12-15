"""Rank review passages using only the two source sections. For close reading, not a classifier."""
from sources import *
import sys
e=re.compile(r"(?:\b(?:resulted|recorded|experienced|yielded|decreased|increased|paid|ceased|halted|terminated|suspended|lost|assessed|caused|denied|imposed|implemented|fined|incurred|reduced|negatively|adversely|harmed|impairment|negatively impacted|led to|affected|impacted|disrupted|declined|issued|materialized|settled|prohibited|losses|adverse impact|subjected|effective|completed|filed|forced|required|took effect|adopted|ordered|entered into|prohibited|adverse effect|challenged|restricted|concluded)\b|\$\s*\d)",re.I)
past=re.compile(r'\b(?:have|has|had|was|were|during|previously|recently|paid|incurred|2026|2025|due to|resulted|caused|led to|including the|experienced|since|announced)\b',re.I)
def ws(s):return set(re.findall('[a-z]{4,}',s.lower()))-set('with which that other this could have continued will were also some been their from many there such they company these include'.split())
def rank(a,b,changed):
    old=[ws(s) for s in a]
    for j,s in changed:
        if len(s)<24 or not (e.search(s) or past.search(s)):continue
        w=ws(s)
        d,i=max((2*len(x&w)/(max(len(x)+len(w),1)),i) for i,x in enumerate(old))
        pre=1 if past.search(s) else 0
        q=int(bool(e.search(s)))
        yield round(3*pre+3*q+2*(1-d)+.4*bool(re.search(r'\d{4}|\$',s))+.1*min(4,len(e.findall(s))),2),j,i,s
if __name__=='__main__':
    for t,k,_,_,f in pairs():
        matches=[x.split(':')[1:] for x in sys.argv[1:] if x.split(':')[0]==t]
        if not matches:continue
        a,b,c=scan(f); print(t)
        for arg in matches:
            if not arg or arg[0].isdigit():
                nr=int(arg[0]) if arg else 9
                for score,j,i,s in sorted(rank(a,b,c),reverse=True)[:nr]:
                    idx=max(0,(e.search(s) or past.search(s)).start()-45)
                    print(f'{j}/{i}',s[idx:idx+134])
            else:
                seq=a if arg[0]=='a' else b
                if arg[1][0].isdigit():
                    for n in arg[1].split(','):print(n,seq[int(n)][:600])
                else:
                    for j,s in enumerate(seq):
                        z=re.search(arg[1],s,re.I)
                        if z:print(j,s[max(z.start()-52,0):z.end()+82])
