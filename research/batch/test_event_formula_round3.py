import copy
import unittest
from collections import defaultdict
from event_formula_round3 import estimate, sample, effective, replay, MODELS
from event_formula_experiments import fit_increment

def events():
    return [dict(case=f'T{i%4}-Y{i}',filed=f'{2000+i}-01-01',end=f'{2000+i}-02-01',window='22-63',label='yes' if i%3==0 else 'no',trailing=.3,future=.34 if i%3==0 else .32) for i in range(35)]

class WeightedFormulaTests(unittest.TestCase):
    def test_issuer_weights_total_one(self):
        rs=events();current=rs[-1];rows,weights=sample(rs[:17],current,'issuer_balanced');totals=defaultdict(float)
        for r,w in zip(rows,weights):totals[r['case'].split('-')[0]]+=w
        for v in totals.values():self.assertAlmostEqual(v,1)
    def test_recent_weight_declines_with_age(self):
        rs=events();rows,weights=sample(rs[:17],rs[-1],'recent365')
        self.assertTrue(all(a<b for a,b in zip(weights,weights[1:])))
    def test_other_issuer_equal_weight_matches_original(self):
        rs=events();current=rs[-1];rows,w=sample(rs[:-1],current,'other_issuers')
        self.assertTrue(all(r['case'].split('-')[0]!=current['case'].split('-')[0] for r in rows))
        for kind in ('additive','log'):
            actual=estimate(rs[:-1],current,'other_issuers','centered',kind)[0]
            expected=fit_increment(rows,current['label'],kind,'mean')[0]
            self.assertAlmostEqual(actual,expected)
    def test_concentrated_sample_falls_back(self):
        rs=events();delta,_,_,info=estimate(rs[:-1],rs[-1],'recent365','centered','additive')
        self.assertFalse(info['train_ready']);self.assertEqual(delta,0)
        self.assertAlmostEqual(effective([1,1,1]),3)
    def test_future_and_same_day_not_in_fit(self):
        rs=events();current=rs[15];rows,_=sample(rs,current,'issuer_balanced')
        self.assertTrue(all(r['end']<current['filed'] for r in rows))
    def test_future_outcomes_do_not_affect_current_selection(self):
        rs=events();allowed={(r['case'],r['window']) for r in rs};changed=copy.deepcopy(rs)
        for r in changed[25:]:r['future']=9
        a=[r for r in replay(rs,allowed) if r['case']==rs[25]['case']]
        b=[r for r in replay(changed,allowed) if r['case']==rs[25]['case']]
        self.assertEqual(len(a),len(MODELS))
        for x,y in zip(a,b):
            self.assertEqual(x['prediction'],y['prediction']);self.assertEqual(x['selected_model'],y['selected_model'])
    def test_shared_change_does_not_become_centered_label_signal(self):
        rs=events()
        for r in rs:r['future']=.4
        for scheme in ('issuer_balanced','other_issuers'):
            self.assertAlmostEqual(estimate(rs[:-1],rs[-1],scheme,'centered','additive')[0],0)

if __name__=='__main__':unittest.main()
