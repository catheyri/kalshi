import unittest

from test_reconstruct import event,game
from reconstruct import normalize,reconstruct
from ordering import prepare,transitions
from penalty_control_repairs import constrain_technical_turnover_alternatives


def candidates(raw):
    events=normalize(game(raw),lambda *a,**kw:None)
    actions=prepare(events,lambda *a,**kw:None,lambda *a,**kw:None)
    repaired=constrain_technical_turnover_alternatives(actions,events,
        lambda *a,**kw:None,lambda *a,**kw:None)
    return [a for a in repaired if a['kind']=='statistical_to']


class PenaltyControlTests(unittest.TestCase):
    def rebound_technical(self, *, tech_class='b', rebound_player='Defender', late_rebound=False, extra=None):
        label='admintechnical classb;1freethrow;' if tech_class=='b' else 'technical classa;2freethrow;'
        raw=[event('Layup','B',clock='19:10',result='missed',value=2),
             event('Offensive Rebound','B',text=f'{rebound_player}, rebound offensive'),
             event('Turnover','B',text='Defender, turnover offensive'),
             event('Commits Foul','B',text=f'Defender, foul {label}'),
             event('Free Throw','A',result='made',value=1,
                   text='Shooter, freethrow 1of1 made' if tech_class=='b' else 'Shooter, freethrow 1of2 made')]
        if tech_class=='a':raw.append(event('Free Throw','A',result='made',value=1,text='Shooter, freethrow 2of2 made'))
        if late_rebound:raw.insert(3,raw.pop(1))
        raw.extend(extra or [])
        raw.append(event('Layup','A',clock='18:50',result='made',value=2))
        return raw

    def test_exact_player_rebound_proves_control_before_technical_turnover(self):
        for tech_class in ['a','b']:
            with self.subTest(tech_class=tech_class):
                raw=self.rebound_technical(tech_class=tech_class)
                action=candidates(raw)[0]
                self.assertTrue(action['rebound_technical_to_control_uncertain'])
                self.assertEqual(action['technical_to_control_evidence']['resolving_rebound_ids'],[2])
                self.assertIn(2,action['must_follow_ids'])
                self.assertEqual({ending for _,ending,_ in transitions((1,-1),action,['A','B'],1200)},{-1,1})
                result=reconstruct(game(raw))
                self.assertTrue(result['boundary_eligible'],result['issues'])
                self.assertIn(result['ordering_status'],['unique','count_invariant'])
                self.assertEqual(result['scoring'],result['allocated_scoring'])

    def test_rebound_technical_requires_exact_player_and_source_order(self):
        for raw in [self.rebound_technical(rebound_player='Other'),self.rebound_technical(late_rebound=True)]:
            self.assertFalse(any(a.get('rebound_technical_to_control_uncertain') for a in candidates(raw)))

    def test_rebound_technical_rejects_competing_control_or_corroborated_live_to(self):
        for extra in [event('Commits Foul','B',text='Defender, foul offensive'),
                      event('Steal','A',text='Shooter, steal'),
                      event('Jumpball (Held)','B',text='Team, jumpball heldball'),
                      event('Layup','B',result='made',value=2)]:
            with self.subTest(extra=extra['event_type']):
                self.assertFalse(any(a.get('rebound_technical_to_control_uncertain')
                                     for a in candidates(self.rebound_technical(extra=[extra]))))

    def test_class_b_without_independent_prior_miss_stays_statistical(self):
        raw=self.rebound_technical()
        raw[0]=event('Turnover','A',clock='19:10')
        self.assertFalse(any(a.get('technical_to_control_uncertain') for a in candidates(raw)))

    def pending_and_one(self,*,extra=None,late_turnover=False):
        raw=[event('Layup','A',result='made',value=2,text='Shooter, 2pt layup made'),
             event('Commits Foul','A',text='Defender, foul technical contactdeadball;2freethrow;'),
             event('Turnover','A',text='Defender, turnover offensive'),
             event('Commits Foul','B',text='Opponent, foul personal shooting;1freethrow;'),
             event('Draw Foul','A',text='Shooter, foulon'),
             event('Free Throw','A',result='made',value=1,text='Shooter, freethrow 1of1 made'),
             event('Free Throw','B',result='made',value=1,text='Selected, freethrow 1of2 made'),
             event('Free Throw','B',result='made',value=1,text='Selected, freethrow 2of2 made')]
        if late_turnover:
            raw.append(raw.pop(2))
        return raw+(extra or [])

    def test_contact_technical_during_and_one_retains_both_turnover_roles(self):
        raw=self.pending_and_one()
        action=candidates(raw)[0]
        self.assertTrue(action['retained_technical_to_control_uncertain'])
        self.assertEqual({ending for _,ending,_ in transitions((0,-1),action,['A','B'],1200)},{-1,0})
        result=reconstruct(game(raw))
        self.assertTrue(result['boundary_eligible'],result['issues'])
        self.assertIn(result['ordering_status'],['unique','count_invariant'])
        self.assertEqual(result['scoring'],result['allocated_scoring'])

    def test_contact_technical_and_one_proof_rejects_late_turnover(self):
        self.assertFalse(candidates(self.pending_and_one(late_turnover=True)))

    def test_contact_technical_and_one_proof_rejects_competing_live_evidence(self):
        alternatives=[event('Steal','B',text='Opponent, steal'),
                      event('Commits Foul','A',text='Defender, foul offensive'),
                      event('Layup','B',result='made',value=2,text='Opponent, 2pt layup made')]
        for extra in alternatives:
            with self.subTest(extra=extra['event_type']):
                self.assertFalse(candidates(self.pending_and_one(extra=[extra])))

    def test_unadministered_marker_retains_both_roles_and_needs_complete_graph(self):
        for next_team in ['A','B']:
            raw=[event('Layup','A',clock='19:10',result='made',value=2),
                 event('Commits Foul','B',text='Defender, foul technical classa;'),
                 event('Turnover','B',text='Defender, turnover offensive'),
                 event('Layup',next_team,clock='18:50',result='made',value=2)]
            action=candidates(raw)[0]
            self.assertTrue(action['unadministered_technical_turnover'])
            self.assertTrue(action['technical_to_control_uncertain'])
            possibilities=transitions((1,-1),action,['A','B'],1200)
            self.assertEqual({ending for _,ending,_ in possibilities},{-1,1})
            result=reconstruct(game(raw))
            self.assertIn(result['ordering_status'],['unique','count_invariant'])
            self.assertEqual(set(result['issue_counts']),{'unadministered_ordinary_technical_marker'})
            marker=result['issues'][0]['detail']
            self.assertTrue(marker['requires_full_graph_control_proof'])
            self.assertTrue(marker['requires_external_fta_reconciliation'])
            self.assertFalse(result.get('count_certificate',{}).get('eligible',False))

    def test_unadministered_marker_unknown_opening_control_fails_closed(self):
        result=reconstruct(game([
            event('Commits Foul','B',text='Defender, foul technical classa;'),
            event('Turnover','B',text='Defender, turnover offensive'),
            event('Layup','B',clock='18:50',result='made',value=2)]))
        self.assertIn('unadministered_technical_turnover_control_unproven',result['issue_counts'])
        self.assertFalse(result.get('count_certificate',{}).get('eligible',False))

    def test_unadministered_marker_keeps_corroborated_offensive_turnover_live(self):
        raw=[event('Layup','A',clock='19:10',result='made',value=2),
             event('Commits Foul','B',text='Defender, foul offensive'),
             event('Turnover','B',text='Defender, turnover offensive'),
             event('Commits Foul','B',text='Defender, foul technical classa;'),
             event('Layup','A',clock='18:50',result='made',value=2)]
        events=normalize(game(raw),lambda *a,**kw:None)
        actions=prepare(events,lambda *a,**kw:None,lambda *a,**kw:None)
        turnover=next(a for a in actions if a['id']==3)
        self.assertEqual(turnover['kind'],'to')
        self.assertTrue(turnover['unadministered_technical_turnover_live_corroborated'])
        self.assertNotIn('technical_to_control_uncertain',turnover)
        result=reconstruct(game(raw))
        self.assertEqual(set(result['issue_counts']),{'unadministered_ordinary_technical_marker'})

    def test_observed_ownership_before_and_after_actual_technical_turnover(self):
        actions=candidates([
            event('Layup','A',clock='19:10',result='made',value=2),
            event('Commits Foul','B',text='Defender, foul technical classa;2freethrow;'),
            event('Turnover','B',text='Defender, turnover offensive'),
            event('Free Throw','A',result='made',value=1,text='Shooter, freethrow 1of2 made'),
            event('Free Throw','A',result='made',value=1,text='Shooter, freethrow 2of2 made'),
            event('Layup','A',clock='18:50',result='made',value=2)])
        self.assertEqual(len(actions),1)
        self.assertTrue(actions[0]['technical_to_control_uncertain'])
        self.assertEqual(actions[0]['technical_to_control_evidence']['prior_bucket']['states'],[[0,-1]])

    def test_opposing_technicals_do_not_create_hypothetical_live_loop(self):
        actions=candidates([
            event('Layup','A',clock='19:10',result='made',value=2),
            event('Commits Foul','B',text='Defender, foul technical classa;'),
            event('Turnover','B',text='Defender, turnover offensive'),
            event('Commits Foul','A',text='Shooter, foul technical classa;'),
            event('Turnover','A',text='Shooter, turnover offensive'),
            event('Layup','B',clock='18:50',result='made',value=2)])
        self.assertEqual(len(actions),2)
        self.assertFalse(any(a.get('technical_to_control_uncertain') for a in actions))

    def test_unresolved_prior_miss_or_intervening_held_ball_blocks_alternative(self):
        for missed,held in [(True,False),(False,True)]:
            raw=[event('Layup','A',clock='19:10',result='missed' if missed else 'made',value=2),
                 event('Commits Foul','B',text='Defender, foul technical classa;2freethrow;'),
                 event('Turnover','B',text='Defender, turnover offensive'),
                 event('Free Throw','A',result='made',value=1,text='Shooter, freethrow 1of2 made'),
                 event('Free Throw','A',result='made',value=1,text='Shooter, freethrow 2of2 made')]
            if held:raw.append(event('Jumpball (Held)','A',clock='18:55',text='Team, jumpball heldball'))
            raw.append(event('Layup','A',clock='18:50',result='made',value=2))
            self.assertFalse(any(a.get('technical_to_control_uncertain') for a in candidates(raw)))


if __name__=='__main__':
    unittest.main()
