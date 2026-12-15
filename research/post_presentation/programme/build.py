"""Single entry point for the integrated offline desk. Original data stays frozen."""
import argparse,fcntl,os,sys,json,subprocess,tempfile,hashlib
from measure import *
import ledger
def check_inputs():
    files=rows(HERE/'validation/replays.csv')
    assert len(files)==248
    for v in files:
        assert digest(P/v['source'])==v['snapshot_sha256'],v['source']
        assert float(v['max_abs_diff'])<1.e-9
    for v in rows(HERE/'validation/section_checks.csv'):
        assert digest(P/v['source'])==v['sha256'],v['source']
    for x in (E/'output',T/'output'):
        name='pending.csv' if x==E/'output' else 'frozen_pending.csv'
        assert digest(x/name)==(x/'pending.sha256').read_text().split()[0]
    for s,h in json.loads((HERE/'windows/summary.json').read_text())['price_files'].items():
        assert digest(ledger.default_price(s))==h
    return dict(files=len(files),max_diff=max(float(x['max_abs_diff']) for x in files))
def export(d,folder):
    out=folder/'post_presentation/programme/validation';out.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as local:
        proof=Path(local)/'verified.json'
        subprocess.run([sys.executable,'-B',HERE/'local_run/bridge.py',proof]+(['--full'] if '--full' in sys.argv else []),check=True)
        d['local']=json.loads(proof.read_text())
        results=Path(local)/'replication.json'
        subprocess.run([sys.executable,'-B',HERE/'replication/audit.py','--out',results]+(['--full'] if '--full' in sys.argv else []),check=True)
        d['replication']=json.loads(results.read_text())
        checked=Path(local)/'consensus.json'
        subprocess.run([sys.executable,'-B',HERE/'consensus/verify.py','--out',checked]+(['--full'] if '--full' in sys.argv else []),check=True)
        d['consensus']=json.loads(checked.read_text())
        subprocess.run([sys.executable,'-B',HERE/'check_consensus_benchmarks.py'],check=True)
        d['consensus']['benchmarks']=rows(HERE/'validation/consensus_benchmarks.csv')
        assert len(d['consensus']['benchmarks'])==8
        for row in d['consensus']['votes']:
            if row['sample']=='External':
                assert d['cases'][row['case']]['label']==row['lead']
        for r in d['replication']['cases']:
            assert r['case'] in d['cases'] and r['decision']==d['cases'][r['case']]['label']
    for x in d['local']['readings']:
        if x['ticker']=='HD':
            assert x['case'] not in d['cases'] and x['issuer_fy']=='2025'
        else:
            v=d['cases'][x['case']]
            assert x['original']==v['label'] and v['cohort']=='FY26'
        assert x['prior']==next(r['second'] for r in d['readings'] if r['case']==x['case'])
    d['pending']=rows(HERE/'windows/calendar.csv')
    meta=json.loads((HERE/'windows/summary.json').read_text())
    assert len(d['pending'])==9 and meta['pending']==9 and meta['newly_complete']==0 and meta['matched_estimates']==21
    assert len({v['case'] for v in d['forecasts'] if v['actual']==''})==5
    assert len({v['case'] for v in d['corrections']})==21
    write(out/'source_paths.csv',d.pop('corrections'))
    write(out/'timing.csv',d['timing'])
    write(out/'filing_register.csv',[dict(pick(x,'case ticker cohort filed label stage n_positive cash_amount weak'),prior=x['sources'][0]['filed'],
            local_recheck=next((r['local'] for r in d['local']['readings'] if r['case']==x['case']),''),
            earlier_url=x['sources'][0]['link'],later_url=x['sources'][1]['link'],watchlist=x.get('watch',''),
            second=next((r['second'] for r in d['readings'] if r['case']==x['case']),''),scored_21=int(bool(x['day21']) and x['case'] in {a['case'] for a in d['forecasts']}),
            scored_63=int(bool(x['day63']) and x['case'] in {a['case'] for a in d['forecasts']})) for x in d['cases'].values()])
    doc=json.dumps(d,ensure_ascii=False,allow_nan=False,separators=(',',':')).replace('<',r'\u003c').replace('&',r'\u0026')
    js='\n'.join((HERE/s).read_text() for s in ['app.js','local_run/view.js','replication/robustness.js','consensus/view.js','analysis.js'])
    page=(HERE/'desk.html').read_text().replace('__APP__',js).replace('__DATA__',doc)
    assert json.loads(page.split('type="application/json">')[1].split('</script>')[0])==d
    (folder/'Filing Risk Review.html').write_text(page)
    # Legacy bookmarks resolve to the one source of truth. The fallback works with scripting off.
    (folder/'Results Overview.html').write_text('<!doctype html><html lang="en"><meta charset="utf-8"><title>Results overview</title><meta http-equiv="refresh" content="0;url=Filing%20Risk%20Review.html#overview"><a href="Filing%20Risk%20Review.html#overview">Open the integrated results</a></html>\n')
    audit=dict(snapshot='14 December 2026',consensus=d['consensus']['meta'],market_cut=meta['as_of'],status='PASS',verified_replay=d['audit'],
        historical_panel=dict(issuers=30,original_documents=125,recovered_documents=25,label_pairs=120,excluded_gap=1,initial=70,scored=49),
        archive_unchanged='Presentation results retain their own 25-issuer sample and methods.',
        all_pairs=len(d['cases']),unique_issuers=len(set(x['ticker'] for x in d['cases'].values())),evidence=d['sourceCounts'],
        forecasts_by_group=d['nCases'],recomputed_score_rows=len(d['scores']),models=len(d['models']),
        graded_rows=sum(x['actual']!='' for x in d['forecasts']),locked_rows=sum(x['actual']=='' for x in d['forecasts']),
        cross_study_forecast_matches=d['transferChecks'],triage_queues=len(d['triage']),second_reading=dict(type='AI with prior project context',
        pairs=len(d['readings']),agree=sum(int(r['agree']) for r in d['readings']),kappa=float(d['kappa']),exact_passages=sum(int(r['anchors']) for r in d['readings']),
        regression_sensitivity=1344,rolling_mean_sensitivity=444,changed_originals=0),unscored_stock_windows=len(d['pending']),
        quote_check_scope='Local historical and FY2026 texts checked at build. External sources have separate re-extraction and offset receipts.',
        local_ai_recheck=d['local']['meta'],replication=d['replication']['meta'],
        html_sha256=digest(folder/'Filing Risk Review.html'))
    (out/'checks.json').write_text(json.dumps(audit,indent=2)+'\n')
    return audit
