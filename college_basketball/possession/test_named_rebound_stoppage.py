import unittest
from copy import deepcopy
import ordering
from reconstruct import normalize
from test_reconstruct import game,event
from control_repairs import named_rebound_foul_stoppage_windows
from additional_control import ordinary_award_evidence
def prep(rows):
 es=normalize(game(rows),lambda *a,**k:None)
 acts=ordering.prepare(es,lambda *a,**k:None,lambda *a:None)
 acts=ordinary_award_evidence(acts,es,None,lambda *a:None)
 return acts
class Tests(unittest.TestCase):
 def rows(self,fts=False,result='made'):
  rows=[event('Layup','B',clock='19:00',result='missed',value=2),
        event('Commits Foul','B',clock='18:59',text='Other, foul personal'+(' 2freethrow;' if fts else '')),
        event('Draw Foul',clock='18:59',text='Player, foulon')]
  if fts:rows += [event('Free Throw',clock='18:59',result='missed',value=1,text='Player, freethrow 1of2 missed'),event('Free Throw',clock='18:59',result=result,value=1,text=f'Player, freethrow 2of2 {result}')]
  rows += [event('Defensive Rebound',clock='18:48',text='Player, rebound defensive')]
  return rows
 def check(self,rows):
  acts=prep(rows);before=deepcopy(acts);repairs=[]
  out,changed=named_rebound_foul_stoppage_windows(acts,lambda code,*a:repairs.append(code))
  self.assertEqual(acts,before);self.assertEqual([(a['id'],a['kind'],a['events']) for a in acts],[(a['id'],a['kind'],a['events']) for a in out])
  return out,changed,repairs
 def test_named_fouled_rebound_stoppage_can_have_delayed_clock(self):
  for fts in [True,False]:
   out,changed,repairs=self.check(self.rows(fts))
   self.assertTrue(changed);self.assertEqual(len(repairs),1)
   self.assertIsNotNone(ordering.solve(out,['A','B'],[1,2],lambda *a,**k:None,lambda *a:None))
 def test_final_missed_ft_cannot_explain_preaward_rebound(self):
  self.assertFalse(self.check(self.rows(True,'missed'))[1])
 def test_different_named_rebounder_not_associated(self):
  rows=self.rows();rows[-1]['event_description']='Different, rebound defensive'
  self.assertFalse(self.check(rows)[1])
 def test_duplicate_rebound_candidates_remain_unresolved(self):
  rows=self.rows();rows.append(event('Defensive Rebound',clock='18:47',text='Player, rebound defensive'))
  self.assertFalse(self.check(rows)[1])
 def test_intervening_live_event_or_foul_blocks_stoppage(self):
  for e in [event('Layup',clock='18:55',result='missed',value=2),event('Commits Foul','B',clock='18:55',text='Other, foul personal')]:
   rows=self.rows();rows.insert(-1,e);self.assertFalse(self.check(rows)[1])
 def test_drawn_player_must_be_exact_foul_clock(self):
  rows=self.rows();rows[2]['clock']='18:58';self.assertFalse(self.check(rows)[1])
 def test_composite_oreb_and_miss_keeps_all_orders(self):
  rows=[event('Layup','B',clock='19:03',result='missed',value=2),event('Offensive Rebound','B',clock='19:00'),event('Layup','B',clock='19:00',result='missed',value=2,text='Other, 2pt layup 2ndchance; missed')]+self.rows()[1:]
  out,changed,_=self.check(rows);self.assertTrue(changed)
  self.assertEqual(len([a for a in out if a['kind']=='oreb']),1)
  self.assertIsNotNone(ordering.solve(out,['A','B'],[1,2],lambda *a,**k:None,lambda *a:None))
 def test_beyond_identity_window_cap_remains_unresolved(self):
  rows=self.rows();rows[-1]['clock']='18:43';self.assertFalse(self.check(rows)[1])
if __name__=='__main__':unittest.main()
