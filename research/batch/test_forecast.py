"""Check date leakage and abstention with an isolated synthetic four-filing example."""
import unittest
from datetime import date,timedelta

from forecast import compare


def observation(filed,yes,base,target,review=0):
    return dict(case=filed,filed=filed,agent_status="anchors_checked",price_status="complete",
                yes=yes,review=review,trailing_63=base,future_22_63=target)


class ForecastTest(unittest.TestCase):
    def setUp(self):
        start = date(2019,1,1)
        self.sessions = [(start+timedelta(days=i)).isoformat() for i in range(1300)
                         if (start+timedelta(days=i)).weekday()<5]
        self.rows = [observation("2020-01-01",0,.2,.3,1),observation("2020-01-02",1,.3,.5),
                     observation("2020-01-03",0,.1,.9),observation("2021-01-04",1,.4,.5)]

    def test_matured_training_only(self):
        preds,skipped = compare(self.rows,self.sessions)
        self.assertEqual(len(preds),1)
        self.assertEqual(len(skipped),3)
        self.assertEqual(preds[0]["training_cases"],3)
        self.assertAlmostEqual(preds[0]["price_and_text"],.6)
        self.assertAlmostEqual(preds[0]["price_only"],.4+(0.1+0.2+0.8)/3)

    def test_unresolved_zero_dropped(self):
        preds,skipped = compare(self.rows,self.sessions,True)
        self.assertEqual(dict(skipped)["2020-01-01"],"unresolved zero")
        self.assertEqual(preds[0]["training_cases"],2)

    def test_pending_and_missing_prices_excluded(self):
        self.rows[1]["agent_status"] = "pending"
        self.rows[2]["price_status"] = "incomplete_window"
        preds,_ = compare(self.rows,self.sessions)
        self.assertEqual(preds,[])


if __name__ == "__main__":
    unittest.main()
