import unittest
from reconstruct import normalize
from ordering import prepare
from test_reconstruct import event, game
from count_ledger import certify_counts


def ledger(raw):
    issues = []
    es = normalize(raw, lambda code,*a,**kw: issues.append(code))
    aa = prepare(es, lambda code,*a,**kw: issues.append(code), lambda *a: None)
    return certify_counts(aa, es, ['A', 'B'], sorted({e['period'] for e in es}))


class LedgerTests(unittest.TestCase):
    def test_full_graph_only_and_source_conflict_flags_reject_direct_certificate(self):
        for flag, reason in [('retained_technical_to_control_uncertain', 'full_graph_control_required'),
                             ('compound_ft_control_multiset', 'full_graph_control_required'),
                             ('isolated_made_ft_requires_reference', 'full_graph_control_required'),
                             ('rebound_technical_to_control_uncertain', 'full_graph_control_required'),
                             ('multiple_coach_technical_count_multiset', 'full_graph_control_required'),
                             ('basket_foul_phase_requires_graph', 'full_graph_control_required'),
                             ('penalty_assignment_requires_full_graph', 'full_graph_control_required'),
                             ('deadball_foul_award_conflict', 'deadball_foul_award_conflict')]:
            with self.subTest(flag=flag):
                es = normalize(game([event('Layup', result='made', value=2)]), lambda *a,**kw: None)
                aa = prepare(es, lambda *a,**kw: None, lambda *a: None)
                aa[0][flag] = True
                result = certify_counts(aa, es, ['A','B'], [1])
                self.assertFalse(result['eligible'])
                self.assertEqual(result['reason'], reason)

    def test_known_attempt_and_endpoint_identity(self):
        data = game([event('won Jumpball', clock='20:00'),
                     event('Layup', result='missed', value=2),
                     event('Offensive Rebound', clock='18:58'),
                     event('Layup', clock='18:50', result='made', value=2),
                     event('Turnover', 'B', clock='18:30')])
        r = ledger(data)
        self.assertTrue(r['eligible'])
        self.assertEqual(r['counts'], {'A': 3, 'B': 1})
        self.assertFalse(r['eligible_for_possession_features'])

    def test_unrecorded_live_rebound_cannot_be_assumed(self):
        r = ledger(game([event('Layup', result='missed', value=2),
                         event('Layup', 'B', clock='18:30', result='made', value=2)]))
        self.assertFalse(r['eligible'])

    def test_period_end_miss_is_already_an_attempt(self):
        r = ledger(game([event('Layup', clock='00:00', result='missed', value=2)]))
        self.assertTrue(r['eligible'])
        self.assertEqual(r['counts'], {'A': 2, 'B': 0})

    def test_technical_does_not_create_attempt(self):
        r = ledger(game([event('won Jumpball', clock='20:00'),
                         event('Commits Foul', 'B', text='Other, foul technical classa;2freethrow;'),
                         event('Free Throw', result='made', value=1, text='Player, freethrow 1of2 made'),
                         event('Free Throw', result='made', value=1, text='Player, freethrow 2of2 made'),
                         event('Layup', clock='18:30', result='made', value=2)]))
        self.assertTrue(r['eligible'])
        self.assertEqual(r['counts'], {'A': 2, 'B': 1})

    def test_unpaired_held_ball_stays_ambiguous(self):
        r = ledger(game([event('Layup', result='missed', value=2),event('Jumpball (held ball)')]))
        self.assertFalse(r['eligible'])

    def test_defensive_deadball_after_miss_is_an_endpoint(self):
        r = ledger(game([event('Layup', result='missed', value=2),
                         event('Deadball Rebound', 'B', clock='18:59', text='Team, rebound defensivedeadball'),
                         event('Layup', 'B', clock='18:30', result='made', value=2)]))
        self.assertTrue(r['eligible'])
        self.assertEqual(r['counts'], {'A': 3, 'B': 1})

    def test_offensive_deadball_retains_a_missed_attempt(self):
        r = ledger(game([event('Layup', result='missed', value=2),
                         event('Deadball Rebound', clock='18:59', text='Team, rebound offensivedeadball'),
                         event('Layup', clock='18:30', result='made', value=2)]))
        self.assertTrue(r['eligible'])
        self.assertEqual(r['counts'], {'A': 2, 'B': 1})

    def test_loose_ball_foul_awards_opponent_without_live_rebound(self):
        r = ledger(game([event('Layup', result='missed', value=2),
                         event('Commits Foul', clock='18:58', text='Player, foul personal oneandone;'),
                         event('Draw Foul', 'B', clock='18:58', text='Other, foulon'),
                         event('Free Throw', 'B', clock='18:58', result='made', value=1, text='Other, freethrow 1of2 made'),
                         event('Free Throw', 'B', clock='18:58', result='made', value=1, text='Other, freethrow 2of2 made')]))
        self.assertTrue(r['eligible'])
        self.assertEqual(r['counts'], {'A': 3, 'B': 1})

    def test_unrelated_later_foul_cannot_resolve_old_miss(self):
        r = ledger(game([event('Layup', result='missed', value=2),
                         event('Commits Foul', clock='18:40', text='Player, foul personal oneandone;'),
                         event('Free Throw', 'B', clock='18:40', result='made', value=1, text='Other, freethrow 1of2 made'),
                         event('Free Throw', 'B', clock='18:40', result='made', value=1, text='Other, freethrow 2of2 made')]))
        self.assertFalse(r['eligible'])

    def test_actual_live_rebound_prevents_duplicate_deadball_resolution(self):
        r = ledger(game([event('Layup', result='missed', value=2),
                         event('Defensive Rebound', 'B', clock='18:59'),
                         event('Deadball Rebound', 'B', clock='18:59', text='Team, rebound defensivedeadball'),
                         event('Layup', 'B', clock='18:30', result='made', value=2)]))
        self.assertTrue(r['eligible'])
        self.assertEqual(r['counts'], {'A': 3, 'B': 1})

    def test_individual_period_can_be_certified_for_hybrid_proof(self):
        raw = game([event('Layup', result='made', value=2)])
        es = normalize(raw, lambda *a,**kw: None)
        aa = prepare(es, lambda *a,**kw: None, lambda *a: None)
        r = certify_counts(aa, es, ['A','B'], [2])
        self.assertTrue(r['eligible'])
        self.assertEqual(r['period_counts'], [(1,0)])

    def test_final_clock_rebound_must_follow_missed_free_throw(self):
        from count_ledger import _end_options
        raw = game([event('Free Throw', clock='00:02', result='made', value=1, text='Player, freethrow 1of2 made'),
                    event('Free Throw', clock='00:02', result='missed', value=1, text='Player, freethrow 2of2 missed'),
                    event('Defensive Rebound', 'B', clock='00:02')])
        es = normalize(raw, lambda *a,**kw: None)
        aa = prepare(es, lambda *a,**kw: None, lambda *a: None)
        options = _end_options([a for a in aa if a['period'] == 1], ['A','B'], 1200, set())
        self.assertTrue(options)
        self.assertEqual({owner for owner,_,_ in options}, {1})

    def test_final_defensive_deadball_establishes_silent_opponent_possession(self):
        r = ledger(game([event('Layup', clock='00:10', result='missed', value=2),
                         event('Deadball Rebound', 'B', clock='00:05', text='Team, rebound defensivedeadball')]))
        self.assertTrue(r['eligible'])
        self.assertEqual(r['counts'], {'A': 2, 'B': 1})

    def test_long_gap_deadball_needs_no_intervening_live_action(self):
        r = ledger(game([event('Layup', result='missed', value=2),
                         event('Deadball Rebound', 'B', clock='18:40', text='Team, rebound defensivedeadball'),
                         event('Layup', 'B', clock='18:30', result='made', value=2)]))
        self.assertTrue(r['eligible'])
        self.assertEqual(r['counts'], {'A': 3, 'B': 1})
        r = ledger(game([event('Layup', result='missed', value=2),
                         event('Layup', 'B', clock='18:50', result='made', value=2),
                         event('Deadball Rebound', 'B', clock='18:40', text='Team, rebound defensivedeadball')]))
        self.assertFalse(r['eligible'])

    def test_foul_that_awarded_ft_cannot_resolve_its_final_miss(self):
        from count_ledger import _local_accounting_options
        raw = game([event('Commits Foul', 'B', text='Other, foul personal oneandone;'),
                    event('Draw Foul', text='Player, foulon'),
                    event('Free Throw', result='made', value=1, text='Player, freethrow 1of2 made'),
                    event('Free Throw', result='missed', value=1, text='Player, freethrow 2of2 missed')])
        es = normalize(raw, lambda *a,**kw: None)
        aa = prepare(es, lambda *a,**kw: None, lambda *a: None)
        options = _local_accounting_options([a for a in aa if a['period']==1], ['A','B'], es)
        self.assertEqual(options, [((0,0),(0,0),[])])

    def test_positive_foul_award_counts_unattempted_possession(self):
        from count_ledger import _observed_foul_adjustment
        raw = game([event('Turnover', clock='19:00'),
                    event('Commits Foul', 'B', clock='18:59', text='Other, foul personal'),
                    event('Draw Foul', clock='18:59', text='Player, foulon')])
        es = normalize(raw, lambda *a,**kw: None)
        aa = prepare(es, lambda *a,**kw: None, lambda *a: None)
        aa[1]['observed_foul_award'] = True
        r = _observed_foul_adjustment([a for a in aa if a['period']==1], ['A','B'], set())
        self.assertEqual(r[:2], ((0,1),(0,1)))

    def test_same_clock_rebound_proves_foul_is_defensive(self):
        from count_ledger import _observed_foul_adjustment
        raw = game([event('Layup', clock='19:00', result='missed', value=2),
                    event('Defensive Rebound', 'B', clock='18:59'),
                    event('Commits Foul', clock='18:59', text='Player, foul personal'),
                    event('Draw Foul', 'B', clock='18:59', text='Other, foulon')])
        es = normalize(raw, lambda *a,**kw: None)
        aa = prepare(es, lambda *a,**kw: None, lambda *a: None)
        aa[2]['observed_foul_award'] = True
        r = _observed_foul_adjustment([a for a in aa if a['period']==1], ['A','B'], set())
        self.assertEqual(r[:2], ((0,0),(0,0)))

    def test_next_live_bucket_resolves_local_foul_alternatives(self):
        from count_ledger import _observed_foul_options, _observed_foul_adjustment
        raw = game([event('Layup', result='missed', value=2),
                    event('Commits Foul', 'B', clock='18:59', text='Other, foul personal'),
                    event('Draw Foul', clock='18:59', text='Player, foulon'),
                    event('Layup', clock='18:30', result='made', value=2)])
        es = normalize(raw, lambda *a,**kw: None)
        aa = prepare(es, lambda *a,**kw: None, lambda *a: None)
        next(a for a in aa if a['kind'] == 'foul')['observed_foul_award'] = True
        period = [a for a in aa if a['period'] == 1]
        options = _observed_foul_options(period, ['A','B'], set())
        self.assertEqual({(*a,*e) for a,e,_,_ in options}, {(-1,0,0,0)})
        self.assertEqual(_observed_foul_adjustment(period, ['A','B'], set())[:2], ((-1,0),(0,0)))
        r = certify_counts(aa, es, ['A','B'], [1])
        self.assertTrue(r['eligible'])
        self.assertEqual(r['counts'], {'A':1, 'B':1})

    def test_successive_foul_choices_preserve_control_delta_correlation(self):
        from count_ledger import _observed_foul_options
        raw = game([event('Layup', result='missed', value=2),
                    event('Commits Foul', 'B', clock='18:59', text='Other, foul personal'),
                    event('Draw Foul', clock='18:59', text='Player, foulon'),
                    event('Commits Foul', clock='18:58', text='Player, foul personal'),
                    event('Draw Foul', 'B', clock='18:58', text='Other, foulon')])
        es = normalize(raw, lambda *a,**kw: None)
        aa = prepare(es, lambda *a,**kw: None, lambda *a: None)
        for a in aa:
            if a['kind'] == 'foul': a['observed_foul_award'] = True
        options = _observed_foul_options([a for a in aa if a['period'] == 1], ['A','B'], set())
        self.assertEqual({(*a,*e) for a,e,_,_ in options}, {(0,0,1,0)})
        self.assertEqual({tuple(proof['state']) for _,_,_,proof in options}, {(1,-1)})

    def test_foul_prerequisite_prevents_resolving_its_own_ft_miss(self):
        from count_ledger import _observed_foul_options
        raw = game([event('Layup', 'B', clock='19:10', result='made', value=2),
                    event('Commits Foul', 'B', text='Other, foul personal oneandone;'),
                    event('Draw Foul', text='Player, foulon'),
                    event('Free Throw', result='made', value=1, text='Player, freethrow 1of2 made'),
                    event('Free Throw', result='missed', value=1, text='Player, freethrow 2of2 missed')])
        es = normalize(raw, lambda *a,**kw: None)
        aa = prepare(es, lambda *a,**kw: None, lambda *a: None)
        foul = next(a for a in aa if a['kind'] == 'foul')
        trip = next(a for a in aa if a['kind'] == 'ft_trip')
        foul['observed_foul_award'] = True
        foul['foul_award_evidence'] = [foul['id']] + [e['id'] for e in trip['events']]
        trip['must_follow_ids'] = [foul['id']]
        options = _observed_foul_options([a for a in aa if a['period'] == 1], ['A','B'], set())
        self.assertEqual({(*a,*e) for a,e,_,_ in options}, {(0,0,0,0)})
        self.assertEqual({tuple(proof['state']) for _,_,_,proof in options}, {(0,0)})

    def test_unpaired_held_awards_need_control_proof_even_with_complete_box_stats(self):
        raw = game([event('Layup', clock='19:30', result='made', value=2),
                    event('Jumpball (held ball)', 'B', clock='19:20'),
                    event('Layup', clock='19:10', result='made', value=2),
                    event('Layup', 'B', clock='18:50', result='made', value=2),
                    event('Jumpball (held ball)', clock='18:40'),
                    event('Layup', 'B', clock='18:30', result='made', value=2)])
        es = normalize(raw, lambda *a,**kw: None)
        aa = prepare(es, lambda *a,**kw: None, lambda *a: None)
        r = certify_counts(aa, es, ['A','B'], [1], accounted_held_awards=True)
        self.assertTrue(r['eligible'])
        self.assertEqual(r['counts'], {'A':4, 'B':3})

    def test_final_held_award_cannot_be_silently_treated_as_statistical(self):
        raw = game([event('Layup', clock='19:30', result='made', value=2),
                    event('Jumpball (held ball)', 'B', clock='19:20')])
        es = normalize(raw, lambda *a,**kw: None)
        aa = prepare(es, lambda *a,**kw: None, lambda *a: None)
        r = certify_counts(aa, es, ['A','B'], [1], accounted_held_awards=True)
        self.assertFalse(r['eligible'])
        self.assertEqual(r['reason'], 'ledger_count_ambiguity')

    def test_same_clock_rebound_before_new_miss_does_not_block_shotclock_correction(self):
        raw = game([event('Layup', clock='19:00', result='missed', value=2),
                    event('Offensive Rebound', clock='18:59'),
                    event('Layup', clock='18:59', result='missed', value=2),
                    event('Turnover', clock='18:59', text='Team, turnover shotclock team;')])
        es = normalize(raw, lambda *a,**kw: None)
        aa = prepare(es, lambda *a,**kw: None, lambda *a: None)
        r = certify_counts(aa, es, ['A','B'], [1])
        self.assertTrue(r['eligible'])
        self.assertEqual(r['counts'], {'A':1, 'B':1})

    def test_ordinary_award_cannot_invent_possession_after_same_clock_turnover(self):
        raw = game([event('Layup', clock='19:01', result='missed', value=2),
                    event('Offensive Rebound', clock='19:00'),
                    event('Turnover', clock='19:00'),
                    event('Commits Foul', 'B', clock='19:00', text='Other, foul personal'),
                    event('Draw Foul', clock='19:00', text='Player, foulon')])
        es = normalize(raw, lambda *a,**kw: None)
        aa = prepare(es, lambda *a,**kw: None, lambda *a: None)
        next(a for a in aa if a['kind'] == 'foul')['observed_foul_award'] = True
        r = certify_counts(aa, es, ['A','B'], [1])
        self.assertTrue(r['eligible'])
        self.assertEqual(r['counts'], {'A':1, 'B':1})

    def test_positive_held_winner_controls_boundary_and_count(self):
        from count_ledger import _end_options
        raw = game([event('Layup', clock='19:30', result='made', value=2),
                    event('Jumpball (held ball)', 'B', clock='19:20')])
        es = normalize(raw, lambda *a,**kw: None)
        aa = prepare(es, lambda *a,**kw: None, lambda *a: None)
        held = next(a for a in aa if a['kind'] == 'held')
        held['held_awarded_team'] = 'A'
        r = certify_counts(aa, es, ['A','B'], [1], accounted_held_awards=True)
        self.assertTrue(r['eligible'])
        self.assertEqual(r['counts'], {'A':2, 'B':1})
        options = _end_options([a for a in aa if a['period'] == 1], ['A','B'], 1200, set())
        self.assertEqual({owner for owner,_,_ in options}, {0})
        held['held_retention_proven'] = True
        held['held_retention_team'] = 'B'
        r = certify_counts(aa, es, ['A','B'], [1], accounted_held_awards=True)
        self.assertFalse(r['eligible'])

    def test_positive_held_retention_has_no_extra_terminal(self):
        raw = game([event('Layup', clock='19:30', result='made', value=2),
                    event('Jumpball (held ball)', 'B', clock='19:20')])
        es = normalize(raw, lambda *a,**kw: None)
        aa = prepare(es, lambda *a,**kw: None, lambda *a: None)
        held = next(a for a in aa if a['kind'] == 'held')
        held['held_retention_proven'] = True
        held['held_retention_team'] = 'B'
        r = certify_counts(aa, es, ['A','B'], [1], accounted_held_awards=True)
        self.assertTrue(r['eligible'])
        self.assertEqual(r['counts'], {'A':1, 'B':1})

    def test_retained_final_basket_cannot_hide_an_unresolved_earlier_miss(self):
        raw = game([event('Layup', clock='19:00', result='missed', value=2),
                    event('Layup', clock='18:30', result='made', value=2),
                    event('Layup', 'B', clock='18:00', result='made', value=2),
                    event('Layup', clock='00:01', result='made', value=2),
                    event('Commits Foul', 'B', clock='00:01', text='Other, foul personal')])
        es = normalize(raw, lambda *a,**kw: None)
        aa = prepare(es, lambda *a,**kw: None, lambda *a: None)
        next(a for a in aa if a['kind'] == 'fg' and a['time'] == 1199)['retention_candidate'] = True
        r = certify_counts(aa, es, ['A','B'], [1])
        self.assertFalse(r['eligible'])
        self.assertEqual(r['reason'], 'ledger_no_agreement')

    def test_final_live_control_without_pending_miss_always_needs_attempt_unit(self):
        from count_ledger import _end_options
        raw = game([event('Layup', clock='00:01', result='made', value=2),
                    event('Commits Foul', 'B', clock='00:01', text='Other, foul personal')])
        es = normalize(raw, lambda *a,**kw: None)
        aa = prepare(es, lambda *a,**kw: None, lambda *a: None)
        fg = next(a for a in aa if a['kind'] == 'fg' and a['period'] == 1)
        fg['retention_candidate'] = True
        options = _end_options([a for a in aa if a['period'] == 1], ['A','B'], 1200, {fg['id']})
        self.assertTrue(options)
        self.assertTrue(all(attempts == ((1,0),) for owner,_,attempts in options))

    def test_first_uncertain_technical_turnover_cannot_be_pruned_by_wrong_first_owner(self):
        raw = game([event('Turnover', clock='19:59'),
                    event('Layup', 'B', clock='19:30', result='made', value=2)])
        es = normalize(raw, lambda *a,**kw: None)
        aa = prepare(es, lambda *a,**kw: None, lambda *a: None)
        technical = next(a for a in aa if a['kind'] == 'to' and a['period'] == 1)
        technical['kind'] = 'statistical_to'
        technical['technical_to_control_uncertain'] = True
        r = certify_counts(aa, es, ['A','B'], [1])
        self.assertFalse(r['eligible'])
        self.assertEqual(r['reason'], 'uncertain_initial_technical_turnover')

    def test_unadministered_technical_marker_requires_full_graph_even_if_to_is_live(self):
        raw = game([event('Layup', 'B', clock='19:50', result='made', value=2),
                    event('Turnover', clock='19:40')])
        es = normalize(raw, lambda *a,**kw: None)
        aa = prepare(es, lambda *a,**kw: None, lambda *a: None)
        turnover = next(a for a in aa if a['kind'] == 'to')
        turnover['unadministered_technical_turnover'] = True
        turnover['unadministered_technical_turnover_live_corroborated'] = True
        r = certify_counts(aa, es, ['A','B'], [1])
        self.assertFalse(r['eligible'])
        self.assertEqual(r['reason'], 'unadministered_technical_requires_full_graph')

    def test_observed_technical_turnover_is_counted_when_next_control_requires_it(self):
        raw = game([event('Layup', 'B', clock='19:50', result='made', value=2),
                    event('Turnover', clock='19:40'),
                    event('Layup', 'B', clock='19:20', result='made', value=2)])
        es = normalize(raw, lambda *a,**kw: None)
        aa = prepare(es, lambda *a,**kw: None, lambda *a: None)
        technical = next(a for a in aa if a['kind'] == 'to' and a['period'] == 1)
        technical['kind'] = 'statistical_to'
        technical['technical_to_control_uncertain'] = True
        r = certify_counts(aa, es, ['A','B'], [1])
        self.assertTrue(r['eligible'])
        self.assertEqual(r['period_counts'], [(2,2)])
        support = r['evidence'][0]['support']
        self.assertTrue(all(any(e['action_kind'] == 'statistical_to'
                                and e['attempt_adjustment'] == [1,0]
                                and e['endpoint_adjustment'] == [1,0]
                                for e in s['local_control_adjustments']) for s in support))

    def test_offsetting_uncertain_technical_turnovers_cannot_hide_count_ambiguity(self):
        raw = game([event('Layup', 'B', clock='19:50', result='made', value=2),
                    event('Turnover', clock='19:40'),
                    event('Turnover', 'B', clock='19:40'),
                    event('Layup', clock='19:20', result='made', value=2)])
        es = normalize(raw, lambda *a,**kw: None)
        aa = prepare(es, lambda *a,**kw: None, lambda *a: None)
        for technical in [a for a in aa if a['kind'] == 'to' and a['period'] == 1]:
            technical['kind'] = 'statistical_to'
            technical['technical_to_control_uncertain'] = True
        r = certify_counts(aa, es, ['A','B'], [1])
        self.assertFalse(r['eligible'])
        self.assertEqual(r['reason'], 'ledger_count_ambiguity')
        self.assertEqual(r['possible_counts'], [(1,2),(2,3)])

    def test_opponent_deadball_after_two_missed_fts_is_mandatory_when_proven(self):
        from count_ledger import _definite_deadball, _local_accounting_options
        from deadball_awards import constrain_deadball_awards
        raw = game([event('Free Throw', clock='00:02', result='missed', value=1,
                          text='Player, freethrow 1of2 missed'),
                    event('Deadball Rebound', clock='00:02',
                          text='Team, rebound offensivedeadball'),
                    event('Free Throw', clock='00:02', result='missed', value=1,
                          text='Player, freethrow 2of2 missed'),
                    event('Deadball Rebound', 'B', clock='00:02',
                          text='Team, rebound defensivedeadball')])
        es = normalize(raw, lambda *a,**kw: None)
        aa = prepare(es, lambda *a,**kw: None, lambda *a: None)
        aa = constrain_deadball_awards(aa, es, lambda *a,**kw: None, lambda *a: None)
        period = [a for a in aa if a['period'] == 1]
        award = next(a for a in period if a['kind'] == 'deadball' and a['team'] == 'B')
        self.assertTrue(_definite_deadball(award, period))
        options = _local_accounting_options(period, ['A','B'], es)
        self.assertEqual({de for _,de,_ in options}, {(1,0)})
        r = certify_counts(aa, es, ['A','B'], [1])
        self.assertTrue(r['eligible'])
        self.assertEqual(r['period_counts'], [(1,1)])

    def test_offensive_deadball_at_opposing_bonus_stoppage_is_not_forced_retention(self):
        raw = game([event('Layup', clock='19:00', result='missed', value=2),
                    event('Commits Foul', clock='18:59', text='Player, foul personal oneandone;'),
                    event('Draw Foul', 'B', clock='18:59', text='Other, foulon'),
                    event('Deadball Rebound', clock='18:59', text='Team, rebound offensivedeadball'),
                    event('Free Throw', 'B', clock='18:59', result='made', value=1, text='Other, freethrow 1of2 made'),
                    event('Free Throw', 'B', clock='18:59', result='made', value=1, text='Other, freethrow 2of2 made'),
                    event('Commits Foul', 'B', clock='18:59', text='Other, foul personal oneandone;'),
                    event('Draw Foul', clock='18:59', text='Player, foulon'),
                    event('Free Throw', clock='18:59', result='made', value=1, text='Player, freethrow 1of2 made'),
                    event('Free Throw', clock='18:59', result='made', value=1, text='Player, freethrow 2of2 made'),
                    event('Layup', 'B', clock='18:30', result='made', value=2)])
        es = normalize(raw, lambda *a,**kw: None)
        aa = prepare(es, lambda *a,**kw: None, lambda *a: None)
        r = certify_counts(aa, es, ['A','B'], [1])
        self.assertTrue(r['eligible'], r)
        self.assertEqual(r['period_counts'], [(3,2)])


if __name__ == '__main__':
    unittest.main()
