"""Build and validate the local observations in each manifest batch. Never overwrite an answer."""
from source_pass import *
OUTPUT=PACK/'responses'
def spec():
    lines=[]
    for f in sorted((HERE/'decisions').glob('*.txt')):
        for l in f.read_text().strip().splitlines():
            if l.strip():lines.append(l.split('|'))
    table={}
    for l in lines:
        if len(l)==3:
            ticker,metric,issue=l;table[ticker]=dict(metric=metric,issue=issue,items=[])
        else:
            assert len(l)==9,l
            table[ticker]['items'].append(l)
    return table
def anchor(doc,token):
    i,*end=map(int,token.split('-'));j=end[0] if end else i
    tx,parts=doc;pos=0
    for k in range(1,j+1):
        q=parts[k][0];p=tx.index(q,pos)
        if k==i:start=p
        pos=p+len(q)
    return tx[start:pos],tx.count('\n',0,start)+1,tx.count('\n',0,pos)+1
def material(t,v,folder):
    meta,docs=parse(t)
    quotes=[];codes=[];reason=[]
    for i,item in enumerate(v['items'],1):
        a,b,tag,driver,stage,amount,topic,search,note=item
        yes=tag=='yes'
        assert tag in ['yes','no','review']
        assert (yes and int(stage) in (1,2,3) and driver in ('policy','legal','operations','commercial','macro','technology') and amount in ('0','1')) or (not yes and stage==amount=='0' and driver=='-')
        q,l1,l2=anchor(docs[0],a);z,r1,r2=anchor(docs[1],b)
        qs=dict(risk=topic,decision=tag,earlier_anchor=q,later_anchor=z,reason_en=note)
        quotes.append(qs)
        terms=search.split(',')
        count=['“'+s+'” ('+str(len(re.findall(re.escape(s),docs[0][0],re.I)))+')' for s in terms]
        codes.append(dict(ticker=t,candidate=i,risk=topic,decision=tag,stage=stage,driver=driver,amount=amount,metric=v['metric'],earlier_lines=f'{l1}-{l2}',later_lines=f'{r1}-{r2}',prior_hash=sha(q.encode()),new_hash=sha(z.encode())))
        reason.extend([f'## {i}. {topic}','','Decision **'+tag+'**. '+note,'',f'Prior lines {l1}–{l2}. Later lines {r1}–{r2}. Prior exact search counts for '+', '.join(count)+'.',''])
        if yes:reason.extend([f'Consequence stage **{stage}**. Primary driver **{driver}**. Explicit monetary effect **{amount}**. Monitor {v["metric"]}.',''])
    decision=next(x for x in ('yes','review','no') if any(q['decision']==x for q in quotes))
    words=[len(d[0].split()) for d in docs]
    header=[f'# {t} | Local AI reassessment','',f'Batch {meta["batch"]}. Filed {meta["earlier_filed"]} and {meta["later_filed"]}. Reporting dates {meta["earlier_period"]} and {meta["later_period"]}.','',
        'Codex, local execution on 13 December 2026. Previous project information was available in the conversation. This file is a local sensitivity reading. No new WorkSwarm or human decision was obtained.','',
        f'Filing decision **{decision}**. Monitor {v["metric"]}.','','Evidence limit. '+v['issue'],'',
        f'Both supplied Item 1A files passed SHA-256 and full computational coverage checks, with {words[0]:,} and {words[1]:,} whitespace tokens in {len(docs[0][1])} and {len(docs[1][1])} segments. {len(changed(docs))} later segments differed after normalization. Detailed reading focused on the changes, plausible disclosures of harm and prior occurrences. Search counts are literal substrings and may include repeated terms. See candidates.csv for unaltered evidence. Page markers are preserved.','']
    folder.mkdir(parents=True,exist_ok=False)
    write(folder/'candidates.csv',quotes)
    (folder/'review.md').write_text('\n'.join(header+reason)+'\n')
    (folder/'filing_decision.txt').write_text(decision+'\n')
    return codes,dict(batch=meta['batch'],ticker=t,case=t+'@'+meta['later_filed'],filing_decision=decision,stage=max(int(x['stage']) for x in codes),
        drivers=','.join(sorted(set(x['driver'] for x in codes if x['decision']=='yes'))),amount=max(int(x['amount']) for x in codes),candidates=len(codes),exact_anchors=len(codes)*2,
        prior_segments=len(docs[0][1]),later_segments=len(docs[1][1]),changed=len(changed(docs)),metric=v['metric'],unresolved=v['issue'])
def process(final=False,check=False):
    definitions=spec();labels=[];codes=[]
    with tempfile.TemporaryDirectory() as tmp:
        for m in read(PACK/'manifest.csv'):
            t=m['ticker'];dest=OUTPUT/t
            if t not in definitions:assert not final;break
            mock=Path(tmp)/t
            c,record=material(t,definitions[t],mock)
            if dest.exists():
                for f in mock.iterdir():assert (dest/f.name).read_bytes()==f.read_bytes(),t
            else:
                assert not check
                shutil.copytree(mock,dest)
            out=subprocess.run([sys.executable,'-B','validate.py',t],cwd=PACK,check=True,capture_output=True,text=True).stdout
            record['result']=out.strip().splitlines()[-1]
            print(record['result'],out.splitlines()[0])
            assert record['result']=='PASS '+t+' '+record['filing_decision']
            codes.extend(c);labels.append(record)
        if final:
            assert len(labels)==11
            files=[]
            for name,table in [('coding.csv',codes),('labels.csv',labels)]:
                f=Path(tmp)/name;write(f,table)
                if check:assert f.read_bytes()==(HERE/name).read_bytes()
                else:
                    with (HERE/name).open('xb') as h:h.write(f.read_bytes())
                files.append(HERE/name)
            files+=[HERE/'PLAN.md',HERE/'source_pass.py',HERE/'make.py',*sorted((HERE/'decisions').glob('*.txt'))]
            files+=[PACK/k for k in ('RUN_FIRST.txt','manifest.csv','rubric.json','validate.py','check_evidence.py')]
            files+=sorted((PACK/'texts').glob('*.txt'))
            files+=[OUTPUT/r['ticker']/s for r in labels for s in ('candidates.csv','review.md','filing_decision.txt')]
            lock='\n'.join(sha(f.read_bytes())+'  '+f.relative_to(HERE.parents[1]).as_posix() for f in files)+'\n'
            if check:assert (HERE/'locked.sha256').read_text()==lock
            else:
                with (HERE/'locked.sha256').open('x') as h:h.write(lock)
            print('Locked',len(codes),'candidate pairs,',len(labels),'filings.')
if __name__=='__main__':
    if not __debug__:raise SystemExit('Enable assertions.')
    process('--lock' in sys.argv or '--check' in sys.argv,'--check' in sys.argv)

