import unittest
from copy import deepcopy
from reconstruct import normalize
from ordering import transitions
from additional_control import ordinary_award_evidence, refresh_ordinary_foul_awards
from test_reconstruct import event,game


def prepare(rows):
    es=normalize(game(rows),lambda *a,**k:None)
    acts=[]
    fts=[e for e in es if e['kind']=='ft']
    for e in es:
        if e['type']=='Commits Foul':acts.append({**e,'kind':'foul','events':[e]})
        elif e['kind']=='ft':continue
        else:acts.append({**e,'events':[e]})
    if fts:acts.append({**fts[0],'kind':'ft_trip','events':fts,'result':fts[-1]['result']})
    return acts,es


class AdditionalControlTests(unittest.TestCase):
    def test_distinct_later_and_one_does_not_hide_prior_nonshooting_award(self):
        import ordering
        for later_clock,drawn_player,expected in [('18:58','Scorer',True),('18:59','Scorer',False),('18:58','Wrong',False)]:
            rows=game([event('Layup','B',clock='19:05',result='missed',value=2),
                       event('Defensive Rebound',clock='19:01',text='Rebounder, rebound defensive'),
                       event('Commits Foul',clock='18:59',text='Defender, foul personal'),
                       event('Draw Foul','B',clock='18:59',text='Other, foulon'),
                       event('Layup','B',clock=later_clock,result='made',value=2,text='Scorer, 2pt layup made'),
                       event('Draw Foul','B',clock=later_clock,text=f'{drawn_player}, foulon'),
                       event('Commits Foul',clock=later_clock,text='Defender, foul personal shooting;1freethrow;'),
                       event('Free Throw','B',clock=later_clock,result='made',value=1,text='Scorer, freethrow 1of1 made')])
            es=normalize(rows,lambda *a,**kw:None)
            acts=ordering.prepare(es,lambda *a,**kw:None,lambda *a:None)
            out=ordinary_award_evidence(acts,es,None,lambda *a:None)
            first=next(a for a in out if a['id']==3)
            self.assertEqual(bool(first.get('observed_foul_award')),expected)
            if expected:self.assertEqual(first['foul_award_drawn_players'],['other'])

    def test_completed_made_award_separates_later_turnover(self):
        import ordering
        from additional_control import _completed_award_before_later_turnover
        for result,description,expected in [('made','Player, turnover badpass',True),
                                             ('missed','Player, turnover badpass',False),
                                             ('made','Player, turnover offensive',False)]:
            rows=game([event('Layup',clock='19:04',result='missed',value=2),
                       event('Offensive Rebound',clock='19:02',text='Player, rebound offensive'),
                       event('Commits Foul',clock='19:02',text='Player, foul personal nonshooting;2freethrow;'),
                       event('Draw Foul','B',clock='19:02',text='Other, foulon'),
                       event('Free Throw','B',clock='19:02',result='made',value=1,text='Other, freethrow 1of2 made'),
                       event('Free Throw','B',clock='19:02',result=result,value=1,text=f'Other, freethrow 2of2 {result}'),
                       event('Turnover',clock='18:51',text=description)])
            es=normalize(rows,lambda *a,**kw:None)
            acts=ordering.prepare(es,lambda *a,**kw:None,lambda *a:None)
            foul=next(a for a in acts if a['id']==3);turnover=next(e for e in es if e['id']==7)
            self.assertEqual(bool(_completed_award_before_later_turnover(foul,turnover,acts,es)),expected)
            repairs=[];out=ordinary_award_evidence(acts,es,None,lambda code,*a:repairs.append(code))
            self.assertEqual('completed_ordinary_award_precedes_later_turnover' in repairs,expected)
            self.assertEqual(len(next(a for a in out if a['kind']=='ft_trip')['events']),2)
            self.assertEqual(next(a for a in out if a['id']==7)['kind'],'to')

    def test_later_opponent_shot_does_not_place_rebound_before_earlier_ft_award(self):
        import ordering
        rows=game([event('Layup','B',clock='19:02',result='missed',value=2),
                   event('Defensive Rebound',clock='19:01',text='Teammate, rebound defensive'),
                   event('Commits Foul','B',text='Other, foul personal shooting;2freethrow;'),
                   event('Draw Foul',text='Player, foulon'),
                   event('Free Throw',result='made',value=1,text='Player, freethrow 1of2 made'),
                   event('Layup','B',result='missed',value=2),
                   event('Defensive Rebound',text='Player, rebound defensive'),
                   event('Free Throw',result='made',value=1,text='Player, freethrow 2of2 made')])
        es=normalize(rows,lambda *a,**kw:None)
        actions=ordering.prepare(es,lambda *a,**kw:None,lambda *a:None)
        out=ordinary_award_evidence(actions,es,None,lambda *a:None)
        self.assertFalse(next(a for a in out if a['kind']=='dreb').get('must_follow_ids'))
        self.assertFalse(next(a for a in out if a['kind']=='foul').get('must_follow_ids'))
        solved=ordering.solve(out,['A','B'],[1],lambda *a,**kw:None,lambda *a:None)
        self.assertIsNotNone(solved)

    def test_replacement_and_one_keeps_separately_assigned_special_award(self):
        import ordering
        rows=game([event('Layup',result='made',value=2,text='Scorer, 2pt layup made'),
                   event('Commits Foul',text='Teammate, foul technical contactdeadball;2freethrow;'),
                   event('Turnover',text='Teammate, turnover offensive'),
                   event('Commits Foul','B',text='Other, foul personal shooting;1freethrow;'),
                   event('Draw Foul',text='Scorer, foulon'),
                   event('Free Throw',result='made',value=1,text='Substitute, freethrow 1of1 made'),
                   event('Free Throw','B',result='made',value=1,text='Other, freethrow 1of2 made'),
                   event('Free Throw','B',result='made',value=1,text='Other, freethrow 2of2 made')])
        for complete in [True,False]:
            es=normalize(rows if complete else rows[:-2]+rows[-1:],lambda *a,**kw:None)
            actions=ordering.prepare(es,lambda *a,**kw:None,lambda *a:None)
            out=ordinary_award_evidence(actions,es,None,lambda *a:None)
            merged=[a for a in out if a['kind']=='and_one']
            self.assertEqual(bool(merged),complete)
            if complete:
                self.assertEqual([e['player'] for e in merged[0]['events']],['scorer','substitute'])
                self.assertTrue(merged[0]['penalty_shooter_identity_uncertain'])
                self.assertEqual(len(next(a for a in out if a['kind']=='retained_ft')['events']),2)

    def test_refresh_propagates_held_proof_without_changing_action_groups(self):
        acts,es=prepare([event('Offensive Rebound',clock='19:01'),
                        event('Jumpball (held ball)',clock='19:00',text='Team, jumpball heldball'),
                        event('Commits Foul',clock='18:50',text='Player, foul personal'),
                        event('Draw Foul','B',clock='18:50',text='Other, foulon')])
        acts=ordinary_award_evidence(acts,es,None,lambda *a:None)
        foul=next(a for a in acts if a['kind']=='foul')
        self.assertFalse(foul.get('observed_foul_award'))
        held=next(a for a in acts if a['kind']=='held');held.update(held_retention_proven=True,held_retention_team='A')
        before=deepcopy(acts);repairs=[]
        out=refresh_ordinary_foul_awards(acts,es,None,lambda code,*a:repairs.append(code))
        self.assertEqual(acts,before)
        self.assertEqual([(a['id'],a['kind'],a['time'],a['events']) for a in out],[(a['id'],a['kind'],a['time'],a['events']) for a in before])
        self.assertTrue(next(a for a in out if a['kind']=='foul')['observed_foul_award'])
        self.assertEqual(repairs,['ordinary_award_after_independent_control_proof'])

    def test_refresh_preserves_existing_root_and_retained_awards(self):
        acts,es=prepare([event('Commits Foul',text='Player, foul personal'),event('Draw Foul','B')])
        foul=next(a for a in acts if a['kind']=='foul')
        foul.update(observed_foul_award=True,observed_rebound_control=True,custom_root_evidence=[9])
        before=deepcopy(acts)
        self.assertEqual(refresh_ordinary_foul_awards(acts,es,None,lambda *a:None),before)

    def test_same_clock_second_chance_shot_proves_held_continuation(self):
        acts,es=prepare([event('Layup',clock='19:01',result='missed',value=2),
                        event('Offensive Rebound',clock='19:00'),
                        event('Jumpball (held ball)',clock='19:00',text='Team, jumpball heldball'),
                        event('Layup',clock='19:00',result='made',value=2,text='Other, 2pt layup 2ndchance; made')])
        out=ordinary_award_evidence(acts,es,None,lambda *a:None);by_id={a['id']:a for a in out}
        self.assertEqual(by_id[3]['held_retention_team'],'A')
        self.assertEqual(by_id[3]['must_follow_ids'],[2]);self.assertEqual(by_id[4]['must_follow_ids'],[3])
        # A separate fixture without the explicit continuation remains unknown.
        acts,es=prepare([event('Layup',clock='19:01',result='missed',value=2),
                        event('Offensive Rebound',clock='19:00'),
                        event('Jumpball (held ball)',clock='19:00',text='Team, jumpball heldball'),
                        event('Layup',clock='19:00',result='made',value=2)])
        out=ordinary_award_evidence(acts,es,None,lambda *a:None)
        self.assertFalse(next(a for a in out if a['kind']=='held').get('held_retention_proven'))

    def test_second_chance_ft_can_follow_teammate_or_team_rebound(self):
        for rebounder in ['Teammate','Team']:
            acts,es=prepare([event('Layup',clock='19:01',result='missed',value=2),
                            event('Offensive Rebound',clock='19:00',text=f'{rebounder}, rebound offensive'),
                            event('Commits Foul','B',clock='19:00',text='Other, foul personal 2freethrow;'),
                            event('Draw Foul',clock='19:00',text='Player, foulon'),
                            event('Free Throw',clock='19:00',result='made',value=1,text='Player, freethrow 1of2 2ndchance; made'),
                            event('Free Throw',clock='19:00',result='missed',value=1,text='Player, freethrow 2of2 2ndchance; missed')])
            result=ordinary_award_evidence(acts,es,None,lambda *a:None)
            self.assertEqual(next(a for a in result if a['kind']=='foul')['must_follow_ids'],[2])
            self.assertEqual(next(a for a in result if a['kind']=='oreb')['player'],rebounder.casefold())

    def test_competing_second_chance_rebounds_do_not_choose_one(self):
        acts,es=prepare([event('Layup',clock='19:01',result='missed',value=2),
                        event('Offensive Rebound',clock='19:00',text='First, rebound offensive'),
                        event('Offensive Rebound',clock='19:00',text='Second, rebound offensive'),
                        event('Commits Foul','B',clock='19:00',text='Other, foul personal 2freethrow;'),
                        event('Draw Foul',clock='19:00',text='Player, foulon'),
                        event('Free Throw',clock='19:00',result='made',value=1,text='Player, freethrow 1of2 2ndchance; made'),
                        event('Free Throw',clock='19:00',result='missed',value=1,text='Player, freethrow 2of2 2ndchance; missed')])
        result=ordinary_award_evidence(acts,es,None,lambda *a:None)
        self.assertFalse(next(a for a in result if a['kind']=='foul').get('must_follow_ids'))

    def test_completed_earlier_award_cannot_claim_later_repeated_shooter_trip(self):
        import ordering
        rows=game([event('Commits Foul','B',clock='19:05',text='Other, foul personal 2freethrow;'),
                   event('Draw Foul',clock='19:05',text='Player, foulon'),
                   event('Free Throw',clock='19:05',result='made',value=1,text='Player, freethrow 1of2 made'),
                   event('Free Throw',clock='19:05',result='made',value=1,text='Player, freethrow 2of2 made'),
                   event('Layup','B',clock='19:00',result='made',value=2),
                   event('Commits Foul','B',clock='19:00',text='Other, foul personal 2freethrow;'),
                   event('Draw Foul',clock='19:00',text='Player, foulon'),
                   event('Free Throw',clock='19:00',result='made',value=1,text='Player, freethrow 1of2 made'),
                   event('Free Throw',clock='19:00',result='made',value=1,text='Player, freethrow 2of2 made')])
        es=normalize(rows,lambda *a,**kw:None)
        acts=ordering.prepare(es,lambda *a,**kw:None,lambda *a:None)
        result=ordinary_award_evidence(acts,es,None,lambda *a:None)
        trip=next(a for a in result if a['kind']=='ft_trip' and a['time']==60)
        self.assertEqual(trip['must_follow_ids'],[6])

    def test_second_chance_miss_then_named_rebounder_ft_chain(self):
        acts,es=prepare([
            event('Layup','B',clock='19:01',result='missed',value=2),
            event('Offensive Rebound','B',clock='19:00',text='Other, rebound offensive'),
            event('Tip In','B',clock='19:00',result='missed',value=2,text='Other, 2pt tipin 2ndchance; missed'),
            event('Defensive Rebound',clock='19:00',text='Player, rebound defensive'),
            event('Commits Foul','B',clock='19:00',text='Other, foul personal 2freethrow;'),
            event('Draw Foul',clock='19:00',text='Player, foulon'),
            event('Free Throw',clock='19:00',result='made',value=1,text='Player, freethrow 1of2 made'),
            event('Free Throw',clock='19:00',result='made',value=1,text='Player, freethrow 2of2 made')])
        result=ordinary_award_evidence(acts,es,None,lambda *a:None)
        by_id={a['id']:a for a in result}
        self.assertEqual(by_id[3]['must_follow_ids'],[2])
        self.assertEqual(by_id[4]['must_follow_ids'],[3])
        self.assertEqual(by_id[5]['must_follow_ids'],[4])

    def test_non_ft_award_cannot_choose_unknown_held_outcome(self):
        acts,es=prepare([event('Jumpball (held ball)',clock='19:01',text='Team, jumpball heldball'),
                        event('Commits Foul','B',text='Defender, foul personal'),
                        event('Draw Foul',text='Player, foulon')])
        next(a for a in acts if a['kind']=='foul')['observed_foul_award']=True
        result=ordinary_award_evidence(acts,es,None,lambda *a:None)
        self.assertFalse(next(a for a in result if a['kind']=='foul').get('observed_foul_award',False))

    def test_explicit_looseball_foul_follows_observed_fouler_rebound(self):
        acts,es=prepare([event('Layup','B',clock='19:01',result='missed',value=2),
                        event('Defensive Rebound',text='Rebounder, rebound defensive'),
                        event('Commits Foul',text='Teammate, foul personal looseball;'),
                        event('Draw Foul','B',text='Other, foulon')])
        result=ordinary_award_evidence(acts,es,None,lambda *a:None)
        foul=next(a for a in result if a['kind']=='foul');rebound=next(a for a in result if a['kind']=='dreb')
        self.assertTrue(foul['observed_rebound_control']);self.assertTrue(foul['observed_foul_award'])
        self.assertEqual(foul['must_follow_ids'],[rebound['id']])

    def test_named_defensive_rebounder_fts_have_full_causal_chain(self):
        acts,es=prepare([event('Layup','B',result='missed',value=2),
                        event('Free Throw',result='missed',value=1,text='Player, freethrow 1of2 missed'),
                        event('Draw Foul',text='Player, foulon'),
                        event('Commits Foul','B',text='Other, foul personal 2freethrow;'),
                        event('Defensive Rebound',text='Player, rebound defensive'),
                        event('Free Throw',result='made',value=1,text='Player, freethrow 2of2 made')])
        result=ordinary_award_evidence(acts,es,None,lambda *a:None)
        rebound=next(a for a in result if a['kind']=='dreb');foul=next(a for a in result if a['kind']=='foul')
        trip=next(a for a in result if a['kind']=='ft_trip');miss=next(a for a in result if a['kind']=='fg')
        self.assertEqual(rebound['must_follow_ids'],[miss['id']]);self.assertEqual(foul['must_follow_ids'],[rebound['id']])
        self.assertEqual(trip['must_follow_ids'],[foul['id']])

    def test_explicit_shooting_award_with_drawn_beneficiary(self):
        acts,es=prepare([event('Layup','B',clock='19:01',result='made',value=2),
                        event('Commits Foul',text='Player, foul personal shooting;2freethrow;'),
                        event('Draw Foul','B',text='Other, foulon')])
        before=deepcopy(acts)
        result=ordinary_award_evidence(acts,es,None,lambda *a:None)
        foul=next(a for a in result if a['kind']=='foul')
        self.assertTrue(foul['observed_foul_award'])
        self.assertTrue(foul['uncertain_control_start'])
        self.assertEqual(acts,before)
        self.assertIn(((1,-1),0,-1),transitions((0,-1),foul,['A','B'],1200))

    def test_defensive_foul_does_not_create_an_extra_control_change(self):
        acts,es=prepare([event('Commits Foul',text='Player, foul personal shooting;2freethrow;'),
                        event('Draw Foul','B',text='Other, foulon')])
        foul=ordinary_award_evidence(acts,es,None,lambda *a:None)[0]
        self.assertTrue(all(end==-1 for _,end,_ in transitions((1,-1),foul,['A','B'],1200)))

    def test_recorded_turnover_prevents_duplicate_award_transfer(self):
        acts,es=prepare([event('Turnover'),event('Commits Foul',text='Player, foul personal shooting;2freethrow;'),
                        event('Draw Foul','B',text='Other, foulon')])
        result=ordinary_award_evidence(acts,es,None,lambda *a:None)
        self.assertFalse(next(a for a in result if a['kind']=='foul').get('observed_foul_award',False))

    def test_unique_matching_ft_trip_is_award_evidence_without_drawn_row(self):
        acts,es=prepare([event('Layup','B',clock='19:01',result='made',value=2),
                        event('Commits Foul',text='Player, foul personal 2freethrow;'),
                        event('Free Throw','B',clock='18:49',result='made',value=1,text='Other, freethrow 1of2 made'),
                        event('Free Throw','B',clock='18:49',result='made',value=1,text='Other, freethrow 2of2 made')])
        foul=next(a for a in ordinary_award_evidence(acts,es,None,lambda *a:None) if a['kind']=='foul')
        self.assertTrue(foul['observed_foul_award'])
        self.assertEqual(foul['foul_award_beneficiary'],'B')

    def test_mixed_penalties_are_not_reinterpreted_as_simple_award(self):
        acts,es=prepare([event('Commits Foul',text='Player, foul personal shooting;2freethrow;'),
                        event('Draw Foul','B',text='Other, foulon'),
                        event('Commits Foul','B',text='Other, foul technical classa;2freethrow;')])
        self.assertFalse(any(a.get('observed_foul_award') for a in ordinary_award_evidence(acts,es,None,lambda *a:None)))

    def test_unique_one_shot_award_allows_replacement_shooter_for_count(self):
        acts,es=prepare([event('Layup',result='made',value=2,text='Scorer, 2pt layup made'),
                        event('Commits Foul','B',text='Defender, foul personal shooting;1freethrow;'),
                        event('Free Throw',clock='18:59',result='missed',value=1,text='Replacement, freethrow 1of1 missed')])
        result=ordinary_award_evidence(acts,es,None,lambda *a:None)
        grouped=next(a for a in result if a['kind']=='and_one')
        self.assertEqual([e['player'] for e in grouped['events']],['scorer','replacement'])
        self.assertEqual(sum(e['points'] for e in grouped['events']),2)
        from additional_control import resolved_one_shot_ambiguities
        self.assertEqual(resolved_one_shot_ambiguities(result),{grouped['id']})

    def test_long_explicit_one_shot_award_groups_without_extra_live_action(self):
        acts,es=prepare([event('Layup',result='made',value=2),
                        event('Commits Foul','B',clock='18:50',text='Defender, foul personal shooting;1freethrow;'),
                        event('Free Throw',clock='18:36',result='made',value=1,text='Player, freethrow 1of1 made')])
        self.assertTrue(any(a['kind']=='and_one' for a in ordinary_award_evidence(acts,es,None,lambda *a:None)))
        extra=normalize(game([event('Turnover','B',clock='18:45')]),lambda *a,**k:None)[0]
        extra['id']=100
        self.assertFalse(any(a['kind']=='and_one' for a in ordinary_award_evidence(acts+[{**extra,'events':[extra]}],es+[extra],None,lambda *a:None)))

    def test_shooting_foul_and_lane_violation_need_no_nullified_fta(self):
        acts,es=prepare([event('Layup',result='made',value=2),
                        event('Commits Foul','B',text='Defender, foul personal shooting;'),
                        event('Turnover',text='Teammate, turnover laneviolation')])
        result=ordinary_award_evidence(acts,es,None,lambda *a:None)
        compound=next(a for a in result if a['kind']=='and_one_violation')
        self.assertEqual([e['kind'] for e in compound['events']],['fg','to'])
        self.assertFalse(any(e['kind']=='ft' for a in result for e in a['events']))

    def test_same_clock_retained_penalty_keeps_both_basket_interpretations(self):
        acts,es=prepare([event('Layup',result='made',value=2),
                        event('Commits Foul','B',text='Defender, foul personal flagrant1;2freethrow;'),
                        event('Free Throw',result='made',value=1,text='Player, freethrow 1of2 made'),
                        event('Free Throw',result='made',value=1,text='Player, freethrow 2of2 made')])
        next(a for a in acts if a['kind']=='ft_trip')['kind']='retained_ft'
        result=ordinary_award_evidence(acts,es,None,lambda *a:None)
        fg=next(a for a in result if a['kind']=='fg')
        self.assertTrue(fg['retention_candidate'])
        ends={ended for _,ended,_ in transitions((0,-1),fg,['A','B'],1200)}
        self.assertEqual(ends,{-1,0})

    def test_lane_violation_with_mixed_fouls_stays_unresolved(self):
        acts,es=prepare([event('Layup',result='made',value=2),
                        event('Commits Foul','B',text='Defender, foul personal shooting;'),
                        event('Commits Foul',text='Teammate, foul technical classa;'),
                        event('Turnover',text='Teammate, turnover laneviolation')])
        result=ordinary_award_evidence(acts,es,None,lambda *a:None)
        self.assertFalse(any(a['kind']=='and_one_violation' for a in result))

    def test_ft_group_causally_follows_its_unique_awarding_foul(self):
        acts,es=prepare([event('Free Throw',clock='08:39',result='made',value=1,text='Player, freethrow 1of1 made'),
                        event('Layup',clock='08:38',result='made',value=2),
                        event('Commits Foul','B',clock='08:38',text='Defender, foul personal shooting;1freethrow;')])
        result=ordinary_award_evidence(acts,es,None,lambda *a:None)
        group=next(a for a in result if a['kind']=='and_one');foul=next(a for a in result if a['kind']=='foul')
        self.assertEqual(group['must_follow_ids'],[foul['id']])
        self.assertLessEqual(foul['time'],group['time'])

    def test_later_awarding_foul_keeps_raw_clock(self):
        acts,es=prepare([event('Free Throw',clock='08:39',result='made',value=1,text='Player, freethrow 1of1 made'),
                        event('Commits Foul','B',clock='08:38',text='Defender, foul personal shooting;1freethrow;')])
        old_time=es[1]['time'];repairs=[]
        result=ordinary_award_evidence(acts,es,None,lambda *a:repairs.append(a))
        group=next(a for a in result if a['kind']=='ft_trip');foul=next(a for a in result if a['kind']=='foul')
        self.assertEqual(group['must_follow_ids'],[foul['id']])
        self.assertEqual(foul['time'],group['time'])
        self.assertEqual(foul['events'][0]['time'],old_time)
        self.assertEqual(repairs[0][0],'awarding_foul_before_own_ft_group')

    def test_bonus_front_end_recorded_one_of_one_follows_foul(self):
        acts,es=prepare([event('Commits Foul','B',text='Defender, foul personal oneandone;'),
                        event('Free Throw',result='missed',value=1,text='Player, freethrow 1of1 missed')])
        result=ordinary_award_evidence(acts,es,None,lambda *a:None)
        group=next(a for a in result if a['kind']=='ft_trip');foul=next(a for a in result if a['kind']=='foul')
        self.assertEqual(group['must_follow_ids'],[foul['id']])

    def test_lane_violation_compound_follows_its_awarding_foul(self):
        from control_repairs import repair_actions
        acts,es=prepare([event('Commits Foul','B',text='Defender, foul personal shooting;2freethrow;'),
                        event('Draw Foul',text='Player, foulon'),
                        event('Free Throw',result='made',value=1,text='Player, freethrow 1of2 made'),
                        event('Turnover',text='Player, turnover laneviolation')])
        acts,_=repair_actions(acts,es,lambda *a:None,lambda *a:None)
        result=ordinary_award_evidence(acts,es,None,lambda *a:None)
        group=next(a for a in result if a.get('ft_violation'));foul=next(a for a in result if a['kind']=='foul')
        self.assertEqual(group['must_follow_ids'],[foul['id']])

    def test_bare_personal_foul_links_matching_drawn_shooter(self):
        acts,es=prepare([event('Commits Foul','B',text='Defender, foul personal'),
                        event('Draw Foul',text='Player, foulon'),
                        event('Free Throw',result='made',value=1,text='Player, freethrow 1of2 made'),
                        event('Free Throw',result='made',value=1,text='Player, freethrow 2of2 made')])
        result=ordinary_award_evidence(acts,es,None,lambda *a:None)
        group=next(a for a in result if a['kind']=='ft_trip');foul=next(a for a in result if a['kind']=='foul')
        self.assertEqual(group['must_follow_ids'],[foul['id']])
        es[1]['player']='different'
        result=ordinary_award_evidence(acts,es,None,lambda *a:None)
        self.assertFalse(next(a for a in result if a['kind']=='ft_trip').get('must_follow_ids'))

    def test_explicit_two_shot_award_and_lane_violation_preserve_one_actual_fta(self):
        acts,es=prepare([event('Free Throw',result='missed',value=1,text='Player, freethrow 1of1 missed'),
                        event('Commits Foul','B',text='Defender, foul personal shooting;2freethrow;'),
                        event('Draw Foul',text='Player, foulon'),
                        event('Turnover',text='Player, turnover laneviolation')])
        result=ordinary_award_evidence(acts,es,None,lambda *a:None)
        group=next(a for a in result if a.get('ft_violation'));foul=next(a for a in result if a['kind']=='foul')
        self.assertEqual(group['must_follow_ids'],[foul['id']])
        self.assertEqual([e['kind'] for e in group['events']],['ft','to'])
        self.assertEqual(group['events'][0]['attempts'],1)

    def test_second_chance_fts_follow_shooters_rebound_before_award(self):
        from reconstruct import reconstruct
        rows=game([event('Layup',clock='19:01',result='missed',value=2),
                   event('Offensive Rebound',text='Player, rebound offensive'),
                   event('Commits Foul','B',text='Defender, foul personal shooting;2freethrow;'),
                   event('Draw Foul',text='Player, foulon'),
                   event('Free Throw',result='made',value=1,text='Player, freethrow 1of2 2ndchance; made'),
                   event('Free Throw',result='missed',value=1,text='Player, freethrow 2of2 2ndchance; missed'),
                   event('Defensive Rebound','B'),
                   event('Commits Foul',clock='18:42',text='Player, foul personal'),
                   event('Draw Foul','B',clock='18:42',text='Other, foulon'),
                   event('Layup','B',clock='18:30',result='made',value=2)])
        result=reconstruct(rows)
        self.assertTrue(result['boundary_eligible'])
        self.assertEqual(result['period_count_proof'][0],(2,1))
        self.assertIn('second_chance_ft_after_named_offensive_rebound',{r['code'] for r in result['repairs']})

    def test_challenge_record_is_not_an_extra_foul(self):
        acts,es=prepare([event('Layup','B',clock='19:01',result='made',value=2),
                        event('Commits Foul',text='Player, foul personal shooting;'),
                        event('Draw Foul','B',text='Other, foulon'),
                        event('Commits Foul','B',text='Team, headcoachchallenge foul accepted;')])
        repairs=[]
        result=ordinary_award_evidence(acts,es,None,lambda *a:repairs.append(a))
        self.assertTrue(next(a for a in result if a['kind']=='foul')['observed_foul_award'])
        self.assertEqual(result[3]['kind'],'deadball')
        self.assertEqual(len(repairs),1)

    def test_named_defensive_rebounder_foul_late_rebound_window(self):
        from reconstruct import reconstruct
        rows=game([event('Layup',clock='19:02',result='missed',value=2),
                   event('Commits Foul',clock='19:00',text='Player, foul personal'),
                   event('Draw Foul','B',clock='19:00',text='Rebounder, foulon'),
                   event('Defensive Rebound','B',clock='18:58',text='Rebounder, rebound defensive'),
                   event('Turnover','B',clock='18:40')])
        result=reconstruct(rows)
        self.assertTrue(result['boundary_eligible'])
        self.assertTrue(result['uncertain_event_clocks'])
        self.assertEqual(result['period_count_proof'][0],(2,1))
        rows[3]['event_description']='Different, rebound defensive'
        self.assertTrue(reconstruct(rows)['boundary_eligible'])
        rows[3]['event_team']='A'
        self.assertFalse(reconstruct(rows)['boundary_eligible'])

    def test_nonshooting_award_after_unique_fouler_dreb_is_control_evidence(self):
        acts,es=prepare([event('Layup','B',clock='19:01',result='missed',value=2),
                        event('Commits Foul',text='Fouler, foul personal'),
                        event('Draw Foul','B',text='Beneficiary, foulon'),
                        event('Defensive Rebound',text='Rebounder, rebound defensive')])
        result=ordinary_award_evidence(acts,es,None,lambda *a:None)
        foul=next(a for a in result if a['kind']=='foul');reb=next(a for a in result if a['kind']=='dreb')
        self.assertTrue(foul['observed_rebound_control']);self.assertTrue(foul['observed_foul_award'])
        self.assertEqual(foul['must_follow_ids'],[reb['id']])

    def test_nonshooting_dreb_exception_rejects_nearby_ft_and_other_miss(self):
        base=[event('Layup','B',clock='19:01',result='missed',value=2),
              event('Commits Foul',text='Fouler, foul personal'),
              event('Draw Foul','B',text='Beneficiary, foulon'),
              event('Defensive Rebound',text='Rebounder, rebound defensive')]
        for extra in [event('Free Throw','B',result='missed',value=1,text='Beneficiary, freethrow 1of1 missed'),
                      event('Layup','B',result='missed',value=2)]:
            acts,es=prepare(base+[extra]);result=ordinary_award_evidence(acts,es,None,lambda *a:None)
            foul=next(a for a in result if a['kind']=='foul')
            self.assertFalse(foul.get('observed_rebound_control',False))

    def test_generic_rebound_foul_window_keeps_five_second_bound_without_exact_drawn_clock(self):
        from reconstruct import reconstruct
        rows=game([event('Layup',clock='19:02',result='missed',value=2),
                   event('Commits Foul',clock='19:00',text='Player, foul personal'),
                   event('Draw Foul','B',clock='18:59',text='Rebounder, foulon'),
                   event('Defensive Rebound','B',clock='18:54',text='Rebounder, rebound defensive')])
        self.assertFalse(reconstruct(rows)['boundary_eligible'])

    def test_ordinary_ft_award_does_not_assume_optional_held_transfer(self):
        acts,es=prepare([event('Jumpball (held ball)',clock='19:01',text='Team, jumpball heldball'),
                        event('Commits Foul','B',text='Defender, foul personal shooting;2freethrow;'),
                        event('Draw Foul',text='Player, foulon'),
                        event('Free Throw',result='made',value=1,text='Player, freethrow 1of2 made'),
                        event('Free Throw',result='made',value=1,text='Player, freethrow 2of2 made')])
        result=ordinary_award_evidence(acts,es,None,lambda *a:None)
        foul=next(a for a in result if a['kind']=='foul')
        self.assertFalse(foul.get('observed_foul_award',False))
        self.assertNotEqual(foul['foul_award_prior_control_proof']['owners'],[0])

    def test_same_clock_miss_before_foul_can_anchor_late_named_rebound(self):
        from reconstruct import reconstruct
        rows=game([event('Layup','B',clock='19:10',result='made',value=2),
                   event('Layup',clock='19:00',result='missed',value=2),
                   event('Commits Foul',clock='19:00',text='Player, foul personal'),
                   event('Draw Foul','B',clock='19:00',text='Rebounder, foulon'),
                   event('Defensive Rebound','B',clock='18:59',text='Rebounder, rebound defensive'),
                   event('Turnover','B',clock='18:40')])
        result=reconstruct(rows)
        self.assertTrue(result['boundary_eligible'])
        self.assertTrue(result['uncertain_event_clocks'])

    def test_second_chance_group_orders_rebound_logged_before_same_clock_miss(self):
        acts,es=prepare([event('Offensive Rebound',text='Player, rebound offensive'),
                        event('Layup',result='missed',value=2,text='Other, 2pt layup missed'),
                        event('Layup',result='made',value=2,text='Player, 2pt layup 2ndchance; made'),
                        event('Commits Foul','B',text='Defender, foul personal shooting;1freethrow;'),
                        event('Draw Foul',text='Player, foulon'),
                        event('Free Throw',result='missed',value=1,text='Player, freethrow 1of1 2ndchance; missed')])
        result=ordinary_award_evidence(acts,es,None,lambda *a:None)
        rebound=next(a for a in result if a['kind']=='oreb');miss=next(a for a in result if a['kind']=='fg')
        foul=next(a for a in result if a['kind']=='foul');group=next(a for a in result if a['kind']=='and_one')
        self.assertEqual(rebound['must_follow_ids'],[miss['id']])
        self.assertEqual(foul['must_follow_ids'],[rebound['id']])
        self.assertEqual(group['must_follow_ids'],[foul['id']])

    def test_explicit_second_chance_fts_prove_named_team_held_retention(self):
        acts,es=prepare([event('Layup',clock='19:01',result='missed',value=2),
                        event('Offensive Rebound',text='Player, rebound offensive'),
                        event('Jumpball (held ball)',text='Team, jumpball heldball'),
                        event('Commits Foul','B',clock='18:57',text='Defender, foul personal shooting;2freethrow;'),
                        event('Free Throw',clock='18:57',result='made',value=1,text='Player, freethrow 1of2 2ndchance; made'),
                        event('Free Throw',clock='18:57',result='missed',value=1,text='Player, freethrow 2of2 2ndchance; missed')])
        result=ordinary_award_evidence(acts,es,None,lambda *a:None)
        held=next(a for a in result if a['kind']=='held')
        self.assertTrue(held['held_retention_proven'])
        self.assertEqual(held['held_retention_team'],'A')


if __name__=='__main__':unittest.main()
