import unittest
from reconstruct import normalize,reconstruct
from test_reconstruct import event, game
from penalties import classify_trips, split_ft_groups, merge_numbered_partials, repair_numbered_penalty_groups
from cross_source import cross_source_penalty_clocks


def classify(raw):
    issues,repairs=[],[]
    events=normalize(game(raw),lambda *args,**kwargs:None)
    groups={}
    for e in events:
        if e['kind']=='ft':
            groups.setdefault((e['period'],e['time'],e['team'],e['player'],e['attempts']),[]).append(e)
    def issue(code,ids=None,detail=None):issues.append(code)
    def repair(code,es,detail):repairs.append(code)
    trips=[]
    for shots in repair_numbered_penalty_groups(list(groups.values()),events,repair):
        for chunk in split_ft_groups(shots,events,issue,repair):
            chunk=sorted(chunk,key=lambda e:e['attempt'] or 0)
            trips.append({**chunk[0],'kind':'ft_trip','events':chunk,'result':chunk[-1]['result']})
    trips=merge_numbered_partials(trips,events,repair)
    tos=classify_trips(events,trips,issue,repair)
    return trips,tos,issues,repairs,events


def ft(team='A',player='Shooter',made=True):
    return [event('Free Throw',team,result='made',value=1,text=f'{player}, freethrow 1of2 made'),
            event('Free Throw',team,result='made' if made else 'missed',value=1,text=f'{player}, freethrow 2of2 '+('made' if made else 'missed'))]


