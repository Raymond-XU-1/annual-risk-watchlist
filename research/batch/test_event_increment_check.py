import copy
import unittest
from event_increment_check import replay

def event(i, label, change, end=None):
    # Monthly filing dates leave all previous outcomes mature in this fixture.
    date=f'{2000+i:04d}-01-01'
    return dict(case=f'T{i}',filed=date,end=end or f'{2000+i:04d}-02-01',window='22-63',label=label,
        trailing=.30,future=.30+change,level_change=change,excess=change)

class IncrementTests(unittest.TestCase):
    def test_centering_removes_common_shift(self):
        rows=[event(0,'yes',.10),event(1,'no',.10),event(2,'yes',-.01)]
        r=next(r for r in replay(rows) if r['target']=='firm_level')
        self.assertAlmostEqual(r['event_group_mean'],.40)
        self.assertAlmostEqual(r['centered_event'],.30)
        self.assertAlmostEqual(r['raw_event_increment'],0)

    def test_only_matured_training_and_validation(self):
        rows=[event(i,'yes' if i%2 else 'no',.02 if i%2 else -.01) for i in range(20)]
        rows[5]['end']='2099-01-01'
        forecasts=replay(rows)
        for r in forecasts:
            self.assertLess(r['last_training_outcome'],r['filed'])
            if r['last_validation_outcome']:self.assertLess(r['last_validation_outcome'],r['filed'])
            if r['n_validation']<8:self.assertEqual(r['shrink_weight'],0)
        final=next(r for r in forecasts if r['case']=='T19' and r['target']=='firm_level')
        self.assertEqual(final['n_train'],18)
        self.assertEqual(final['n_validation'],16)

    def test_current_and_future_outcomes_do_not_change_current_prediction(self):
        rows=[event(i,'yes' if i%2 else 'no',.02 if i%2 else -.01) for i in range(20)]
        changed=copy.deepcopy(rows)
        for r in changed[15:]:r.update(future=9.,level_change=8.7,excess=-5.)
        before=[r for r in replay(rows) if r['case']=='T15']
        after=[r for r in replay(changed) if r['case']=='T15']
        for a,b in zip(before,after):
            for field in ['beta','prevalence','shrink_weight','centered_event','past_validated_event']:
                self.assertEqual(a[field],b[field])

    def test_negative_training_relationship_is_allowed(self):
        rows=[event(0,'yes',-.04),event(1,'no',.02),event(2,'yes',0)]
        r=next(r for r in replay(rows) if r['target']=='firm_level')
        self.assertLess(r['beta'],0)
        self.assertLess(r['centered_event'],r['persistence'])

if __name__=='__main__':unittest.main()
