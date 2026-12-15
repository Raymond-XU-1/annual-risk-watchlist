"""Transform public SEC rendered lines into normalized sections and candidate indices."""
from pathlib import Path
import json,csv,re,sys,hashlib
from collections import Counter
root=Path(__file__).resolve().parents[1];data=root/'inputs'
def read(p):
    with p.open(encoding='utf-8-sig',newline='') as h:return list(csv.DictReader(h))
def write(p,r):
    with p.open('w',newline='',encoding='utf8') as h:
        w=csv.DictWriter(h,fieldnames=list(r[0]));w.writeheader();w.writerows(r)
def sha(b):return hashlib.sha256(b).hexdigest()
def clean(s):
    s=re.sub(r'【\d+†([^】]*)】',r'\1',s)
    return ' '.join(s.replace('|',' ').replace('\u200b','').replace('\xad','').split())
def go(p,source,dest):
    sys.path.insert(0,str(p/'post_presentation/djia30_review/IEDA4000H_Experiments/src'))
    import disclosures as dis
    frames=[];a={};new=[];leads={}
    for r in read(data/'calendar.csv'):
        t=r['ticker'];doc=r['id']
        f=source/(doc+'.json')
        if not f.exists():raise FileNotFoundError(f)
        rows=json.loads(f.read_text());idx=[i for i,_ in rows]
        assert idx==list(range(idx[0],idx[-1]+1))
        txt=[clean(s) for i,s in rows if clean(s)]
        start=' '.join(txt[:4]);stop=txt[-1]
        b=txt[:-1];z='\n'.join(s for s in b if not re.fullmatch(r'(?:\d+|table of contents|\* \* \*|index)',s,re.I))+'\n'
        if len(idx)>2600:
            z=' '.join(z.splitlines())+'\n'
        (source/(doc+'.txt')).write_text(z)
        a[doc]=z
        frames.append(dict(r,first_line=idx[0],end_exclusive=idx[-1],start_marker="1A" if re.search(r"1[. ]*A",start[:50],re.I) else "other",end_marker="1B" if re.search(r"1[. ]*B",stop[:50],re.I) else "other",words=len(z.split()),replacement=z.count('�'),sha256=sha(z.encode())))
        if doc.endswith('-b') and t+'-a' in a:
            old=a[t+'-a']
            assert old!=z
            ft,ls=dis.compare(old,z)
            new.append(dict(case=t+'@'+r['filed'],**ft))
            leads[t]=[[int(j),s,int(ai),prior,round(float(score),4)] for score,j,s,ai,prior,*rest in ls]
    if frames:write(dest/'source_audit.csv',frames)
    if new:write(dest/'changes.csv',new)
    (source/'leads.json').write_text(json.dumps(leads))
    print(len(frames),'documents',len(new),'pairs')
if __name__=='__main__':go(*map(Path,sys.argv[1:]))

