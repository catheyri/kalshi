import unittest
from copy import deepcopy

import ordering
from reconstruct import normalize
from control_repairs import repair_actions, control_windows, and_one_variants
from test_reconstruct import event, game


def evaluate(rows):
    issues, repairs = [], []
    def issue(code, ids=None, detail=None):
        issues.append({'code': code, 'event_ids': ids or [], 'detail': detail})
    def repair(code, events, detail):
        repairs.append({'code': code, 'event_ids': [e['id'] for e in events], 'detail': detail})
    es = normalize(rows, issue)
    actions = ordering.prepare(es, issue, repair)
    actions, resolved = repair_actions(actions, es, issue, repair)
    issues = [x for x in issues if not x['event_ids'] or not set(x['event_ids']).issubset(resolved.get(x['code'], set()))]
    periods = sorted({e['period'] for e in es})
    ordering_issues = []
    callback = lambda code, ids=None, detail=None: ordering_issues.append(code)
    solution = ordering.solve(actions, ['A', 'B'], periods, callback, repair)
    if solution is None and ordering_issues == ['no_consistent_event_order']:
        widened = control_windows(actions, repair)
        if widened:
            ordering_issues = []
            solution = ordering.solve(widened, ['A', 'B'], periods, callback, repair)
    return solution, issues, repairs, actions, es


