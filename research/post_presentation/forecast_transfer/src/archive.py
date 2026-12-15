"""Map public 10-K bodies to SEC records independently of cached filenames. Local only."""
from pathlib import Path
import sys,json,csv,re,zipfile,html,hashlib,datetime as dt
from collections import defaultdict,Counter
D=Path(__file__).resolve().parents[1]/'inputs'
def clean(t):return ' '.join(html.unescape(re.sub('<[^>]*>','',t)).replace('\u200b','').replace('\xad','').split())
def ix(raw,name):
    return [clean(raw[m.end():m.end()+1800].split('</ix:nonNumeric>')[0].split('</ix:nonnumeric>')[0])[:110] for m in re.finditer('name=[\'"]dei:'+name+'[\'"][^>]*>',raw,re.I)]
def extract(raw,cik):
    body=re.sub(r'<(?:ix:header|script|style|head)\b.*?</(?:ix:header|script|style|head)>',' ',raw,flags=re.S|re.I)
    body=re.sub(r'</?(?:div|p|br|td|tr|h[1-6]|li)\b[^>]*>','\n',body,flags=re.I)
    body=html.unescape(re.sub(r'<[^>]*>','',body)).replace('\u200b','').replace('\xad','')
    t='\n'.join(z for s in body.splitlines() if (z:=' '.join(s.split())))
    pat=r'(?:^|\n)\s*(?:part i\s*)?item\s*1\s*%s\b[.:–—�\-\s]*%s'
    opens=list(re.finditer(pat%('a',r'risk\s*factors?'),t,re.I))
    closes=list(re.finditer(pat%('b',r'unresolved\s*staff\s*comments?'),t,re.I))
    if cik==827052:
        opens=list(re.finditer(r'\nRISK FACTORS\n(?=RISKS RELATING TO EDISON INTERNATIONAL)',t,re.I))
        closes=list(re.finditer(r'\nQUANTITATIVE AND QUALITATIVE DISCLOSURES ABOUT MARKET RISK\n',t,re.I))
        assert re.search(r'RISK FACTORS\s+\d+\s+Part I, Item 1A',t,re.I)
    for v in reversed(closes):
        start=max((z.end() for z in closes if z.end()<v.start()),default=0)
        o=next((z for z in opens if start<=z.start()<v.start()),None)
        if not o:continue
        a=t[o.start():v.start()].strip()+'\n'
        if len(a.split())>=800 and not re.search(r'\nitem\s*1\s*[bc]\s*[.:–—\-\s]+(?:unresolved staff comments|cybersecurity)\s*\n',a,re.I):
            return a,' '.join(o[0].split()),' '.join(v[0].split())
    return '',repr([t[i.start():i.start()+44] for i in list(re.finditer(r'\bitem\s*1\s*a\b',t,re.I))[:5]]),repr([t[i.start():i.start()+40] for i in list(re.finditer(r'\bitem\s*1\s*b\b',t,re.I))[:4]])
def write(file,rows):
    with file.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
sha=lambda b:hashlib.sha256(b).hexdigest()
def main(cache,output):
    out=output/'sections';out.mkdir(exist_ok=True,parents=True)
    rows=list(csv.DictReader(open(D/'edgar.csv')))
    by=defaultdict(list)
    for r in rows:
        if r['filed']>='2022':by[int(r['cik'])].append(r)
    assert len(by)==36
    result=[];audit=[]
    with zipfile.ZipFile(cache) as z:
        for f in sorted(z.namelist()):
            m=re.search('/([0-9]+)_(20[0-9]+)_10K.htm$',f)
            if not m or int(m[1]) not in by or int(m[2])<2020:continue
            cik=int(m[1]);b=z.read(f);raw=b.decode('utf8') if b.decode('utf8','ignore').encode('utf8')==b else b.decode('cp1252','replace')
            fact=ix(raw,'DocumentPeriodEndDate')
            ids=ix(raw,'EntityCentralIndexKey')
            form=ix(raw,'DocumentType')
            fy=ix(raw,'DocumentFiscalYearFocus')
            match=[]
            for rec in by[cik]:
                day=dt.date.fromisoformat(rec['report'])
                stamps=[re.sub(r'\W','',day.strftime(fmt)).lower() for fmt in ('%B%d%Y','%b%d%Y','%Y%m%d','%m%d%Y')]
                dayonly=[re.sub(r'\W','',day.strftime(fmt)).lower() for fmt in ('%B%d','%b%d','%m%d')]
                if any(re.sub(r'\W','',val).lower() in stamps or
                       (re.sub(r'\W','',val).lower() in dayonly and set(fy)=={str(day.year)} and
                        (day.isoformat() in raw or day.strftime('%Y%m%d') in raw)) for val in fact):
                    match.append(rec)
            if len(match)!=1 or not any(v.lstrip('0')==str(cik) for v in ids) or '10-K' not in form:
                print('MAP',cik,m[2],str(fact)[:45],ids[:1],fy[:1],form[:1],flush=True);continue
            r=match[0];t=r['ticker'];key=t+'@'+r['filed'];text,h1,h2=extract(raw,cik)
            if not text:
                print('ENDS',key,h1[:165],h2[:135],flush=True);continue
            j=dict(r,cache_member=f,html_sha=sha(b),id=key,open=h1,stop=h2,words=len(text.split()),text_sha=sha(text.encode()))
            audit.append(j)
            if not any(g['id']==key for g in result):
                (out/(key+'.txt')).write_text(text);result.append(j)
            else:assert (out/(key+'.txt')).read_text()==text
    write(output/'sources.csv',sorted(result,key=lambda r:r['id']))
    write(output/'matched_cache.csv',audit)
    print(len(result),len(audit),Counter(r['filed'][:4] for r in result))
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]))
