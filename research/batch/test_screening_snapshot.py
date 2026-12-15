import unittest,copy
from screening_snapshot import auc,scores
class ScreeningChecks(unittest.TestCase):
 def test_auc_ties_and_order(self):
  self.assertEqual(auc([{'label':'yes','x':1},{'label':'no','x':0}],'x'),1)
  self.assertEqual(auc([{'label':'yes','x':1},{'label':'no','x':1}],'x'),.5)
 def test_scores_do_not_use_labels(self):
  rows=[dict(case=str(i),filed=f'{2000+i}-01-01',t=i/10,realized_w=(i%4)/10,label='yes') for i in range(12)]
  changed=copy.deepcopy(rows)
  for r in changed:r['label']='no'
  a=scores(rows);b=scores(changed)
  self.assertEqual([r['text_score'] for r in a],[r['text_score'] for r in b])
  self.assertEqual([r['past_text_score'] for r in a],[r['past_text_score'] for r in b])
 def test_future_and_same_day_features_not_in_past_rank(self):
  rows=[dict(case=str(i),filed=f'{2000+i}-01-01',t=i/10,realized_w=(i%4)/10,label='yes') for i in range(12)]
  rows[10]['filed']=rows[9]['filed'];changed=copy.deepcopy(rows)
  for r in changed[10:]:r['t']=-100;r['realized_w']=-100
  self.assertEqual(scores(rows)[9]['past_text_score'],scores(changed)[9]['past_text_score'])
  self.assertEqual(scores(rows)[9]['n_prior'],9)
if __name__=='__main__':unittest.main()
