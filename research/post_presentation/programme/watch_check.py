"""Run the preserved Skill checker in an isolated copy with restored, verified inputs."""
from ledger import *
def verify():
    if not __debug__:raise ValueError('Enable Python checks.')
    root=POST/'djia30_review/IEDA4000H_Experiments/fresh'
    with tempfile.TemporaryDirectory() as tmp:
        stage=Path(tmp)
        case=stage/'inputs/HD-2022-2023'
        shutil.copytree(POST/'fresh_run/inputs/HD-2022-2023',case)
        shutil.copytree(root/'scripts',stage/'scripts')
        def job(*cmd):
            return subprocess.run([sys.executable,'-B',*cmd],check=True,text=True,stdout=subprocess.PIPE,cwd=stage).stdout.strip()
        print(job(stage/'scripts/self_test.py').splitlines()[-1])
        for name,num,quotes in [('HD-2022-2023',9,22),('independent-HD',4,12)]:
            saved=root/'runs'/name
            res=job(stage/'scripts/check.py',case/'case.json',saved,'--require-baseline')
            assert f'{num} watchlist entries, {quotes} exact anchors, 4 annual metric values verified.' in res
            lines=job(root/'verify_filings.py',case,saved)
            assert f'four margins and {quotes} anchors.' in lines
            print(name,res,lines.splitlines()[-1])
if __name__=='__main__':verify()

