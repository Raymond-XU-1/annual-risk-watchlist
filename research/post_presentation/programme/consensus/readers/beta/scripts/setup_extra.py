from pathlib import Path
for a,b in [('readrisk.py','readextra.py'),('brief.py','briefextra.py'),('candidates.py','candidatesextra.py'),('writevotes.py','writeextra.py')]:
 s=Path(a).read_text().replace('../source','../additional').replace('segments.pickle','extra.pickle').replace('votes.csv','additional.csv').replace('from readrisk','from readextra').replace('judgments.txt','extra_judgments.txt')
 Path(b).write_text(s)
