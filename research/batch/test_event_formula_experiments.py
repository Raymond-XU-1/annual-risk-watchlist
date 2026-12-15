import copy
import math
import unittest
from event_formula_experiments import replay,fit_increment,inverse,MODELS,MIN_TRAIN

def e(i):
 return dict(case=f'T{i}-2020-2021',filed=f'{2000+i}-01-01',end=f'{2000+i}-02-01',window='22-63',label='yes' if i%2 else 'no',trailing=.3,future=.34 if i%2 else .32)
class FormulaChecks(unittest.TestCase):
 def test_inverse_zero_is_baseline_and_levels_nonnegative(self):
  for kind in ['additive','relative','log']:
   self.assertEqual(inverse(.3,0,kind),.3);self.assertGreaterEqual(inverse(.3,-3,kind),0)
 def test_common_shift_does_not_become_label_information(self):
  rs=[e(i) for i in range(14)]
  for r in rs:r['future']=.4
  for kind in ['additive','relative','log']:
   for est in ['mean','median','winsor']:
    delta,beta,_=fit_increment(rs,'yes',kind,est);self.assertAlmostEqual(beta,0);self.assertAlmostEqual(delta,0)
 def test_training_maturity_and_warmup_preserve_cohort(self):
  rs=[e(i) for i in range(30)];rs[7]['end']='2099-01-01'
  out=replay(rs,{(r['case'],r['window']) for r in rs})
  self.assertEqual(len(out),30*len(MODELS))
  for r in out:
   if r['last_training_outcome']:self.assertLess(r['last_training_outcome'],r['filed'])
   if r['last_validation_outcome']:self.assertLess(r['last_validation_outcome'],r['filed'])
   if r['n_train']<MIN_TRAIN:self.assertEqual(r['prediction'],r['baseline'])
 def test_current_future_outcomes_cannot_change_current_selection_or_prediction(self):
  rs=[e(i) for i in range(35)];allowed={(r['case'],r['window']) for r in rs};changed=copy.deepcopy(rs)
  for r in changed[25:]:r['future']=9.
  original=[r for r in replay(rs,allowed) if r['case']==rs[25]['case']]
  later=[r for r in replay(changed,allowed) if r['case']==rs[25]['case']]
  for a,b in zip(original,later):
   for field in ['prediction','selected_model','beta','n_validation']:self.assertEqual(a[field],b[field])
 def test_beta_can_be_negative(self):
  rs=[e(i) for i in range(14)]
  for r in rs:r['future']=.25 if r['label']=='yes' else .35
  for kind in ['additive','relative','log']:
   self.assertLess(fit_increment(rs,'yes',kind,'mean')[1],0)
if __name__=='__main__':unittest.main()
