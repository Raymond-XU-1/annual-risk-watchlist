"""Write a second AI read without opening model outputs, portfolio prices or previous labels."""
from sources import *
import sys, tempfile, os, contextlib,io
sys.path.insert(0,str(packet))
from check_evidence import check
base=Path(__file__).parent
def csvwrite(f,z):
    with f.open('w',encoding='utf-8',newline='') as h:
        w=csv.DictWriter(h,fieldnames=z[0]);w.writeheader();w.writerows(z)
def quote(s,text,idx):
    a,*b=map(int,idx.split('-'))
    y=b[0] if b else a
    pos=-1
    for k in range(y+1):
        j=text.index(s[k],pos+1)
        if k==a:start=j
        pos=j
    return text[start:pos+len(s[y])]
def create(dest):
    assert not dest.exists()
    dest.mkdir(parents=True)
    spec={}
    for line in (base/'opinions.txt').read_text().strip().splitlines():
        v=line.split('|')
        if len(v)==3:
            t,metric,_=v;spec[t]=(metric,[])
        else:spec[t][1].append(v)
    rec=[];meta=[];sources=[]
    for t,k,d1,d2,f in pairs():
        a,b,changed=scan(f)
        x,y=[i.read_text(encoding='utf-8-sig') for i in f]
        metric,selected=spec[t]
        folder=dest/t;folder.mkdir()
        zz=[];details=[]
        for i,j,ver,driver,stage,cash,name,query,why in selected:
            old=quote(a,x,i);new=quote(b,y,j)
            details.append(dict(case=k,topic=name,decision=ver,driver=driver,stage=int(stage),currency=int(cash),
                query=query,prior_line=1+x.count('\n',0,x.index(old)),current_line=1+y.count('\n',0,y.index(new))))
            zz.append(dict(risk=name,decision=ver,earlier_anchor=old,later_anchor=new,reason_en=why))
        status=next(key for key in ('yes','review','no') if any(z['decision']==key for z in zz))
        stage=max(z['stage'] for z in details)
        assert (stage>0)==(status=='yes')
        csvwrite(folder/'candidates.csv',zz)
        (folder/'filing_decision.txt').write_text(status+'\n')
        doc=[f'# {t} | Second AI reading',f'Item 1A, filed {d1} and {d2}. Both complete local extracts were scanned computationally. Targeted close reading was used on changed passages and their prior counterparts. No manual coverage claim.',f'Overall decision **{status}**. Monitor {metric.lower()}.']
        for a1,b1 in zip(zz,details):
            doc += ['## '+a1['risk'],f"Prior occurrence terms included {b1['query']}.",a1['reason_en']]
        doc+=['The exact-text checker verifies quotation identity only. The business interpretation remains open to review.']
        (folder/'review.md').write_text('\n\n'.join(doc)+'\n')
        with contextlib.redirect_stdout(io.StringIO()):check(f[0],f[1],folder)
        rec.append(dict(ticker=t,case=k,prior=d1,later=d2,decision=status,stage=stage,metric=metric,
            candidates=len(zz),exact_anchors=2*len(zz),prior_segments=len(a),current_segments=len(b),changed_segments=len(changed),
            source_a=sha(f[0].read_bytes()),source_b=sha(f[1].read_bytes())))
        meta.extend(details)
    assert len(rec)==len(spec)==16
    csvwrite(dest/'answers.csv',rec);csvwrite(dest/'passages.csv',meta)
    (dest/'frozen.sha256').write_text(''.join(sha(x.read_bytes())+'  '+str(x.relative_to(dest))+'\n' for x in sorted(dest.rglob('*')) if x.is_file()))
    print('Evidence checks',len(rec),len(meta)*2,dict(Counter(z['decision'] for z in rec)))
if __name__=='__main__':create(Path(sys.argv[1]) if len(sys.argv)>1 else base/'readings')
