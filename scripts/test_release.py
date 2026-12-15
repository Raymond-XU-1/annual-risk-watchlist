"""Integration and rejection tests. No model account, study files or Internet required."""
import argparse
import csv
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from study import evidence,series,unique,within
from verify_explorer import verify,render,BASE
from consensus import forecast,encode,run
from simulation import write
from math import sqrt
from copy import deepcopy

HERE=Path(__file__).parent
def call(script,*args):
    subprocess.run([sys.executable,'-B',HERE/script,*args],check=True,stdout=subprocess.PIPE)

class Release(unittest.TestCase):
    def test_aggregate_contract(self):
        raw=json.loads((BASE/'summary.json').read_text())
        self.assertIn(b'Filing Risk Review',render(raw))
        for k,value in [('ticker','test'),('short',[1,2]),('labels',[55,52,12]),('budgets',[])]:
            with self.assertRaises(ValueError):verify(dict(raw,**{k:value}))
        altered=deepcopy(raw)
        altered['budgets'][0][1][0][1]+=1
        with self.assertRaises(ValueError):verify(altered)

    def test_price_validation(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'test.csv'
            for bad in ['0','nan','inf','-2','']:
                p.write_text('date,adjusted_close\n2025-02-01,'+bad+'\n')
                with self.assertRaises(ValueError):series(p)
            for date in ['2025-02-02','2025-02-01','2025-02-30']:
                p.write_text('date,adjusted_close\n2025-02-02,8\n'+date+',9\n')
                with self.assertRaises(ValueError):series(p)

    def test_path_and_identity(self):
        with TemporaryDirectory() as d:
            with self.assertRaises(ValueError):within(Path(d),__file__)
        with self.assertRaises(ValueError):unique([{'case':'a'},{'case':'a'}],'case')

    def test_document_references(self):
        with TemporaryDirectory() as d:
            for group,count in [('dow',150),('external',279),('subsequent',11)]:
                call('filings.py',d,'--sample',group)
                with (Path(d)/(group+'-inspection.csv')).open() as f:
                    rows=list(csv.DictReader(f))
                self.assertEqual(len(rows),count)
                self.assertTrue(all(row['status']=='supply local HTML' for row in rows))

    def test_nested_period(self):
        from unittest.mock import patch
        import filings
        with TemporaryDirectory() as d, patch.object(filings, 'extract', return_value=('valid','start','end')):
            p=Path(d)/'sample.htm'
            p.write_text("""<?xml version="1.0" encoding="UTF-8"?>
                <html><body><ix:nonNumeric name="dei:DocumentPeriodEndDate">
                <ix:nonNumeric>June 30</ix:nonNumeric>, 2023</ix:nonNumeric></body></html>""")
            url='https://www.sec.gov/Archives/edgar/data/12345/sample/sample.htm'
            self.assertEqual(filings.prepare(p,'sample',url)[1],'June 30, 2023')
            p.write_text(p.read_text().replace(', 2023',''))
            with self.assertRaises(ValueError):
                filings.prepare(p,'sample',url)

    def test_anchor(self):
        a=dict(decision='yes',earlier_anchor='could',later_anchor='incurred costs',reason_en='cost')
        with self.assertRaises(ValueError):evidence('yes',[a],'could occur','might occur')
        with self.assertRaises(ValueError):evidence('yes',[dict(a,decision='no')],'could','incurred costs')

    def test_vote(self):
        q=dict(partition='test',lead='yes',alpha='yes',beta='no',stage='2',driver='policy',amount='0')
        self.assertFalse(encode(q)[1])
        self.assertTrue(encode(dict(q,beta='yes'))[1])
        with self.assertRaises(ValueError):encode(dict(q,stage='4'))

    def test_downside(self):
        base,y=forecast([0.0]*63+[-.01,.02]*21)
        self.assertEqual(base,0)
        self.assertAlmostEqual(y,sqrt(252*.01**2/2))

    def test_complete(self):
        with TemporaryDirectory() as d:
            tmp=Path(d)
            call('self_test.py')
            call('study.py','demo',tmp/'one')
            call('study.py','run',tmp/'two','--source',tmp/'one/synthetic')
            call('robustness.py',tmp/'two')
            for f in ['summary.json','policies.csv','forecasts.csv','scores.csv']:
                self.assertEqual((tmp/'one'/f).read_bytes(),(tmp/'two'/f).read_bytes())
            with (tmp/'two/policies.csv').open() as f:self.assertEqual(len(list(csv.DictReader(f))),63)
            with (tmp/'two/forecasts.csv').open() as f:
                forecasts=list(csv.DictReader(f))
            self.assertEqual(len(forecasts),66)
            for x in forecasts:
                self.assertLess(x['latest_training'],x['filed'])
                self.assertLess(x['grid_end'],x['filed'])
            votes=[]
            for i in range(12):
                for y in range(2022,2027):
                    label='yes' if (i+y)%2 else 'no'
                    train=i<8
                    votes.append(dict(case=f'sim{i}-{y}',ticker='SIM'+str(i).zfill(2),
                                      filed=f'{y}-02-03',partition='train' if train else 'test',
                                      lead=label,alpha=label,beta='review' if not train else '',
                                      stage=2 if label=='yes' else 0,amount=0,driver='policy' if label=='yes' else ''))
            write(tmp/'votes.csv',[r for r in votes if r['partition']=='train' or r['filed']>='2025'])
            losses=run(tmp/'one/synthetic',tmp/'votes.csv')
            self.assertEqual(losses['rolling'],losses['agreement'])

if __name__=='__main__':
    unittest.main()
