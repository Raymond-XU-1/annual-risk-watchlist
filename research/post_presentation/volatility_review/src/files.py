from pathlib import Path
import csv,json,hashlib
HERE=Path(__file__).resolve().parents[1]
def read(p):
    with Path(p).open('r',encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write(p,rows):
    rows=list(rows)
    with p.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
def keyed(p,key='case'):return {x[key]:x for x in read(p)}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def location(p):return p/'post_presentation/evidence_lab'
def texts(p):
    src=keyed(location(p)/'inputs/sources.csv','document')
    for k,x in src.items():
        r=p/x['file']
        assert sha(r)==x['text_sha256'] and x['url'].startswith('https://www.sec.gov/')
        x['body']=r.read_text(encoding='utf-8-sig')
    assert len(src)==150
    return src
def documents(src,k):
    s,a,b=k.split('-')
    return src[s+'-'+a],src[s+'-'+b]

