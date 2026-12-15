import copy,unittest
from event_formula_round2 import component,replay,MODELS
from event_formula_experiments import fit_increment

def e(i):return dict(case=f'T{i}',filed=f'{2000+i}-01-01',end=f'{2000+i}-02-01',window='22-63',label='yes' if i%2 else 'no',trailing=.3,future=.34 if i%2 else .32)
class PartialChecks(unittest.TestCase):
 def test_constant_price_reduces_to_centered_group_difference(self):
  rows=[e(i) for i in range(14)];current=e(15)
  for kind in ['additive','log']:
   a=component(rows,current,'partial_event',kind)[0];b=fit_increment(rows,'yes',kind,'mean')[0];self.assertAlmostEqual(a,b)
 def test_zero_event_receives_no_yes_only_adjustment(self):
  rows=[e(i) for i in range(14)]
  self.assertEqual(component(rows,e(16),'yes_only','additive')[0],0)
 def test_price_control_ignores_labels(self):
  rows=[e(i) for i in range(14)];changed=copy.deepcopy(rows)
  for r in changed:r['label']='no'
  self.assertEqual(component(rows,e(16),'price_control','log')[0],component(changed,e(16),'price_control','log')[0])
 def test_no_current_future_outcome_in_prediction(self):
  rows=[e(i) for i in range(35)];allowed={(r['case'],r['window']) for r in rows};changed=copy.deepcopy(rows)
  for r in changed[25:]:r['future']=9.
  a=[r for r in replay(rows,allowed) if r['case']=='T25'];b=[r for r in replay(changed,allowed) if r['case']=='T25']
  self.assertEqual(len(a),len(MODELS))
  for x,y in zip(a,b):
   self.assertEqual(x['prediction'],y['prediction']);self.assertEqual(x['selected_model'],y['selected_model'])
if __name__=='__main__':unittest.main()
