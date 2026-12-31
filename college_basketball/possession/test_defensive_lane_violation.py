import unittest
from copy import deepcopy
from ordering import prepare
from reconstruct import normalize
from defensive_lane_violation import classify_defensive_lane_credits
from test_reconstruct import event,game

def fixture():
    return game([event('Commits Foul','B',text='Defender, foul personal shooting;2freethrow;'),
                 event('Draw Foul',text='Shooter, foulon'),
                 event('Free Throw',result='made',value=1,text='Shooter, freethrow 1of2 made'),
                 event('Turnover','B',text='Defender, turnover laneviolation'),
                 event('Free Throw',result='missed',value=1,text='Shooter, freethrow 2of2 missed')])

def classify(rows):
    es=normalize(rows,lambda *a,**kw:None);aa=prepare(es,lambda *a,**kw:None,lambda *a:None)
    logs=[];out=classify_defensive_lane_credits(aa,es,lambda *a:logs.append(a));return aa,out,es,logs

class DefensiveLaneTests(unittest.TestCase):
    def test_complete_opposing_award_preserves_to_and_shots_as_statistics(self):
        before,out,es,logs=classify(fixture());credit=next(a for a in out if a['id']==4)
        self.assertEqual(credit['kind'],'statistical_to');self.assertTrue(credit['defensive_lane_administration'])
        self.assertEqual(credit['events'],next(a for a in before if a['id']==4)['events'])
        self.assertEqual(sum(e['kind']=='to' for e in es),2)
        self.assertEqual([e['id']for a in before for e in a['events']],[e['id']for a in out for e in a['events']])
        self.assertEqual(len(logs),1)
    def test_frontend_or_competing_live_phase_remains_unresolved(self):
        for mode in ['incomplete','own_shooter','different_drawn','extra_to','special','late_to']:
            rows=fixture()
            if mode=='incomplete':rows.pop(4)
            elif mode=='own_shooter':rows[3]['event_team']='A'
            elif mode=='different_drawn':rows[1]['event_description']='Different, foulon'
            elif mode=='extra_to':rows.append({**event('Turnover','B',text='Other, turnover badpass'),'game_play_number':99})
            elif mode=='special':rows.append({**event('Commits Foul','B',text='Other, foul technical classa;2freethrow;'),'game_play_number':99})
            else:rows[3]['game_play_number']=99
            self.assertFalse(classify(rows)[3],mode)
    def test_reversed_numbered_rows_keep_the_actual_award(self):
        rows=fixture();rows[2]['event_description']='Shooter, freethrow 2of2 made';rows[4]['event_description']='Shooter, freethrow 1of2 missed'
        self.assertEqual(len(classify(rows)[3]),1)
    def test_missing_foul_or_drawn_identity_is_not_guessed(self):
        for at in [0,1]:
            rows=fixture();rows.pop(at);self.assertFalse(classify(rows)[3])
    def test_input_unchanged(self):
        before,_,es,_=classify(fixture());saved=deepcopy((before,es))
        classify_defensive_lane_credits(before,es,lambda *a:None);self.assertEqual(saved,(before,es))
if __name__=='__main__':unittest.main()
