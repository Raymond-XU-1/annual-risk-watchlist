"""Offline boundary checks. No synthetic observation can reach the programme."""
from ledger import *
import unittest
class Checks(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name);self.src=self.root/'tapes';self.src.mkdir()
    def extend(self,until):
        for i,s in enumerate(('AAPL','ATO','DIS','V','CPB','BDX','SPY')):
            prev=rows(default_price(s))
            for j,d in enumerate(dates('2026-12-12',until)):
                prev.append(dict(date=d,adjusted_close=float(prev[-1]['adjusted_close'])*(1+0.013*math.cos(i+j))))
            write(self.src/(s+'.csv'),prev)
    def test_maturity(self):
        for d,n in [('2026-12-15',0),('2026-12-16',1),('2026-12-17',2),('2026-12-24',4),('2027-02-26',9)]:
            self.extend(d);z=run(self.root/d,self.src,d)
            self.assertEqual(sum(q['eligible']=='scored' for q in z),n)
    def test_calendar(self):
        self.assertEqual(list(dates('2026-12-24','2026-12-27')),['2026-12-24'])
        self.assertEqual(list(dates('2027-02-13','2027-02-16')),['2027-02-16'])
    def test_no_corruption(self):
        d='2026-12-16';self.extend(d)
        f=self.src/'AAPL.csv';z=rows(f)
        for bad in [z[:-1],z+z[-1:],z[:-1]+[dict(z[-1],adjusted_close='nan')],z[:-1]+[dict(z[-1],adjusted_close=0)],
                    [dict(q,adjusted_close='1.01') if q['date']=='2026-11-16' else q for q in z]]:
            write(f,bad)
            # A changed historical return is deliberately rejected by the locked child scorer.
            from unittest.mock import patch
            original=subprocess.run
            with patch.object(subprocess,'run',lambda *a,**k:original(*a,**k,capture_output=True)):
                with self.assertRaises((AssertionError,subprocess.CalledProcessError)):run(self.root/'fail',self.src,d)
            self.assertFalse((self.root/'fail').exists())
    def test_guard(self):
        with self.assertRaises(ValueError):run(self.root/'a',None,'2026-12-16')
        with self.assertRaises(FileExistsError):run(self.root)
if __name__=='__main__':
    print('SYNTHETIC calendar tests only. All generated closes are temporary and excluded from the study.',flush=True)
    unittest.main()