class PenaltyTests(unittest.TestCase):
    def multiple_coach_rows(self):
        return [event('Free Throw','A',result='missed',value=1,text='Selected, freethrow 1of1 missed'),
                event('Deadball Rebound','A',text='Team, rebound offensivedeadball'),
                event('Commits Foul','B',text='Team, foul coachTechnical classa;1freethrow;'),
                event('Commits Foul','B',text='Team, foul coachTechnical classa;1freethrow;'),
                event('Commits Foul','B',text='Defender, foul personal shooting;2freethrow;'),
                event('Draw Foul','A',text='Shooter, foulon'),
                event('Free Throw','A',result='made',value=1,text='Selected, freethrow 1of1 made'),
                event('Free Throw','A',result='made',value=1,text='Selected, freethrow 1of2 made'),
                event('Free Throw','A',result='missed',value=1,text='Shooter, freethrow 1of2 missed'),
                event('Deadball Rebound','A',text='Team, rebound offensivedeadball'),
                event('Free Throw','A',result='made',value=1,text='Selected, freethrow 2of2 made'),
                event('Free Throw','A',result='made',value=1,text='Shooter, freethrow 2of2 made')]

    def test_multiple_coach_actual_attempt_multiset_preserves_all_source_labels(self):
        raw=self.multiple_coach_rows()
        trips,_,issues,repairs,events=classify(raw)
        self.assertFalse(issues)
        technical=[t for t in trips if t['kind']=='technical_ft']
        self.assertEqual(len(technical),3)
        self.assertEqual(sorted(e['id'] for t in technical for e in t['events']),[1,7,8,11])
        self.assertEqual([(e['attempt'],e['attempts']) for e in events if e['id'] in [1,7,8,11]],[(1,1),(1,1),(1,2),(2,2)])
        self.assertEqual([e['award'] for e in events if e['id'] in [3,4]],[1,1])
        self.assertTrue(all(t['multiple_coach_technical_count_multiset'] for t in technical))
        self.assertTrue(all(t['penalty_ids']==[3,4] and 'penalty_id' not in t for t in technical))
        self.assertTrue(all(t['penalty_assignment_identity_uncertain'] and t['penalty_award_metadata_uncertain'] for t in technical))
        ordinary=next(t for t in trips if t['kind']=='ft_trip')
        self.assertEqual([e['id'] for e in ordinary['events']],[9,12])
        self.assertEqual(ordinary['penalty_id'],5)
        self.assertIn('multiple_coach_actual_ft_count_multiset',repairs)
        r=reconstruct(game(raw+[event('Layup','B',clock='18:50',result='made',value=2)]))
        self.assertTrue(r['boundary_eligible'],r['issues'])
        self.assertEqual(r['scoring'],r['allocated_scoring'])

    def test_multiple_coach_multiset_rejects_missing_or_competing_attempt_evidence(self):
        variants=[]
        raw=self.multiple_coach_rows();raw.pop(6);variants.append(raw)
        raw=self.multiple_coach_rows();raw[10]['event_description']='Selected, freethrow 1of2 made';variants.append(raw)
        raw=self.multiple_coach_rows();raw[5]['event_description']='Selected, foulon';variants.append(raw)
        raw=self.multiple_coach_rows();raw[5]['event_description']='Other, foulon';variants.append(raw)
        raw=self.multiple_coach_rows();raw[6]['clock']='18:59';variants.append(raw)
        raw=self.multiple_coach_rows();raw[6]['event_description']='Replacement, freethrow 1of1 made';variants.append(raw)
        for raw in variants:
            _,_,_,repairs,_=classify(raw)
            self.assertNotIn('multiple_coach_actual_ft_count_multiset',repairs)

    def test_multiple_coach_multiset_rejects_other_penalty_classes_and_live_phases(self):
        variants=[]
        raw=self.multiple_coach_rows();raw[2]['event_description']='Team, foul adminTechnical classb;1freethrow;';variants.append(raw)
        raw=self.multiple_coach_rows();raw.pop(2);variants.append(raw)
        raw=self.multiple_coach_rows();raw[2]['event_description']='Individual, foul technical classa;1freethrow;';variants.append(raw)
        extras=[event('Commits Foul','B',text='Other, foul personal'),
                event('Turnover','B',text='Team, turnover offensive team;'),
                event('Jumpball (held ball)','A',text='Team, jumpball heldball'),
                event('Layup','A',result='made',value=2)]
        variants.extend(self.multiple_coach_rows()+[e] for e in extras)
        for raw in variants:
            _,_,_,repairs,_=classify(raw)
            self.assertNotIn('multiple_coach_actual_ft_count_multiset',repairs)

    def test_canceled_contact_pair_does_not_activate_compound_turnover_alternatives(self):
        penalty=[event('Turnover','B',text='Defender, turnover offensive'),
                 event('Commits Foul','B',text='Defender, foul technical contactdeadball;'),
                 event('Turnover','A',text='Shooter, turnover offensive'),
                 event('Commits Foul','A',text='Shooter, foul technical contactdeadball;')]
        _,turnovers,issues,repairs,events=classify(penalty)
        self.assertFalse(issues)
        self.assertEqual(turnovers,{1,3})
        self.assertIn('offsetting_penalties_with_other_fts',repairs)
        self.assertNotIn('compound_retained_technical_turnover_alternative',repairs)
        self.assertFalse(any(e.get('technical_to_control_uncertain')
                             or e.get('retained_technical_to_control_uncertain') for e in events))
        before=event('Layup','A',clock='19:10',result='made',value=2)
        after=event('Layup','B',clock='18:50',result='made',value=2)
        result=reconstruct(game([before,*penalty,after]))
        control=reconstruct(game([before,after]))
        self.assertTrue(result['boundary_eligible'],result['issues'])
        self.assertEqual(result['counts'],control['counts'])
        self.assertEqual(result['scoring'],control['scoring'])

    def compound_rows(self,*,last_made=True,turnover_text='Defender, turnover offensive'):
        return [
            event('Commits Foul','B',text='Defender, foul personal shooting;2freethrow;'),
            event('Draw Foul','A',text='Shooter, foulon'),
            event('Free Throw','A',result='made',value=1,text='Shooter, freethrow 1of2 made'),
            event('Commits Foul','B',text='Defender, foul technical contactdeadball;2freethrow;'),
            event('Turnover','B',text=turnover_text),
            event('Free Throw','A',result='missed',value=1,text='Shooter, freethrow 1of2 missed'),
            event('Free Throw','A',result='made',value=1,text='Shooter, freethrow 2of2 made'),
            event('Free Throw','A',result='made' if last_made else 'missed',value=1,
                  text='Shooter, freethrow 2of2 '+('made' if last_made else 'missed'))]

    def compound_retained(self,**kwargs):
        return classify(self.compound_rows(**kwargs))

    def test_both_compound_pairings_produce_identical_complete_graph_counts(self):
        from unittest.mock import patch
        import penalties
        raw=[event('Layup','B',clock='19:10',result='made',value=2),*self.compound_rows(),
             event('Layup','A',clock='18:50',result='made',value=2)]
        original=penalties.split_ft_groups
        def alternate(shots,events,issue,repair):
            parts=original(shots,events,issue,repair)
            if len(parts)==2 and parts[0][0].get('compound_ft_control_multiset'):
                return [[parts[0][0],parts[1][1]],[parts[1][0],parts[0][1]]]
            return parts
        first=reconstruct(game(raw))
        with patch('penalties.split_ft_groups',alternate):
            second=reconstruct(game(raw))
        self.assertTrue(first['boundary_eligible'],first['issues'])
        self.assertTrue(second['boundary_eligible'],second['issues'])
        self.assertEqual(first['counts'],second['counts'])
        self.assertEqual(first['scoring'],second['scoring'])
        self.assertEqual(first['scoring'],first['allocated_scoring'])
        self.assertEqual(second['scoring'],second['allocated_scoring'])

    def test_compound_equal_final_results_preserve_both_pairing_options(self):
        trips,turnovers,issues,repairs,events=self.compound_retained()
        self.assertFalse(issues)
        self.assertEqual({t['kind'] for t in trips},{'deadball_ft','retained_ft'})
        self.assertTrue(all(t['penalty_assignment_identity_uncertain'] for t in trips))
        self.assertTrue(all(len(t['compound_ft_pairing_options'])==2 for t in trips))
        self.assertEqual(sorted(e['id'] for t in trips for e in t['events']),[3,6,7,8])
        self.assertEqual([e['attempt'] for e in events if e['kind']=='ft'],[1,1,2,2])
        self.assertEqual(turnovers,{5})
        self.assertTrue(events[4]['retained_technical_to_control_uncertain'])
        self.assertIn('compound_numbered_ft_control_multiset',repairs)

    def test_compound_different_terminal_outcomes_are_not_arbitrarily_paired(self):
        trips,_,issues,repairs,_=self.compound_retained(last_made=False)
        self.assertEqual(len(trips),1)
        self.assertIn('unresolved_penalty_assignment',issues)
        self.assertNotIn('compound_numbered_ft_control_multiset',repairs)

    def test_compound_does_not_statisticalize_offensive_goaltending(self):
        trips,turnovers,_,_,events=self.compound_retained(turnover_text='Defender, turnover offensivegoaltending')
        self.assertNotIn(5,turnovers)
        self.assertFalse(events[4].get('retained_technical_to_control_uncertain'))
        self.assertIn('ft_trip',{t['kind'] for t in trips})

    def test_replacement_shooter_in_resumed_ordinary_cycle_after_technical(self):
        ordinary=ft(player='Original')
        ordinary[0]['event_description']='Replacement, freethrow 1of2 made'
        raw=[event('Draw Foul','A',text='Original, foulon'),
             event('Commits Foul','B',text='Defender, foul personal shooting;2freethrow;'),
             event('Commits Foul','B',text='Team, foul coachTechnical classa;2freethrow;'),
             *ft(player='Original',made=False),*ordinary]
        trips,_,issues,repairs,events=classify(raw)
        self.assertFalse(issues)
        self.assertEqual([t['kind'] for t in trips],['technical_ft','ft_trip'])
        self.assertEqual(trips[1]['result'],'made')
        self.assertEqual([e['player'] for e in trips[1]['events']],['replacement','original'])
        self.assertEqual(sorted(e['id'] for t in trips for e in t['events']),
                         sorted(e['id'] for e in events if e['kind']=='ft'))
        self.assertIn('replacement_shooter_after_technical_penalty',repairs)

    def test_replacement_cycle_requires_technical_assessed_before_first_attempt(self):
        ordinary=ft(player='Original')
        ordinary[0]['event_description']='Replacement, freethrow 1of2 made'
        _,_,_,repairs,_=classify([
            event('Draw Foul','A',text='Original, foulon'),
            event('Commits Foul','B',text='Defender, foul personal shooting;2freethrow;'),
            *ft(player='Original',made=False),
            event('Commits Foul','B',text='Team, foul coachTechnical classa;2freethrow;'),*ordinary])
        self.assertNotIn('replacement_shooter_after_technical_penalty',repairs)

    def test_bonus_marked_technical_uses_complete_distinct_actual_trip(self):
        raw=[event('Draw Foul','A',text='Ordinary, foulon'),
             event('Commits Foul','B',text='Defender, foul personal oneandone;'),
             event('Commits Foul','B',text='Team, foul adminTechnical coachclassb;oneandone;'),
             *ft(player='Technical'),*ft(player='Ordinary',made=False)]
        trips,_,issues,repairs,events=classify(raw)
        self.assertFalse(issues)
        self.assertEqual([t['kind'] for t in trips],['technical_ft','ft_trip'])
        self.assertTrue(trips[0]['penalty_class_uncertain'])
        self.assertEqual(trips[0]['penalty_effective_award'],2)
        self.assertEqual(events[2]['text'],raw[2]['event_description'])
        self.assertIsNone(events[2]['award'])
        self.assertEqual(sum(len(t['events']) for t in trips),4)
        self.assertIn('technical_bonus_label_count_reconciled',repairs)

    def test_explicit_class_b_one_shot_award_cannot_absorb_two_actual_fts(self):
        _,_,issues,repairs,_=classify([
            event('Draw Foul','A',text='Ordinary, foulon'),
            event('Commits Foul','B',text='Defender, foul personal oneandone;'),
            event('Commits Foul','B',text='Team, foul adminTechnical coachclassb;oneandone;1freethrow;'),
            *ft(player='Technical'),*ft(player='Ordinary')])
        self.assertIn('unresolved_penalty_assignment',issues)
        self.assertNotIn('technical_bonus_label_count_reconciled',repairs)

    def test_bonus_marked_technical_requires_distinct_identified_ordinary_shooter(self):
        _,_,issues,repairs,_=classify([
            event('Draw Foul','A',text='Ordinary, foulon'),
            event('Commits Foul','B',text='Defender, foul personal oneandone;'),
            event('Commits Foul','B',text='Team, foul adminTechnical coachclassb;oneandone;'),
            *ft(player='Ordinary'),*ft(player='Ordinary')])
        self.assertIn('unresolved_penalty_assignment',issues)
        self.assertNotIn('technical_bonus_label_count_reconciled',repairs)

    def test_offensive_goaltending_remains_live_beside_class_b_technical(self):
        _,turnovers,issues,_,events=classify([
            event('Turnover','B',text='Defender, turnover offensivegoaltending'),
            event('Commits Foul','B',text='Defender, foul adminTechnical classb;1freethrow;'),
            event('Free Throw','A',result='missed',value=1,text='Shooter, freethrow 1of1 missed')])
        self.assertFalse(issues)
        self.assertNotIn(events[0]['id'],turnovers)
        self.assertEqual(events[0]['kind'],'to')

    def coach_multiset(self,extra=None):
        return classify([
            event('Commits Foul','B',text='Team, foul coachTechnical classa;2freethrow;'),
            event('Turnover','B',text='Team, turnover offensive team;'),
            *ft(),
            event('Turnover','B',text='Team, turnover offensive team;'),
            event('Commits Foul','B',text='Team, foul coachTechnical classa;2freethrow;'),
            *ft(),*(extra or [])])

    def test_two_administered_coach_technicals_match_two_team_turnover_credits(self):
        trips,turnovers,issues,repairs,events=self.coach_multiset()
        self.assertFalse(issues)
        self.assertEqual(len(trips),2)
        self.assertTrue(all(t['kind']=='technical_ft' for t in trips))
        self.assertEqual(turnovers,{e['id'] for e in events if e['kind']=='to' and e['player']=='team'})
        self.assertEqual(len(turnovers),2)
        self.assertIn('coach_technical_turnover_control_multiset',repairs)
        self.assertEqual(sum(len(t['events']) for t in trips),4)

    def test_coach_turnover_multiset_rejects_competing_steal(self):
        _,turnovers,_,repairs,_=self.coach_multiset([
            event('Steal','A',text='Defender, steal')])
        self.assertFalse(turnovers)
        self.assertNotIn('coach_technical_turnover_control_multiset',repairs)

    def test_coach_turnover_multiset_requires_equal_credit_counts(self):
        _,turnovers,_,repairs,_=self.coach_multiset([
            event('Turnover','B',text='Team, turnover offensive team;')])
        self.assertFalse(turnovers)
        self.assertNotIn('coach_technical_turnover_control_multiset',repairs)

    def test_duplicate_equal_coach_charges_have_interchangeable_offset_roles(self):
        trips,turnovers,issues,repairs,events=classify([
            event('Commits Foul','A',text='Team, foul coachTechnical classa;'),
            event('Turnover','A',text='Team, turnover offensive team;'),
            event('Commits Foul','B',text='Team, foul coachTechnical classa;'),
            event('Commits Foul','B',text='Team, foul coachTechnical classa;2freethrow;'),
            event('Turnover','B',text='Team, turnover offensive team;'),*ft()])
        self.assertFalse(issues)
        self.assertEqual(len(trips),1)
        self.assertEqual(trips[0]['kind'],'technical_ft')
        self.assertEqual(turnovers,{e['id'] for e in events if e['kind']=='to' and e['player']=='team'})
        self.assertIn('penalty_assignment_control_invariant',repairs)
        self.assertEqual(len([e for e in events if e['special']]),3)

    def test_different_coach_penalty_classes_do_not_share_offset_identity(self):
        _,_,issues,_,_=classify([
            event('Commits Foul','A',text='Team, foul coachTechnical classa;2freethrow;'),
            event('Commits Foul','B',text='Team, foul coachTechnical classa;2freethrow;'),
            event('Commits Foul','B',text='Team, foul coachTechnical classb;2freethrow;'),*ft()])
        self.assertIn('ambiguous_penalty_assignment',issues)

    def test_coach_turnover_multiset_rejects_competing_ordinary_offensive_foul(self):
        _,turnovers,_,repairs,_=self.coach_multiset([
            event('Commits Foul','B',text='Team, foul offensive')])
        self.assertFalse(turnovers)
        self.assertNotIn('coach_technical_turnover_control_multiset',repairs)

    def putback_technical_rebound(self,*,oreb=True,made=True,putback_player='Putback'):
        return classify([
            event('Layup','A',clock='19:01',result='missed',value=2,text='Putback, 2pt layup missed'),
            *([event('Offensive Rebound','A',text='Putback, rebound offensive')] if oreb else []),
            event('Layup','A',result='made' if made else 'missed',value=2,
                  text=f'{putback_player}, 2pt layup 2ndchance; '+('made' if made else 'missed')),
            event('Commits Foul','B',text='Defender, foul adminTechnical classb;1freethrow;'),
            event('Free Throw','A',result='missed',value=1,text='Shooter, freethrow 1of1 missed'),
            event('Defensive Rebound','B',text='Team, rebound defensive team;')])

    def test_explicit_completed_putback_resolves_prior_miss_before_technical_rebound(self):
        _,_,issues,repairs,events=self.putback_technical_rebound()
        self.assertFalse(issues)
        rebound=next(e for e in events if e['text']=='Team, rebound defensive team;')
        self.assertEqual(rebound['kind'],'deadball')
        self.assertEqual(events[1]['kind'],'oreb')
        self.assertIn('technical_ft_statistical_rebound',repairs)

    def test_putback_proof_requires_recorded_rebound_and_made_same_player_shot(self):
        for arguments in [{'oreb':False},{'made':False},{'putback_player':'SomeoneElse'}]:
            with self.subTest(arguments=arguments):
                _,_,_,_,events=self.putback_technical_rebound(**arguments)
                rebound=next(e for e in events if e['text']=='Team, rebound defensive team;')
                self.assertEqual(rebound['kind'],'dreb')

    def test_completed_ordinary_trip_is_separate_from_later_other_team_technical(self):
        earlier=[{**e,'clock':'19:01'} for e in ft(made=False)]
        trips,_,issues,_,_=classify([
            event('Commits Foul','B',clock='19:01',text='Defender, foul personal 2freethrow;'),
            event('Draw Foul','A',clock='19:01',text='Shooter, foulon'),*earlier,
            event('Defensive Rebound','B',text='Defender, rebound defensive'),
            event('Commits Foul','A',text='Shooter, foul technical classa;')])
        self.assertEqual(trips[0]['kind'],'ft_trip')
        self.assertIn('unadministered_ordinary_technical_marker',issues)
        self.assertNotIn('unresolved_penalty_assignment',issues)

    def test_unique_ordinary_award_in_mixed_penalty_keeps_replacement_identity(self):
        trips,_,issues,repairs,events=classify([
            event('Commits Foul','B',text='DefenderB, foul personal oneandone;'),
            event('Draw Foul','A',text='Original, foulon'),
            event('Commits Foul','A',text='DefenderA, foul technical classa;2freethrow;'),
            *ft(team='B',player='Chosen'),*ft(team='A',player='Replacement')])
        self.assertFalse(issues)
        self.assertEqual([t['kind'] for t in trips],['technical_ft','ft_trip'])
        self.assertTrue(trips[1]['penalty_shooter_identity_uncertain'])
        self.assertEqual(trips[1]['player'],'replacement')
        self.assertEqual(events[1]['player'],'original')
        self.assertIn('ordinary_penalty_shooter_identity_uncertain',repairs)

    def test_replacement_does_not_resolve_control_distinct_ordinary_technical_assignments(self):
        _,_,issues,_,_=classify([
            event('Commits Foul','B',text='DefenderB, foul personal 2freethrow;'),
            event('Draw Foul','A',text='Original, foulon'),
            event('Commits Foul','B',text='DefenderB, foul technical classa;2freethrow;'),
            *ft(player='First',made=True),*ft(player='Second',made=False)])
        self.assertIn('ambiguous_penalty_assignment',issues)

    def test_pending_retained_award_makes_opponents_ordinary_fts_deadball(self):
        trips,_,issues,repairs,_=classify([
            event('Commits Foul','A',text='DefenderA, foul personal 2freethrow;'),
            event('Draw Foul','B',text='ShooterB, foulon'),
            event('Commits Foul','B',text='DefenderB, foul personal flagrant1;2freethrow;'),
            event('Draw Foul','A',text='ShooterA, foulon'),
            *ft(team='B',player='ShooterB',made=False),*ft(team='A',player='ShooterA')])
        self.assertFalse(issues)
        self.assertEqual([t['kind'] for t in trips],['deadball_ft','retained_ft'])
        self.assertIn('ordinary_ft_before_retained_award',repairs)

    def test_completed_ordinary_award_and_live_rebound_precede_later_retained_award(self):
        raw=[event('Commits Foul','B',text='DefenderB, foul personal 2freethrow;'),
             event('Draw Foul','A',text='Shooter, foulon'),*ft(made=False),
             event('Defensive Rebound','B',clock='18:59',text='DefenderB, rebound defensive'),
             event('Commits Foul','B',clock='18:59',text='DefenderB, foul personal flagrant1;2freethrow;'),
             event('Draw Foul','A',clock='18:59',text='Shooter, foulon')]
        later=ft()
        for e in later:e['clock']='18:59'
        trips,_,issues,_,_=classify(raw+later)
        self.assertFalse(issues)
        self.assertEqual([t['kind'] for t in trips],['ft_trip','retained_ft'])
        self.assertNotIn('penalty_id',trips[0])
        self.assertEqual(trips[1]['penalty_id'],6)

    def test_two_team_rebounds_separate_one_live_and_one_technical_miss(self):
        raw=[event('Defensive Rebound','A',clock='19:05',text='Shooter, rebound defensive'),
             event('Offensive Rebound','A',text='Team, rebound offensive team;'),
             event('Offensive Rebound','A',text='Team, rebound offensive team;'),
             event('Layup','A',result='missed',value=2),
             event('Free Throw','A',result='missed',value=1,text='Shooter, freethrow 1of2 missed'),
             event('Deadball Rebound','A',text='Team, rebound offensivedeadball'),
             event('Free Throw','A',result='missed',value=1,text='Shooter, freethrow 2of2 missed'),
             event('Commits Foul','B',text='Defender, foul technical classa;2freethrow;')]
        _,_,issues,repairs,events=classify(raw)
        self.assertFalse(issues)
        self.assertEqual(sorted(e['kind'] for e in events if e['id'] in [2,3]),['deadball','oreb'])
        self.assertEqual(len([e for e in events if 'Rebound' in e['type'] and e['id']!=1]),3)
        self.assertIn('technical_rebound_control_multiset',repairs)
        raw[0]=event('Layup','A',clock='19:05',result='missed',value=2)
        _,_,_,repairs,events=classify(raw)
        self.assertNotIn('technical_rebound_control_multiset',repairs)
        self.assertEqual([e['kind'] for e in events if e['id'] in [2,3]],['oreb','oreb'])

    def test_later_live_miss_cannot_explain_prior_penalty_rebound(self):
        trips,_,issues,repairs,events=classify([
            event('Commits Foul','B',text='Defender, foul personal flagrant1;2freethrow;'),
            event('Draw Foul','A',text='Shooter, foulon'),
            event('Offensive Rebound','A',text='Team, rebound offensive team;'),*ft(made=False),
            event('Layup','A',clock='18:57',result='missed',value=2)])
        self.assertFalse(issues)
        self.assertEqual(next(e for e in events if e['id']==3)['kind'],'deadball')
        self.assertIn('technical_ft_statistical_rebound',repairs)

    def test_completed_retained_award_cannot_absorb_new_ordinary_trip(self):
        raw=[event('Commits Foul','B',text='Defender, foul personal flagrant1;2freethrow;'),
             event('Draw Foul','A',text='Shooter, foulon'),*ft(),
             event('Commits Foul','B',clock='18:57',text='Other, foul personal shooting;2freethrow;'),
             event('Draw Foul','A',clock='18:57',text='Shooter, foulon')]
        later=ft(made=False)
        for e in later:e['clock']='18:57'
        trips,_,issues,_,_=classify(raw+later)
        self.assertFalse(issues)
        self.assertEqual([t['kind'] for t in trips],['retained_ft','ft_trip'])
        self.assertEqual(trips[0]['penalty_id'],1)
        self.assertNotIn('penalty_id',trips[1])

    def test_same_individual_equal_technicals_can_have_interchangeable_roles(self):
        trips,_,issues,repairs,events=classify([
            event('Commits Foul','B',text='Defender, foul technical classa;2freethrow;'),
            event('Commits Foul','B',text='Defender, foul personal shooting;2freethrow;'),
            event('Draw Foul','A',text='Ordinary, foulon'),*ft(player='Ordinary'),
            event('Commits Foul','B',text='Defender, foul technical classa;'),
            event('Commits Foul','A',text='Chosen, foul technical classa;'),*ft(player='Chosen')])
        self.assertFalse(issues)
        self.assertEqual(sorted(t['kind'] for t in trips),['ft_trip','technical_ft'])
        self.assertEqual(len([e for e in events if e['special']]),3)
        self.assertEqual(sum(len(t['events']) for t in trips),4)
        self.assertIn('penalty_assignment_control_invariant',repairs)

    def test_distinct_awards_override_delayed_same_shooter_technical_record(self):
        trips,_,issues,_,_=classify([
            ft(made=True)[0],
            event('Commits Foul','B',text='Team, foul adminTechnical administrative;2freethrow;'),
            ft(made=True)[1],
            event('Commits Foul','B',text='Defender, foul personal oneandone;'),
            event('Free Throw','A',result='missed',value=1,text='Shooter, freethrow 1of1 missed'),
            event('Draw Foul','A',text='Shooter, foulon')])
        self.assertFalse(issues)
        self.assertEqual([(t['kind'],len(t['events'])) for t in trips],[('technical_ft',2),('ft_trip',1)])

    def test_individual_class_a_turnover_retains_both_control_interpretations(self):
        for canceled in [False,True]:
            raw=[event('Commits Foul','B',text='Defender, foul technical classa;2freethrow;'),
                 event('Turnover','B',text='Defender, turnover offensive')]
            raw += ([event('Commits Foul','A',text='Shooter, foul technical classa;')] if canceled else ft())
            _,tos,issues,repairs,events=classify(raw)
            self.assertFalse(issues)
            turnover=next(e for e in events if e['id'] in tos)
            self.assertTrue(turnover['technical_to_control_candidate'])
            self.assertNotIn('technical_to_control_uncertain',turnover)
            self.assertIn('individual_technical_turnover_control_candidate',repairs)

    def test_team_admin_class_b_and_horn_turnovers_do_not_get_live_alternative(self):
        cases=[('Team','coachTechnical classa','19:00'),
               ('Defender','technical classb','19:00'),
               ('Defender','adminTechnical classa','19:00'),
               ('Defender','benchTechnical classa','19:00'),
               ('Team','technical classa','19:00'),
               ('Defender','technical classa','20:00'),
               ('Defender','technical classa','00:00')]
        for player,kind,clock in cases:
            raw=[event('Commits Foul','B',clock=clock,text=f'{player}, foul {kind};2freethrow;'),
                 event('Turnover','B',clock=clock,text=f'{player}, turnover offensive'),*ft()]
            for e in raw:e['clock']=clock
            _,_,_,_,events=classify(raw)
            self.assertFalse(any(e.get('technical_to_control_candidate') for e in events),(player,kind,clock))

    def test_same_shooter_personal_and_technical_trips(self):
        trips,tos,issues,repairs,_=classify([
            event('Commits Foul','B',text='Defender, foul personal shooting;2freethrow;'),
            event('Draw Foul','A',text='Shooter, foulon'),*ft(),
            event('Turnover','B',text='Team, turnover offensive team;'),
            event('Commits Foul','B',text='Team, foul coachTechnical classa;2freethrow;'),*ft()])
        self.assertFalse(issues)
        self.assertEqual(sorted(t['kind'] for t in trips),['ft_trip','technical_ft'])
        self.assertEqual(len(tos),1)
        self.assertIn('repeated_numbered_ft_trips',repairs)

    def test_class_a_count_conflict_uses_complete_trips_and_distinct_ordinary_shooter(self):
        raw=[event('Commits Foul','B',text='Defender, foul personal 1freethrow;'),
             event('Draw Foul','A',text='Ordinary, foulon'),
             event('Commits Foul','B',text='Defender, foul technical classa;1freethrow;'),
             *ft(player='Chosen'),
             event('Free Throw','A',result='made',value=1,text='Ordinary, freethrow 1of1 made')]
        trips,_,issues,repairs,events=classify(raw)
        self.assertFalse(issues)
        self.assertEqual([t['kind'] for t in trips],['technical_ft','ft_trip'])
        technical=trips[0]
        self.assertEqual((technical['penalty_source_award'],technical['penalty_effective_award']),(1,2))
        self.assertEqual(len([e for e in events if e['kind']=='ft']),3)
        foul=next(e for e in events if e['special'])
        self.assertEqual(foul['award'],1)
        self.assertIn('classa;1freethrow;',foul['text'])
        self.assertIn('class_a_award_count_metadata_reconciled',repairs)

    def test_class_a_count_conflict_needs_exact_clock_and_unique_fouled_shooter(self):
        for drawn,clock in [('Unrelated','19:00'),('Ordinary','18:59')]:
            _,_,issues,repairs,_=classify([
                event('Commits Foul','B',text='Defender, foul personal 1freethrow;'),
                event('Draw Foul','A',text=f'{drawn}, foulon'),
                event('Commits Foul','B',text='Defender, foul technical classa;1freethrow;'),
                *ft(player='Chosen'),
                event('Free Throw','A',clock=clock,result='made',value=1,text='Ordinary, freethrow 1of1 made')])
            self.assertIn('unresolved_penalty_assignment',issues)
            self.assertNotIn('class_a_award_count_metadata_reconciled',repairs)

    def test_class_a_one_actual_ft_is_not_globally_rewritten(self):
        trips,_,issues,repairs,_=classify([
            event('Commits Foul','B',text='Defender, foul technical classa;1freethrow;'),
            event('Free Throw','A',result='missed',value=1,text='Chosen, freethrow 1of1 missed')])
        self.assertFalse(issues)
        self.assertEqual(trips[0]['kind'],'technical_ft')
        self.assertNotIn('penalty_effective_award',trips[0])
        self.assertNotIn('class_a_award_count_metadata_reconciled',repairs)

    def test_class_a_count_conflict_never_invents_incomplete_second_attempt(self):
        _,_,issues,repairs,_=classify([
            event('Commits Foul','B',text='Defender, foul personal 1freethrow;'),
            event('Draw Foul','A',text='Ordinary, foulon'),
            event('Commits Foul','B',text='Defender, foul technical classa;1freethrow;'),
            ft(player='Chosen')[0],
            event('Free Throw','A',result='made',value=1,text='Ordinary, freethrow 1of1 made')])
        self.assertIn('unresolved_penalty_assignment',issues)
        self.assertNotIn('class_a_award_count_metadata_reconciled',repairs)

    def test_offsetting_technicals_with_ordinary_bonus(self):
        trips,tos,issues,repairs,_=classify([
            event('Commits Foul','B',text='Defender, foul personal oneandone;'),
            event('Draw Foul','A',text='Shooter, foulon'),
            event('Commits Foul','B',text='Other, foul technical classa;'),
            event('Turnover','B',text='Other, turnover offensive'),
            event('Commits Foul','A',text='Teammate, foul technical classa;'),
            event('Turnover','A',text='Teammate, turnover offensive'),*ft(made=False)])
        self.assertFalse(issues)
        self.assertEqual(trips[0]['kind'],'ft_trip')
        self.assertEqual(len(tos),2)

    def test_offsetting_contact_penalties_with_bonus_are_not_retained(self):
        trips,tos,issues,_,_=classify([
            event('Commits Foul','B',text='Other, foul technical contactdeadball;'),
            event('Turnover','B',text='Other, turnover offensive'),
            event('Commits Foul','A',text='Teammate, foul technical contactdeadball;'),
            event('Turnover','A',text='Teammate, turnover offensive'),
            event('Commits Foul','B',text='Defender, foul personal oneandone;'),
            event('Draw Foul','A',text='Shooter, foulon'),*ft()])
        self.assertFalse(issues)
        self.assertEqual(trips[0]['kind'],'ft_trip')
        self.assertEqual(len(tos),2)

    def test_offsetting_technicals_with_one_second_clock_drift(self):
        _,tos,issues,repairs,_=classify([
            event('Commits Foul','B',clock='19:01',text='Other, foul technical classa;'),
            event('Turnover','B',clock='19:01',text='Other, turnover offensive'),
            event('Commits Foul','A',text='Player, foul technical classa;'),
            event('Turnover','A',text='Player, turnover offensive')])
        self.assertFalse(issues)
        self.assertEqual(len(tos),2)
        self.assertIn('offsetting_penalty_clock_drift',repairs)

    def test_intervening_live_play_blocks_drifted_penalty_cancellation(self):
        raw=[
            event('Commits Foul','B',clock='19:02',text='Other, foul technical classa;'),
            event('Turnover','B',clock='19:02',text='Other, turnover offensive'),
            event('Layup','A',clock='19:01',result='made',value=2),
            event('Commits Foul','A',text='Player, foul technical classa;'),
            event('Turnover','A',text='Player, turnover offensive')]
        _,_,issues,repairs,_=classify(raw)
        self.assertIn('unadministered_ordinary_technical_marker',issues)
        self.assertIn('unadministered_technical_turnover_control_unproven',reconstruct(game(raw))['issue_counts'])
        self.assertNotIn('offsetting_penalty_clock_drift',repairs)

    def test_steal_corroboration_blocks_drifted_technical_to_cancellation(self):
        _,_,issues,repairs,_=classify([
            event('Commits Foul','B',clock='19:01',text='Other, foul technical classa;'),
            event('Turnover','B',clock='19:01',text='Other, turnover offensive'),
            event('Steal','A',clock='19:01',text='Player, steal'),
            event('Commits Foul','A',text='Player, foul technical classa;')])
        self.assertIn('unadministered_ordinary_technical_marker',issues)
        self.assertNotIn('offsetting_penalty_clock_drift',repairs)

    def test_retained_offensive_turnover_stays_live(self):
        trips,tos,issues,_,_=classify([
            event('Turnover','B',text='Other, turnover offensive'),
            event('Commits Foul','B',text='Other, foul technical contactdeadball;2freethrow;'),*ft()])
        self.assertFalse(issues)
        self.assertEqual(trips[0]['kind'],'retained_ft')
        self.assertFalse(tos)

    def test_personal_plus_flagrant_shooters(self):
        trips,_,issues,_,_=classify([
            event('Commits Foul','B',text='Defender, foul personal shooting;2freethrow;'),
            event('Draw Foul','A',text='Shooter, foulon'),
            ft()[0],event('Commits Foul','B',text='Other, foul personal flagrant1;2freethrow;'),
            event('Turnover','B',text='Other, turnover offensive'),ft()[1],
            event('Draw Foul','A',text='Second, foulon'),*ft(player='Second')])
        self.assertFalse(issues)
        self.assertEqual({t['player']:t['kind'] for t in trips},{'shooter':'ft_trip','second':'retained_ft'})

    def test_indirect_coach_charge_is_not_extra_ft(self):
        trips,_,issues,repairs,_=classify([
            event('Commits Foul','B',text='Team, foul adminTechnical coachclassb;'),
            event('Commits Foul','B',text='Team, foul benchTechnical classa;2freethrow;'),*ft()])
        self.assertFalse(issues)
        self.assertEqual(trips[0]['kind'],'technical_ft')
        self.assertIn('indirect_coach_technical_charge',repairs)

    def test_equal_opposing_coach_charges_remain_jointly_cancellable(self):
        _,tos,issues,repairs,_=classify([
            event('Commits Foul','A',text='Team, foul adminTechnical coachclassb;'),
            event('Commits Foul','B',text='Team, foul adminTechnical coachclassb;'),
            event('Turnover','A',text='Team, turnover offensive team;'),
            event('Commits Foul','A',text='Team, foul benchTechnical classa;'),
            event('Commits Foul','B',text='Other, foul technical classa;'),
            event('Turnover','B',text='Other, turnover offensive')])
        self.assertFalse(issues)
        self.assertEqual(len(tos),2)
        self.assertNotIn('indirect_coach_technical_charge',repairs)

    def test_technical_clock_drift(self):
        trips,_,issues,_,_=classify([
            event('Commits Foul','B',clock='19:05',text='Other, foul technical classa;2freethrow;'),*ft()])
        self.assertFalse(issues)
        self.assertEqual(trips[0]['kind'],'technical_ft')

    def test_incompatible_mixed_trip_terminal_results_stay_ambiguous(self):
        trips,_,issues,_,_=classify([
            event('Commits Foul','B',text='Other, foul personal shooting;2freethrow;'),
            event('Commits Foul','B',text='Team, foul coachTechnical classa;2freethrow;'),
            *ft(made=True),*ft(player='Second',made=False)])
        self.assertIn('ambiguous_penalty_assignment',issues)

    def test_team_technical_rebound_is_statistical(self):
        _,_,issues,repairs,events=classify([
            event('Commits Foul','B',text='Other, foul technical classa;2freethrow;'),
            *ft(made=False),event('Offensive Rebound','A',text='Team, rebound offensive team;')])
        self.assertFalse(issues)
        self.assertEqual(next(e for e in events if e['type']=='Offensive Rebound')['kind'],'deadball')
        self.assertIn('technical_ft_statistical_rebound',repairs)

    def test_player_and_coach_technicals_match_separate_statistical_turnovers(self):
        trips,tos,issues,_,_=classify([
            event('Commits Foul','B',text='Player, foul adminTechnical classb;1freethrow;'),
            event('Turnover','B',text='Player, turnover offensive'),
            event('Turnover','B',text='Team, turnover offensive team;'),
            event('Free Throw','A',result='made',value=1,text='Chosen, freethrow 1of1 made'),
            event('Commits Foul','B',text='Team, foul coachTechnical classa;2freethrow;'),
            *ft(player='Chosen')])
        self.assertFalse(issues)
        self.assertEqual(len(tos),2)
        self.assertTrue(all(t['kind']=='technical_ft' for t in trips))

    def test_multiple_same_player_offensive_turnovers_remain_ambiguous(self):
        _,tos,issues,_,_=classify([
            event('Commits Foul','B',text='Player, foul technical classa;2freethrow;'),
            event('Turnover','B',text='Player, turnover offensive'),
            event('Turnover','B',text='Player, turnover offensive'),*ft()])
        self.assertFalse(issues)
        self.assertFalse(tos)

    def test_separate_adjacent_live_to_and_steal_do_not_mask_technical_to(self):
        _,tos,issues,_,events=classify([
            event('Turnover','B',clock='19:01',text='Passer, turnover badpass'),
            event('Steal','A',clock='19:01',text='Defender, steal'),
            event('Commits Foul','B',text='Other, foul personal shooting;2freethrow;'),
            event('Draw Foul','A',text='Shooter, foulon'),
            event('Commits Foul','B',text='Other, foul technical classa;'),
            event('Commits Foul','A',text='Shooter, foul technical classa;'),
            event('Turnover','B',text='Other, turnover offensive'),*ft()])
        self.assertFalse(issues)
        live=next(e for e in events if 'badpass' in e['text'])
        technical=next(e for e in events if e['kind']=='to' and 'offensive' in e['text'])
        self.assertNotIn(live['id'],tos)
        self.assertIn(technical['id'],tos)

    def test_unpaired_opposing_steal_keeps_offensive_turnover_live(self):
        _,tos,issues,_,_=classify([
            event('Commits Foul','B',text='Other, foul technical classa;2freethrow;'),
            event('Turnover','B',text='Other, turnover offensive'),
            event('Steal','A',text='Defender, steal'),*ft()])
        self.assertFalse(issues)
        self.assertFalse(tos)

    def test_opponent_field_goal_miss_cannot_explain_technical_offensive_rebound(self):
        _,_,issues,_,events=classify([
            event('Layup','B',clock='19:02',result='missed',value=2),
            event('Defensive Rebound','A',clock='19:01',text='Player, rebound defensive'),
            event('Commits Foul','B',text='Other, foul technical classa;2freethrow;'),
            *ft(made=False),event('Offensive Rebound','A',text='Team, rebound offensive team;')])
        self.assertFalse(issues)
        self.assertEqual(next(e for e in events if e['type']=='Offensive Rebound')['kind'],'deadball')

    def test_technical_shooter_deadball_recovery_preserves_source_rebound(self):
        _,_,issues,_,events=classify([
            event('Layup','B',clock='19:02',result='missed',value=2),
            event('Defensive Rebound','A',clock='19:01',text='Player, rebound defensive'),
            event('Commits Foul','B',text='Other, foul technical classa;2freethrow;'),
            *ft(made=False),event('Offensive Rebound','A',text='Shooter, rebound offensive')])
        self.assertFalse(issues)
        rebound=next(e for e in events if e['type']=='Offensive Rebound')
        self.assertEqual(rebound['kind'],'deadball')
        self.assertEqual(rebound['player'],'shooter')
        self.assertEqual(rebound['text'],'Shooter, rebound offensive')

    def test_ordinary_final_miss_with_player_dreb_cannot_explain_extra_team_oreb(self):
        _,_,issues,_,events=classify([
            event('Commits Foul','B',text='Defender, foul personal shooting;2freethrow;'),
            event('Draw Foul','A',text='Ordinary, foulon'),
            event('Commits Foul','B',text='Other, foul technical classa;2freethrow;'),
            *ft(made=False),*ft(player='Ordinary',made=False),
            event('Defensive Rebound','B',text='Player, rebound defensive'),
            event('Offensive Rebound','A',text='Team, rebound offensive team;')])
        self.assertFalse(issues)
        self.assertEqual(next(e for e in events if e['type']=='Offensive Rebound')['kind'],'deadball')

    def test_no_technical_miss_leaves_rebound_unresolved(self):
        _,_,_,_,events=classify([
            event('Commits Foul','B',text='Other, foul technical classa;2freethrow;'),
            *ft(),event('Offensive Rebound','A',text='Team, rebound offensive team;')])
        self.assertEqual(next(e for e in events if e['type']=='Offensive Rebound')['kind'],'oreb')

    def test_actual_own_field_goal_miss_blocks_shooter_recovery_shortcut(self):
        _,_,_,_,events=classify([
            event('Layup','A',clock='19:01',result='missed',value=2),
            event('Commits Foul','B',text='Other, foul technical classa;2freethrow;'),
            *ft(made=False),event('Offensive Rebound','A',text='Shooter, rebound offensive')])
        self.assertEqual(next(e for e in events if e['type']=='Offensive Rebound')['kind'],'oreb')

    def test_retained_penalty_rebound_is_deadball_but_award_retains_control(self):
        trips,_,issues,_,events=classify([
            event('Layup','B',clock='19:02',result='missed',value=2),
            event('Defensive Rebound','A',clock='19:01',text='Player, rebound defensive'),
            event('Commits Foul','B',text='Other, foul personal flagrant1;2freethrow;'),
            *ft(made=False),event('Offensive Rebound','A',text='Team, rebound offensive team;')])
        self.assertFalse(issues)
        self.assertEqual(trips[0]['kind'],'retained_ft')
        self.assertEqual(next(e for e in events if e['type']=='Offensive Rebound')['kind'],'deadball')

    def test_same_shooter_technical_precedes_ordinary_ft_when_both_pending(self):
        trips,_,issues,repairs,_=classify([
            event('Commits Foul','B',text='Other, foul personal shooting;2freethrow;'),
            event('Commits Foul','B',text='Team, foul coachTechnical classa;2freethrow;'),
            *ft(made=True),*ft(made=False)])
        self.assertFalse(issues)
        self.assertEqual([(t['kind'],t['result']) for t in trips],[('technical_ft','made'),('ft_trip','missed')])
        self.assertIn('penalty_administration_order',repairs)

    def test_complementary_attempts_across_replacement_shooter(self):
        trips,_,issues,repairs,_=classify([
            event('Commits Foul','B',text='Other, foul personal shooting;2freethrow;'),
            ft()[0],ft(player='Replacement')[1]])
        self.assertFalse(issues)
        self.assertEqual(len(trips),1)
        self.assertEqual([e['player'] for e in trips[0]['events']],['shooter','replacement'])
        self.assertIn('replacement_shooter_numbered_trip',repairs)

    def test_split_complete_cycle_before_drifted_partial(self):
        raw=game([event('Commits Foul','B',text='Other, foul personal shooting;2freethrow;'),
                  event('Commits Foul','B',text='Team, foul coachTechnical classa;2freethrow;'),
                  *ft(),ft()[0],event('Free Throw',clock='18:59',result='missed',value=1,text='Shooter, freethrow 2of2 missed')])
        events=normalize(raw,lambda *args,**kwargs:None)
        shots=[e for e in events if e['kind']=='ft' and e['clock']=='19:00']
        split=split_ft_groups(shots,events,lambda *a,**k:None,lambda *a:None)
        self.assertEqual([len(c) for c in split],[2,1])

    def test_live_offensive_foul_to_is_not_erased_by_offsetting_technical(self):
        _,tos,issues,_,_=classify([
            event('Commits Foul','A',text='Player, foul offensive'),
            event('Turnover','A',text='Player, turnover offensive'),
            event('Commits Foul','A',text='Player, foul technical classa;'),
            event('Commits Foul','B',text='Other, foul technical classa;')])
        self.assertFalse(issues)
        self.assertFalse(tos)

    def test_contact_technical_can_use_different_shooter_than_fouled_player(self):
        trips,_,issues,_,_=classify([
            event('Commits Foul','B',text='Other, foul technical contactdeadball;2freethrow;'),
            event('Draw Foul','A',text='Fouled, foulon'),*ft(player='Chosen')])
        self.assertFalse(issues)
        self.assertEqual(trips[0]['kind'],'retained_ft')

    def test_old_unresolved_miss_prevents_technical_rebound_reclassification(self):
        _,_,_,_,events=classify([
            event('Layup','A',clock='19:10',result='missed',value=2),
            event('Commits Foul','B',text='Other, foul technical classa;2freethrow;'),*ft(),
            event('Defensive Rebound','B',text='Team, rebound defensive team;')])
        self.assertEqual(next(e for e in events if e['type']=='Defensive Rebound')['kind'],'dreb')

    def test_uninterrupted_technical_clock_drift(self):
        trips,_,issues,repairs,_=classify([
            event('Commits Foul','B',clock='19:40',text='Other, foul technical classa;2freethrow;'),*ft()])
        self.assertFalse(issues)
        self.assertEqual(trips[0]['kind'],'technical_ft')
        self.assertIn('uninterrupted_penalty_clock_drift',repairs)

    def test_intervening_live_action_blocks_penalty_clock_drift(self):
        _,_,issues,_,_=classify([
            event('Commits Foul','B',clock='19:40',text='Other, foul technical classa;2freethrow;'),
            event('Layup','A',clock='19:20',result='made',value=2),*ft()])
        self.assertIn('unresolved_penalty_assignment',issues)

    def test_isolated_retained_award_can_use_replacement_shooter(self):
        trips,_,issues,repairs,_=classify([
            event('Draw Foul','A',text='Fouled, foulon'),
            event('Commits Foul','B',text='Other, foul personal flagrant1;2freethrow;'),*ft(player='Replacement')])
        self.assertFalse(issues)
        self.assertEqual(trips[0]['kind'],'retained_ft')
        self.assertIn('retained_penalty_replacement_shooter',repairs)

    def test_cross_source_unique_penalty_clock_preserves_source_fields(self):
        raw=game([event('Commits Foul','B',clock='14:35',text='First, foul technical classa;'),
                  event('Commits Foul','A',clock='02:24',text='Second, foul technical classa;')])
        for r in raw:r.update(home_espn_team_id=1,away_espn_team_id=2)
        espn=[{'period_number':1,'team_id':1,'text':'Technical Foul on Second.',
               'clock_display_value':'14:35','game_play_number':25}]
        fixed,repairs=cross_source_penalty_clocks(raw,espn)
        self.assertEqual(fixed[1]['clock'],'02:24')
        self.assertEqual(fixed[1]['_canonical_clock'],'14:35')
        self.assertNotIn('_canonical_clock',raw[1])
        self.assertEqual(fixed[1]['game_play_number'],raw[1]['game_play_number'])
        self.assertEqual(len(repairs),1)
        _,ambiguous=cross_source_penalty_clocks(raw,espn+espn)
        self.assertFalse(ambiguous)
        espn[0]['team_id']=2
        self.assertFalse(cross_source_penalty_clocks(raw,espn)[1])

    def test_ordinary_fts_are_deadball_before_already_assessed_retained_award(self):
        trips,_,issues,repairs,_=classify([
            event('Commits Foul','B',text='Defender, foul personal shooting;2freethrow;'),
            event('Draw Foul','A',text='Shooter, foulon'),
            event('Commits Foul','B',text='Other, foul personal flagrant1;2freethrow;'),
            event('Draw Foul','A',text='Second, foulon'),*ft(),*ft(player='Second')])
        self.assertFalse(issues)
        self.assertEqual([t['kind'] for t in trips],['deadball_ft','retained_ft'])
        self.assertIn('ordinary_ft_before_retained_award',repairs)

    def test_replacement_shooter_completes_ordinary_cycle_before_retained_cycle(self):
        trips,_,issues,repairs,_=classify([
            event('Commits Foul','B',text='Defender, foul personal oneandone;'),
            event('Draw Foul','A',text='Shooter, foulon'),ft()[0],
            event('Commits Foul','B',text='Other, foul personal flagrant1;2freethrow;'),
            event('Draw Foul','A',text='Replacement, foulon'),
            ft(player='Replacement',made=False)[1],*ft(player='Replacement')])
        self.assertFalse(issues)
        self.assertEqual([[e['player'] for e in t['events']] for t in trips],[['shooter','replacement'],['replacement','replacement']])
        self.assertEqual([t['kind'] for t in trips],['deadball_ft','retained_ft'])
        self.assertIn('replacement_shooter_before_retained_penalty',repairs)

    def test_replacement_penalty_cycles_need_foul_drawn_identity(self):
        trips,_,_,repairs,_=classify([
            event('Commits Foul','B',text='Defender, foul personal oneandone;'),
            event('Draw Foul','A',text='Shooter, foulon'),ft()[0],
            event('Commits Foul','B',text='Other, foul personal flagrant1;2freethrow;'),
            event('Draw Foul','A',text='Unrelated, foulon'),
            ft(player='Replacement',made=False)[1],*ft(player='Replacement')])
        self.assertNotIn('replacement_shooter_before_retained_penalty',repairs)
        self.assertEqual(sorted(len(t['events']) for t in trips),[1,3])

    def test_recorded_turnover_prevents_deadball_ordinary_ft_shortcut(self):
        trips,_,issues,_,_=classify([
            event('Commits Foul','B',text='Defender, foul personal shooting;2freethrow;'),
            event('Draw Foul','A',text='Shooter, foulon'),
            event('Commits Foul','B',text='Other, foul personal flagrant1;2freethrow;'),
            event('Draw Foul','A',text='Second, foulon'),*ft(),*ft(player='Second'),
            event('Turnover','B',clock='18:58',text='Other, turnover offensive')])
        self.assertFalse(issues)
        self.assertEqual([t['kind'] for t in trips],['ft_trip','retained_ft'])

    def test_new_ordinary_foul_after_retained_trip_is_live(self):
        ordinary=[{**shot,'clock':'18:57'} for shot in ft(player='Ordinary')]
        trips,_,issues,repairs,_=classify([
            event('Commits Foul','B',text='Other, foul personal flagrant1;2freethrow;'),
            event('Draw Foul','A',text='Retained, foulon'),*ft(player='Retained'),
            event('Commits Foul','B',clock='18:57',text='Defender, foul personal shooting;2freethrow;'),
            event('Draw Foul','A',clock='18:57',text='Ordinary, foulon'),*ordinary])
        self.assertFalse(issues)
        self.assertEqual([t['kind'] for t in trips],['retained_ft','ft_trip'])
        self.assertNotIn('ordinary_ft_before_retained_award',repairs)

    def test_new_retained_foul_after_ordinary_trip_cannot_undo_live_ending(self):
        retained_shots=[{**shot,'clock':'18:57'} for shot in ft(player='Retained')]
        trips,_,issues,repairs,_=classify([
            event('Commits Foul','B',text='Defender, foul personal shooting;2freethrow;'),
            event('Draw Foul','A',text='Ordinary, foulon'),*ft(player='Ordinary'),
            event('Commits Foul','B',clock='18:57',text='Other, foul personal flagrant1;2freethrow;'),
            event('Draw Foul','A',clock='18:57',text='Retained, foulon'),*retained_shots])
        self.assertFalse(issues)
        self.assertEqual([t['kind'] for t in trips],['ft_trip','retained_ft'])
        self.assertNotIn('ordinary_ft_before_retained_award',repairs)

    def test_unadministered_ordinary_marker_is_conditional_not_silently_accepted(self):
        _,_,issues,_,_=classify([
            event('Commits Foul','B',clock='18:00',text='Other, foul technical classa;'),
            event('Commits Foul','B',text='Defender, foul personal shooting;2freethrow;'),*ft()])
        self.assertIn('unadministered_ordinary_technical_marker',issues)

    def test_unadministered_marker_with_unexplained_fts_stays_hard_blocked(self):
        _,_,issues,_,_=classify([
            *ft(),event('Layup','B',clock='18:30',result='made',value=2),
            event('Commits Foul','B',clock='18:00',text='Other, foul technical classa;')])
        self.assertIn('unresolved_penalty_assignment',issues)
        self.assertNotIn('unadministered_ordinary_technical_marker',issues)

    def test_unadministered_marker_with_offensive_to_needs_independent_control_proof(self):
        raw=[
            event('Commits Foul','B',clock='18:00',text='Other, foul technical classa;'),
            event('Turnover','B',clock='18:00',text='Other, turnover offensive'),
            event('Commits Foul','B',text='Defender, foul personal shooting;2freethrow;'),*ft()]
        _,_,issues,_,_=classify(raw)
        self.assertIn('unadministered_ordinary_technical_marker',issues)
        self.assertIn('unadministered_technical_turnover_control_unproven',reconstruct(game(raw))['issue_counts'])

    def test_unadministered_retained_penalty_is_never_count_neutral(self):
        _,_,issues,_,_=classify([
            event('Commits Foul','B',clock='18:00',text='Other, foul technical contactdeadball;'),
            event('Commits Foul','B',text='Defender, foul personal shooting;2freethrow;'),*ft()])
        self.assertIn('unresolved_penalty_assignment',issues)
        self.assertNotIn('unadministered_ordinary_technical_marker',issues)

    def test_missing_trip_in_mixed_penalty_is_not_silently_ignored(self):
        _,_,issues,_,_=classify([
            event('Commits Foul','B',text='Other, foul personal shooting;2freethrow;'),
            event('Commits Foul','B',text='Team, foul coachTechnical classa;2freethrow;'),*ft()])
        self.assertIn('unresolved_penalty_assignment',issues)

    def test_duplicate_ft_without_multiple_awards_is_not_split(self):
        trips,_,issues,_,_=classify([event('Commits Foul','B',text='Other, foul technical classa;2freethrow;'),*ft(),*ft()])
        self.assertEqual(len(trips),1)
        # Parent prepare emits duplicate-number and completeness issues.
        self.assertEqual(len(trips[0]['events']),4)


if __name__=='__main__':unittest.main()
