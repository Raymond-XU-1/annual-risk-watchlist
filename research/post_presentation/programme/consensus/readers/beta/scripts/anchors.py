from pathlib import Path
import json, os
cuts = {int(key): pair for key,pair in json.loads(
    (Path(os.environ['WATCHLIST_ANNOTATIONS'])/'anchor_boundaries.json').read_text(encoding='utf-8')).items()}
p=Path('judgments.txt')
lines=[]
for line in p.read_text().splitlines():
 f=line.split('|')
 for j,x in enumerate(cuts.get(int(f[0]),())):
  if x:f[3+j]=x
 lines.append('|'.join(f))
p.write_text('\n'.join(lines)+'\n')