def main():
    if not __debug__:raise RuntimeError('Do not disable assertions.')
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--full',action='store_true',help='Also replay the numerical studies and repeat the calendar boundary tests.')
    cli.add_argument('--check',action='store_true',help='Fail on a stale output. Do not publish anything.')
    opt=cli.parse_args()
    with (HERE/'build.py').open('r') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if opt.full:
            for script in ('replay.py','test_windows.py'):
                subprocess.run([sys.executable,'-B',HERE/script],cwd=P,check=True)
        import watch_check
        watch_check.verify()
        subprocess.run([sys.executable,'-B',HERE/'review/reader.py','--check'],check=True)
        receipt=check_inputs();d=gather();d['audit']=receipt
        with tempfile.TemporaryDirectory(dir=None if opt.check else HERE) as tmp:
            root=Path(tmp);result=export(d,root)
            for f in sorted(root.rglob('*'),key=lambda x:x.name=='Filing Risk Review.html'):
                if not f.is_file():continue
                dest=P/f.relative_to(root)
                if opt.check:
                    if not dest.exists() or digest(f)!=digest(dest):raise ValueError('Stale or missing output: '+str(dest))
                elif not dest.exists() or digest(f)!=digest(dest):raise ValueError('Stale or missing output: '+str(dest))
                elif not dest.exists() or digest(f)!=digest(dest):os.replace(f,dest)
        print('PASS',result['all_pairs'],'pairs,',result['graded_rows'],'scored rows,',result['recomputed_score_rows'],'score rows,',result['unscored_stock_windows'],'open windows.')
        print(P/'Filing Risk Review.html')
if __name__=='__main__':main()