class ControlRepairTests(unittest.TestCase):
    def test_final_lane_violation_is_separate_from_completed_earlier_award(self):
        prefix=[event('Commits Foul','B',clock='19:05',text='Other, foul personal 2freethrow;'),
                event('Draw Foul',clock='19:05',text='Previous, foulon'),
                event('Free Throw',clock='19:05',result='made',value=1,text='Previous, freethrow 1of2 made'),
                event('Free Throw',clock='19:05',result='made',value=1,text='Previous, freethrow 2of2 made')]
        middle=[event('Layup','B',clock='19:03',result='missed',value=2),
                event('Defensive Rebound',clock='19:02',text='Player, rebound defensive')]
        current=[event('Commits Foul','B',text='Other, foul personal shooting;3freethrow;'),
                 event('Draw Foul',text='Player, foulon'),
                 event('Free Throw',result='missed',value=1,text='Player, freethrow 1of3 missed'),
                 event('Free Throw',result='made',value=1,text='Player, freethrow 2of3 made'),
                 event('Turnover',text='Player, turnover laneviolation')]
        solution,issues,repairs,actions,_=evaluate(game(prefix+middle+current))
        self.assertIsNotNone(solution);self.assertNotIn('incomplete_ft_trip',[i['code'] for i in issues])
        terminal=next(a for a in actions if a.get('ft_violation'))
        self.assertEqual([e['kind'] for e in terminal['events']],['ft','ft','to'])
        self.assertEqual([e['attempt'] for e in terminal['events'][:2]],[1,2])
        self.assertEqual(sum(e['points'] for e in terminal['events']),1)
        self.assertEqual(sum(e['kind']=='ft' for a in actions for e in a['events']),4)
        self.assertIn('explicit_final_ft_lane_violation_after_separate_award',[r['code'] for r in repairs])
        for gap,drawn,first in [(False,'Player',True),(True,'Different',True),(True,'Player',False)]:
            changed=deepcopy(current);changed[1]['event_description']=f'{drawn}, foulon'
            if not first:changed.pop(2)
            _,issues,_,actions,_=evaluate(game(prefix+(middle if gap else [])+changed))
            self.assertFalse(any(a.get('ft_violation') for a in actions))
            self.assertIn('incomplete_ft_trip',[i['code'] for i in issues])

    def test_complementary_fts_use_uninterrupted_explicit_award_not_clock_cutoff(self):
        rows=game([event('Commits Foul','B',clock='19:00',text='Other, foul personal shooting;2freethrow;'),
                   event('Draw Foul',clock='19:00',text='Player, foulon'),
                   event('Free Throw',clock='18:25',result='missed',value=1,text='Player, freethrow 1of2 missed'),
                   event('Leaves Game','B',clock='18:20',text='Other, substitution out'),
                   event('Free Throw',clock='18:02',result='made',value=1,text='Player, freethrow 2of2 made')])
        solution,issues,repairs,actions,_=evaluate(rows)
        self.assertIsNotNone(solution);self.assertFalse(issues)
        trips=[a for a in actions if a['kind']=='ft_trip']
        self.assertEqual(len(trips),1);self.assertEqual([e['attempt'] for e in trips[0]['events']],[1,2])
        self.assertEqual(trips[0]['stoppage_award_ids'],[1])
        self.assertIn('explicit_ordinary_stoppage_with_clock_drift',[r['code'] for r in repairs])

    def test_different_drawn_shooter_separates_old_and_split_awards(self):
        rows=game([event('Commits Foul','B',clock='19:00',text='Defender, foul personal 2freethrow;'),
            event('Draw Foul',clock='19:00',text='Earlier, foulon'),
            event('Free Throw',clock='19:00',result='made',value=1,text='Earlier, freethrow 1of2 made'),
            event('Free Throw',clock='19:00',result='made',value=1,text='Earlier, freethrow 2of2 made'),
            event('Free Throw',clock='18:44',result='missed',value=1,text='Current, freethrow 1of2 missed'),
            event('Commits Foul','B',clock='18:44',text='Defender, foul personal 2freethrow;'),
            event('Draw Foul',clock='18:44',text='Current, foulon'),
            event('Free Throw',clock='18:07',result='made',value=1,text='Current, freethrow 2of2 made')])
        _,issues,repairs,actions,_=evaluate(rows)
        trip=next(a for a in actions if a['player']=='current' and a['kind']=='ft_trip')
        self.assertEqual([e['attempt'] for e in trip['events']],[1,2])
        self.assertFalse(any(x['code']=='incomplete_ft_trip'for x in issues))
        rows[6]['event_description']='Unmatched, foulon'
        _,issues,_,actions,_=evaluate(rows)
        self.assertTrue(any(x['code']=='incomplete_ft_trip'for x in issues))

    def test_unique_replacement_shooter_award_is_not_discarded(self):
        rows=game([event('Commits Foul','B',clock='19:00',text='Defender, foul personal 2freethrow;'),
            event('Draw Foul',clock='19:00',text='Injured, foulon'),
            event('Free Throw',clock='19:00',result='missed',value=1,text='Replacement, freethrow 1of2 missed'),
            event('Free Throw',clock='18:30',result='made',value=1,text='Replacement, freethrow 2of2 made')])
        _,issues,_,actions,_=evaluate(rows)
        self.assertEqual(len([a for a in actions if a['kind']=='ft_trip']),1)
        self.assertFalse(any(x['code']=='incomplete_ft_trip'for x in issues))

    def test_live_play_after_old_award_blocks_long_fragment_pair(self):
        _,issues,_,actions,_=evaluate(game([
            event('Commits Foul','B',clock='19:00',text='Other, foul personal shooting;2freethrow;'),
            event('Draw Foul',clock='19:00',text='Player, foulon'),
            event('Layup','B',clock='18:40',result='made',value=2),
            event('Free Throw',clock='18:25',result='missed',value=1,text='Player, freethrow 1of2 missed'),
            event('Free Throw',clock='18:02',result='made',value=1,text='Player, freethrow 2of2 made')]))
        self.assertEqual(len([a for a in actions if a['kind']=='ft_trip']),2)
        self.assertIn('incomplete_ft_trip',[i['code'] for i in issues])

    def test_late_named_ft_shooter_rebound_window_includes_awarding_foul(self):
        rows=game([event('Layup','B',clock='19:00',result='missed',value=2),
                   event('Commits Foul','B',clock='19:00',text='Other, foul personal 2freethrow;'),
                   event('Draw Foul',clock='19:00',text='Player, foulon'),
                   event('Free Throw',clock='18:59',result='made',value=1,text='Player, freethrow 1of2 made'),
                   event('Free Throw',clock='18:59',result='made',value=1,text='Player, freethrow 2of2 made'),
                   event('Defensive Rebound',clock='18:55',text='Player, rebound defensive')])
        _,issues,_,actions,events=evaluate(rows)
        from additional_control import ordinary_award_evidence
        actions=ordinary_award_evidence(actions,events,lambda *a:None,lambda *a:None)
        widened=control_windows(actions,lambda *a:None)
        self.assertIsNotNone(widened)
        selected=[a for a in widened if a['period']==1]
        self.assertEqual({a['time'] for a in selected},{65})
        solution=ordering.solve(widened,['A','B'],[1,2],lambda *a,**kw:None,lambda *a:None)
        self.assertIsNotNone(solution);self.assertFalse(issues)

    def test_composite_prior_stoppage_proves_final_miss_for_late_dreb(self):
        rows=game([
            event('Layup',clock='19:10',result='missed',value=2),
            event('Offensive Rebound',clock='19:10'),
            event('Tip In',clock='19:10',result='missed',value=2),
            event('Defensive Rebound','B',clock='19:10'),
            event('Commits Foul',clock='19:10',text='Player, foul personal shooting;2freethrow;'),
            event('Free Throw','B',clock='19:10',result='made',value=1,text='Other, freethrow 1of2 made'),
            event('Free Throw','B',clock='19:10',result='missed',value=1,text='Other, freethrow 2of2 missed'),
            event('Layup',clock='19:00',result='made',value=2),
            event('Defensive Rebound',clock='18:59')])
        _,issues,repairs,actions,events=evaluate(rows)
        from additional_control import ordinary_award_evidence
        actions=ordinary_award_evidence(actions,events,lambda *a:None,lambda *a:None)
        widened=control_windows(actions,lambda code,ev,detail:repairs.append({'code':code}))
        solution=ordering.solve(widened or actions,['A','B'],[1,2],lambda *a:None,lambda *a:None)
        self.assertIsNotNone(solution);self.assertFalse(issues)
        self.assertIn('bounded_rebound_control_clock_window',[r['code'] for r in repairs])

    def test_same_clock_second_chance_miss_has_late_oreb_then_dreb(self):
        solution,issues,_,_,_=evaluate(game([
            event('Layup',clock='19:00',result='missed',value=2),
            event('Layup',clock='19:00',result='missed',value=2,text='Other, 2pt layup 2ndchance; missed'),
            event('Defensive Rebound','B',clock='18:58'),
            event('Offensive Rebound',clock='18:57',text='Team, rebound offensive team;'),
            event('Layup','B',clock='18:40',result='made',value=2)]))
        self.assertIsNotNone(solution);self.assertFalse(issues)

    def test_late_putback_oreb_can_cross_opponent_made_ft_administration(self):
        solution,issues,_,actions,_=evaluate(game([
            event('Layup',clock='19:10',result='missed',value=2),
            event('Tip In',clock='19:09',result='made',value=2,text='Player, 2pt tipin 2ndchance; made'),
            event('Commits Foul',clock='19:09',text='Other, foul personal shooting;2freethrow;'),
            event('Free Throw','B',clock='19:08',result='made',value=1,text='Other, freethrow 1of2 made'),
            event('Free Throw','B',clock='19:08',result='made',value=1,text='Other, freethrow 2of2 made'),
            event('Offensive Rebound',clock='19:07',text='Player, rebound offensive')]))
        self.assertIsNotNone(solution);self.assertFalse(issues)
        self.assertEqual(sum(len(a['events']) for a in actions if a['kind']=='ft_trip'),2)

    def test_crossed_ft_miss_does_not_prove_late_putback_rebound(self):
        solution,*_=evaluate(game([
            event('Layup',clock='19:10',result='missed',value=2),
            event('Tip In',clock='19:09',result='made',value=2,text='Player, 2pt tipin 2ndchance; made'),
            event('Free Throw','B',clock='19:08',result='made',value=1,text='Other, freethrow 1of2 made'),
            event('Free Throw','B',clock='19:08',result='missed',value=1,text='Other, freethrow 2of2 missed'),
            event('Offensive Rebound',clock='19:07',text='Player, rebound offensive')]))
        self.assertIsNone(solution)

    def test_late_defensive_rebound_precedes_ensuing_fastbreak_basket(self):
        solution,issues,_,_,_=evaluate(game([
            event('Layup','B',clock='19:10',result='missed',value=2),
            event('Layup',clock='19:03',result='made',value=2,text='Scorer, 2pt layup fastbreak; made'),
            event('Defensive Rebound',clock='19:02',text='Rebounder, rebound defensive'),
            event('Layup','B',clock='18:50',result='made',value=2)]))
        self.assertIsNotNone(solution);self.assertFalse(issues)

    def test_late_defensive_then_offensive_rebounds_keep_both_misses(self):
        solution,issues,_,actions,_=evaluate(game([
            event('Layup','B',clock='19:10',result='missed',value=2),
            event('Layup',clock='19:06',result='missed',value=2),
            event('Defensive Rebound',clock='19:05'),
            event('Offensive Rebound',clock='19:04'),
            event('Layup',clock='18:50',result='made',value=2)]))
        self.assertIsNotNone(solution);self.assertFalse(issues)
        self.assertEqual(sum(a['kind']=='dreb' for a in actions),1)
        self.assertEqual(sum(a['kind']=='oreb' for a in actions),1)

    def test_held_ball_and_late_defensive_rebound_keep_control_search(self):
        solution,issues,_,_,_=evaluate(game([
            event('Layup','B',clock='19:10',result='missed',value=2),
            event('Jumpball (held ball)',clock='19:07',text='Team, jumpball heldball'),
            event('Defensive Rebound',clock='19:03'),
            event('Layup',clock='18:50',result='made',value=2)]))
        self.assertIsNotNone(solution);self.assertFalse(issues)

    def test_multiple_second_chance_misses_and_late_rebounds_all_survive(self):
        solution,issues,_,actions,_=evaluate(game([
            event('Layup',clock='19:10',result='missed',value=2,text='First, 2pt layup 2ndchance; missed'),
            event('Layup',clock='19:10',result='missed',value=2,text='Second, 2pt layup 2ndchance; missed'),
            event('Offensive Rebound',clock='19:08',text='Third, rebound offensive'),
            event('Offensive Rebound',clock='19:07',text='Fourth, rebound offensive'),
            event('Layup',clock='19:00',result='made',value=2)]))
        self.assertIsNotNone(solution);self.assertFalse(issues)
        self.assertEqual(sum(a['kind']=='oreb' for a in actions),2)

    def test_delayed_rebound_before_turnover_is_reordered_not_removed(self):
        rows = game([event('Layup', clock='19:00', result='missed', value=2),
                     event('Turnover', clock='18:58'), event('Offensive Rebound', clock='18:57'),
                     event('Layup', 'B', clock='18:40', result='made', value=2)])
        original = deepcopy(rows)
        solution, issues, repairs, actions, es = evaluate(rows)
        self.assertIsNotNone(solution)
        self.assertFalse(issues)
        self.assertEqual(rows, original)
        self.assertEqual(solution['period_counts'], [(2, 1), (1, 0)])
        self.assertEqual(sorted(e['id'] for a in actions for e in a['events']), [1, 2, 3, 4, 5])
        self.assertIn('bounded_rebound_control_clock_window', [r['code'] for r in repairs])

    def test_rebound_drift_outside_bound_remains_unresolved(self):
        solution, *_ = evaluate(game([event('Layup', clock='19:00', result='missed', value=2),
                                     event('Turnover', clock='18:58'), event('Offensive Rebound', clock='18:50')]))
        self.assertIsNone(solution)

    def test_explicit_second_chance_is_continuation_without_fake_rebound(self):
        rows = game([event('Layup', result='missed', value=2),
                     event('Layup', clock='18:58', result='made', value=2, text='Player, 2pt layup 2ndchance; made')])
        solution, issues, _, actions, _ = evaluate(rows)
        self.assertIsNotNone(solution)
        self.assertFalse(issues)
        self.assertFalse(any(a['kind'] in ['oreb', 'dreb'] for a in actions))
        self.assertEqual(solution['period_counts'], [(1, 1), (1, 0)])

    def test_same_team_shot_without_continuation_evidence_still_fails(self):
        solution, *_ = evaluate(game([event('Layup', result='missed', value=2),
                                     event('Layup', clock='18:58', result='made', value=2)]))
        self.assertIsNone(solution)

    def test_foul_clock_between_fg_and_ft_links_and_one(self):
        solution, issues, repairs, actions, _ = evaluate(game([
            event('Layup', result='made', value=2),
            event('Commits Foul', 'B', clock='18:55', text='Other, foul personal 1freethrow;'),
            event('Free Throw', clock='18:49', result='made', value=1, text='Player, freethrow 1of1 made')]))
        self.assertIsNotNone(solution)
        self.assertFalse(issues)
        self.assertEqual(solution['period_counts'], [(1, 1), (1, 0)])
        self.assertIn('and_one_foul_clock_between_shots', [r['code'] for r in repairs])

    def test_intervening_turnover_prevents_drifting_and_one_group(self):
        _, _, repairs, _, _ = evaluate(game([
            event('Layup', result='made', value=2), event('Turnover', 'B', clock='18:58'),
            event('Commits Foul', 'B', clock='18:55', text='Other, foul personal 1freethrow;'),
            event('Free Throw', clock='18:49', result='made', value=1, text='Player, freethrow 1of1 made')]))
        self.assertNotIn('and_one_foul_clock_between_shots', [r['code'] for r in repairs])

    def test_lane_violation_ends_one_ft_award_without_fictitious_attempt(self):
        solution, issues, repairs, actions, _ = evaluate(game([
            event('Commits Foul', 'B', text='Other, foul personal shooting;2freethrow;'),
            event('Free Throw', result='made', value=1, text='Player, freethrow 1of2 made'),
            event('Turnover', clock='18:57', text='Teammate, turnover laneviolation')]))
        self.assertIsNotNone(solution)
        self.assertFalse(issues)
        ft_events = [e for a in actions for e in a['events'] if e['kind'] == 'ft']
        self.assertEqual(len(ft_events), 1)
        self.assertEqual(solution['period_counts'], [(1, 1), (1, 0)])
        self.assertIn('ft_award_ended_by_lane_violation', [r['code'] for r in repairs])

    def test_late_same_player_rebound_precedes_explicit_putback(self):
        solution, issues, repairs, _, _ = evaluate(game([
            event('Layup', clock='19:10', result='missed', value=2, text='Other, 2pt layup missed'),
            event('Layup', clock='19:07', result='made', value=2, text='Player, 2pt layup 2ndchance; made'),
            event('Offensive Rebound', clock='19:00', text='Player, rebound offensive'),
            event('Turnover', 'B', clock='18:40')]))
        self.assertIsNotNone(solution)
        self.assertFalse(issues)
        self.assertEqual(solution['period_counts'], [(2, 1), (1, 0)])
        self.assertIn('bounded_rebound_control_clock_window', [r['code'] for r in repairs])

    def test_late_different_player_rebound_is_not_assigned_to_putback(self):
        solution, *_ = evaluate(game([
            event('Layup', clock='19:10', result='missed', value=2),
            event('Layup', clock='19:07', result='made', value=2, text='Player, 2pt layup 2ndchance; made'),
            event('Offensive Rebound', clock='19:00', text='Other, rebound offensive')]))
        self.assertIsNone(solution)

    def test_late_team_rebound_and_explicit_second_chance_have_bounded_window(self):
        solution, issues, repairs, _, _ = evaluate(game([
            event('Layup', clock='19:10', result='missed', value=2),
            event('Three Point Jumper', clock='19:09', result='made', value=3, text='Scorer, 3pt jumpshot 2ndchance; made'),
            event('Offensive Rebound', clock='19:08', text='Team, rebound offensive team;'),
            event('Layup','B',clock='19:00',result='made',value=2)]))
        self.assertIsNotNone(solution)
        self.assertFalse(issues)
        self.assertIn('bounded_rebound_control_clock_window',[r['code'] for r in repairs])

    def test_same_clock_offball_foul_can_retain_made_basket(self):
        solution, issues, _, actions, _ = evaluate(game([
            event('Layup', result='made', value=2, text='Shooter, 2pt layup made'),
            event('Commits Foul', 'B', clock='19:00', text='Defender, foul personal'),
            event('Draw Foul', clock='19:00', text='Teammate, foulon'),
            event('Layup', clock='18:40', result='made', value=2)]))
        self.assertIsNotNone(solution)
        self.assertEqual(solution['period_counts'], [(1, 1), (1, 0)])
        self.assertTrue(actions[0]['retention_candidate'])

    def test_later_clock_foul_does_not_retain_prior_made_basket(self):
        solution, _, _, actions, _ = evaluate(game([
            event('Layup', result='made', value=2, text='Shooter, 2pt layup made'),
            event('Commits Foul', 'B', clock='18:57', text='Defender, foul personal'),
            event('Draw Foul', clock='18:57', text='Teammate, foulon'),
            event('Layup', clock='18:40', result='made', value=2)]))
        self.assertIsNotNone(solution)
        self.assertFalse(actions[0].get('retention_candidate', False))
        self.assertEqual(solution['period_counts'], [(2, 2), (1, 0)])

    def test_basket_after_foul_and_elapsed_clock_is_new_live_phase(self):
        solution, _, _, actions, _ = evaluate(game([
            event('Commits Foul', 'B', clock='00:04', text='Defender, foul personal'),
            event('Draw Foul', clock='00:04', text='Teammate, foulon'),
            event('Layup', clock='00:01', result='made', value=2, text='Shooter, 2pt layup made')]))
        self.assertIsNotNone(solution)
        made = next(a for a in actions if a['kind']=='fg')
        self.assertFalse(made.get('retention_candidate', False))

    def test_observed_nonshooting_foul_award_is_distinct_from_basket_retention(self):
        solution, _, _, actions, _ = evaluate(game([
            event('Layup', result='made', value=2, text='Shooter, 2pt layup made'),
            event('Commits Foul', 'B', clock='18:57', text='Defender, foul personal'),
            event('Draw Foul', clock='18:57', text='Shooter, foulon'),
            event('Layup', clock='18:40', result='made', value=2)]))
        self.assertIsNotNone(solution)
        self.assertEqual(solution['period_counts'], [(2, 2), (1, 0)])
        self.assertFalse(actions[0].get('retention_candidate', False))

    def test_reversed_clock_attempt_numbers_still_form_one_trip(self):
        solution, issues, repairs, acts, _ = evaluate(game([
            event('Commits Foul', 'B', clock='19:01', text='Other, foul personal shooting;2freethrow;'),
            event('Free Throw', clock='19:00', result='made', value=1, text='Player, freethrow 2of2 made'),
            event('Free Throw', clock='18:53', result='made', value=1, text='Player, freethrow 1of2 made')]))
        self.assertIsNotNone(solution)
        self.assertFalse(issues)
        self.assertEqual(solution['period_counts'], [(1, 1), (1, 0)])
        trip = next(a for a in acts if a['kind']=='ft_trip')
        self.assertEqual([e['attempt'] for e in trip['events']], [1, 2])
        self.assertIn('complementary_ft_numbers_across_clocks', [r['code'] for r in repairs])

    def test_reversed_final_missed_ft_retains_its_observed_rebound(self):
        solution, issues, _, acts, _ = evaluate(game([
            event('Commits Foul', 'B', clock='19:01', text='Other, foul personal shooting;2freethrow;'),
            event('Free Throw', clock='19:00', result='missed', value=1, text='Player, freethrow 2of2 missed'),
            event('Defensive Rebound', 'B', clock='18:59'),
            event('Free Throw', clock='18:53', result='made', value=1, text='Player, freethrow 1of2 made')]))
        self.assertIsNotNone(solution)
        self.assertFalse(issues)
        self.assertEqual(sum(a['kind']=='dreb' for a in acts), 1)
        self.assertEqual(solution['period_counts'], [(1, 1), (1, 0)])

    def test_long_numbered_trip_clock_drift_requires_unique_award(self):
        rows = game([
            event('Commits Foul', 'B', clock='19:20', text='Other, foul personal shooting;2freethrow;'),
            event('Free Throw', clock='19:00', result='made', value=1, text='Player, freethrow 1of2 made'),
            event('Free Throw', clock='18:38', result='made', value=1, text='Player, freethrow 2of2 made')])
        solution, issues, *_ = evaluate(rows)
        self.assertIsNotNone(solution)
        self.assertFalse(issues)
        rows[0]['event_description'] = 'Other, foul personal'
        _, issues, *_ = evaluate(rows)
        self.assertTrue(any(e['code']=='incomplete_ft_trip' for e in issues))

    def test_ambiguous_and_one_enumerates_all_associations(self):
        rows = game([
            event('Layup', clock='19:00', result='made', value=2),
            event('Turnover', 'B', clock='18:50'),
            event('Layup', clock='18:50', result='made', value=2),
            event('Commits Foul', 'B', clock='18:50', text='Other, foul personal shooting;1freethrow;'),
            event('Free Throw', clock='18:50', result='made', value=1, text='Player, freethrow 1of1 made')])
        _, _, _, acts, events = evaluate(rows)
        variants = and_one_variants(acts, events)
        self.assertEqual(len(variants), 2)
        counts = []
        for variant in variants:
            self.assertEqual(sorted(e['id'] for a in variant['actions'] for e in a['events']), [1, 2, 3, 4, 5, 6])
            issues = []
            solved = ordering.solve(variant['actions'], ['A','B'], [1,2], lambda *a,**k:issues.append(a), lambda *a:None)
            self.assertIsNotNone(solved)
            self.assertFalse(issues)
            counts.append(solved['period_counts'])
        self.assertEqual(counts[0], counts[1])
        self.assertIsNone(and_one_variants(acts, events, limit=1))

    def test_opening_jump_timestamp_after_first_score(self):
        solution, issues, repairs, _, _ = evaluate(game([
            event('Layup', clock='19:57', result='made', value=2),
            event('won Jumpball', clock='19:55'), event('Turnover', 'B', clock='19:35')]))
        self.assertIsNotNone(solution)
        self.assertFalse(issues)
        self.assertIn('opening_jump_clock_drift', [r['code'] for r in repairs])


if __name__ == '__main__':
    unittest.main()
