"""Offline contract tests for the December 13 sensitivity records."""
from future import grade,BOOK,HERE,rows,Path,tempfile
from test_windows import Checks as CalendarFixture
from ledger import run
import unittest
class Delayed(unittest.TestCase):
    def test_no_early_grades(self):
        fixture=CalendarFixture()
        fixture.setUp();self.addCleanup(fixture.doCleanups)
        for d,n in [('2026-12-16',0),('2026-12-17',15),('2027-02-04',47),('2027-02-08',79),('2027-02-19',93)]:
            fixture.extend(d);f=fixture.root/d
            run(f,fixture.src,d)
            path=f/'sensitivity.csv';grade(f,path)
            z=rows(path)
            self.assertEqual(len(z),651)
            self.assertEqual(sum(q['status']=='scored' for q in z),7*n)
            for q in z:
                self.assertEqual(bool(q['loss']),q['due']<=d)
                self.assertEqual(bool(q['actual']),q['due']<=d)
    def test_freeze_and_origin(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst=Path(tmp)/'values.csv'
            grade(HERE/'windows',dst)
            with self.assertRaises(FileExistsError):grade(HERE/'windows',dst)
            self.assertFalse(any(x['actual'] or x['loss'] for x in rows(dst)))
        self.assertEqual({(x['case'].split('@')[0],x['elapsed_target_sessions']) for x in rows(BOOK)},
                         {('AAPL','6'),('V','4'),('DIS','17'),('DIS','0')})
if __name__=='__main__':
    print('Temporary simulated closes for boundary tests only.')
    unittest.main(defaultTest='Delayed')

