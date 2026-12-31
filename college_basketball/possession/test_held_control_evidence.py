import unittest
from copy import deepcopy
from reconstruct import normalize
from ordering import prepare, solve
from test_reconstruct import event, game
from held_control_evidence import infer_held_control_retention


def infer(rows, mutate=None):
    issues, repairs = [], []
    es=normalize(rows,lambda *a,**kw:None)
    actions=prepare(es,lambda *a,**kw:None,lambda *a:None)
    if mutate:mutate(actions)
    original=deepcopy(actions)
    result=infer_held_control_retention(actions,es,
        lambda code,ids=None,detail=None:issues.append(code),
        lambda code,ev,detail:repairs.append(code))
    assert actions==original
    return result,issues,repairs


class HeldControlEvidenceTests(unittest.TestCase):
    def rows(self, rebound='Player, rebound defensive', delta='18:57'):
        return game([event('Layup',clock='19:00',result='missed',value=2),
                     event('Defensive Rebound','B',clock='18:58',text=rebound),
                     event('Jumpball (held ball)',clock=delta,text='Team, jumpball heldball')])

    def test_named_control_before_later_held_is_conditional_retention(self):
        actions,issues,repairs=infer(self.rows())
        held=next(a for a in actions if a['kind']=='held')
        self.assertEqual(held['held_retention_team'],'B')
        self.assertTrue(held['held_control_requires_stat_match'])
        self.assertFalse(issues)
        self.assertEqual(len(repairs),1)
        result=solve(actions,['A','B'],[1],lambda *a,**kw:None,lambda *a:None)
        self.assertEqual(result['period_counts'],[(1,1)])

    def test_team_rebound_cannot_prove_player_control(self):
        self.assertFalse(infer(self.rows(rebound='Team, rebound defensive team;'))[2])

    def test_team_rebound_later_establishes_entitlement(self):
        actions,_,repairs=infer(self.rows(rebound='Team, rebound defensive team;',delta='18:45'))
        self.assertTrue(repairs)
        self.assertEqual(next(a for a in actions if a['kind']=='held')['held_control_proof'],'established_team_rebound_entitlement')

    def test_named_steal_corroborates_actual_control_after_turnover(self):
        for name,expected in [('Player',True),('Team',False),('Coach',False)]:
            rows=game([event('Turnover','B',clock='19:00'),event('Steal',clock='19:00',text=f'{name}, steal'),
                       event('Jumpball (held ball)',clock='18:58',text='Team, jumpball heldball')])
            actions,_,repairs=infer(rows)
            self.assertEqual(bool(repairs),expected)
            if expected:self.assertEqual(next(a for a in actions if a['kind']=='held')['held_retention_team'],'A')

    def test_named_offensive_rebound_also_proves_prior_control(self):
        rows=game([event('Layup',clock='19:00',result='missed',value=2),
                   event('Offensive Rebound',clock='18:58',text='Player, rebound offensive'),
                   event('Jumpball (held ball)',clock='18:57',text='Team, jumpball heldball'),
                   event('Layup','B',clock='18:40',result='made',value=2)])
        actions,_,repairs=infer(rows)
        self.assertTrue(repairs)
        self.assertEqual(next(a for a in actions if a['kind']=='held')['held_retention_team'],'A')

    def test_same_clock_is_simultaneous_retrieval_not_prior_control(self):
        self.assertFalse(infer(self.rows(delta='18:58'))[2])

    def test_distant_clock_does_not_supply_local_proof(self):
        self.assertFalse(infer(self.rows(delta='18:20'))[2])

    def test_control_persists_between_recorded_events_within_shot_clock(self):
        self.assertTrue(infer(self.rows(delta='18:40'))[2])

    def test_post_basket_entitlement_after_near_instantaneous_exception(self):
        rows=game([event('Layup',clock='19:00',result='made',value=2),
                   event('Jumpball (held ball)','B',clock='18:41',text='Team, jumpball heldball'),
                   event('Jumpball (held ball)','B',clock='18:41',text='Team, jumpball heldball')])
        actions,issues,repairs=infer(rows)
        held=[a for a in actions if a['kind']=='held']
        self.assertEqual(len(held),2)
        self.assertTrue(all(a['held_retention_team']=='B' for a in held))
        self.assertTrue(all(a['held_control_proof']=='established_post_basket_entitlement' for a in held))
        self.assertFalse(issues);self.assertEqual(len(repairs),2)

    def test_near_instantaneous_post_basket_held_remains_uncertain(self):
        rows=game([event('Layup',clock='19:00',result='made',value=2),
                   event('Jumpball (held ball)','B',clock='18:55',text='Team, jumpball heldball')])
        self.assertFalse(infer(rows)[2])

    def test_completed_ordinary_made_ft_establishes_later_entitlement(self):
        rows=game([event('Commits Foul','B',clock='19:00',text='Other, foul personal 2freethrow;'),
                   event('Free Throw',clock='19:00',result='made',value=1,text='Player, freethrow 1of2 made'),
                   event('Free Throw',clock='19:00',result='made',value=1,text='Player, freethrow 2of2 made'),
                   event('Jumpball (held ball)','B',clock='18:50',text='Team, jumpball heldball')])
        def mutate(actions):next(a for a in actions if a['kind']=='ft_trip')['must_follow_ids']=[1]
        actions,_,repairs=infer(rows,mutate)
        self.assertTrue(repairs)
        self.assertEqual(next(a for a in actions if a['kind']=='held')['held_control_proof'],'established_post_ordinary_ft_entitlement')

    def test_ambiguous_retained_basket_cannot_prove_entitlement(self):
        rows=game([event('Layup',clock='19:00',result='made',value=2),
                   event('Jumpball (held ball)','B',clock='18:40',text='Team, jumpball heldball')])
        def mutate(actions):next(a for a in actions if a['kind']=='fg')['retention_candidate']=True
        self.assertFalse(infer(rows,mutate)[2])

    def test_named_rebound_after_causally_linked_missed_fts(self):
        rows=game([event('Commits Foul','B',clock='19:00',text='Other, foul personal 2freethrow;'),
                   event('Free Throw',clock='19:00',result='made',value=1,text='Player, freethrow 1of2 made'),
                   event('Free Throw',clock='19:00',result='missed',value=1,text='Player, freethrow 2of2 missed'),
                   event('Defensive Rebound','B',clock='19:00',text='Other, rebound defensive'),
                   event('Jumpball (held ball)','B',clock='18:58',text='Team, jumpball heldball')])
        def mutate(actions):next(a for a in actions if a['kind']=='ft_trip')['must_follow_ids']=[1]
        actions,issues,repairs=infer(rows,mutate)
        self.assertTrue(repairs);self.assertFalse(issues)
        self.assertEqual(next(a for a in actions if a['kind']=='held')['held_retention_team'],'B')

    def test_intervening_miss_leaves_loose_ball_uncertain(self):
        rows=self.rows(delta='18:56')
        rows.insert(2,event('Layup','B',clock='18:57',result='missed',value=2))
        self.assertFalse(infer(game(rows))[2])

    def test_nearby_turnover_prevents_inference_even_with_clock_drift(self):
        rows=self.rows()
        rows.insert(3,event('Turnover','B',clock='18:55'))
        self.assertFalse(infer(game(rows))[2])

    def test_nearby_steal_prevents_inference(self):
        rows=self.rows()
        rows.insert(3,event('Steal',clock='18:55'))
        self.assertFalse(infer(game(rows))[2])

    def test_intervening_foul_prevents_inference(self):
        rows=self.rows()
        rows.insert(2,event('Commits Foul',clock='18:58',text='Other, foul personal'))
        self.assertFalse(infer(game(rows))[2])

    def test_conflicting_explicit_award_is_preserved_and_flagged(self):
        def mutate(actions):
            next(a for a in actions if a['kind']=='held')['held_awarded_team']='A'
        actions,issues,repairs=infer(self.rows(),mutate)
        self.assertEqual(issues,['held_control_turnover_evidence_conflict'])
        self.assertFalse(repairs)
        self.assertEqual(next(a for a in actions if a['kind']=='held')['held_awarded_team'],'A')


if __name__=='__main__':unittest.main()
