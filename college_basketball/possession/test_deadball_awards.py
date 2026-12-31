import unittest
from test_reconstruct import event, game
from reconstruct import normalize, reconstruct
from ordering import prepare, solve_bucket
from deadball_awards import constrain_deadball_awards


def prepared(rows):
    issues, repairs = [], []
    issue = lambda code, ids=None, **kw: issues.append(code)
    repair = lambda code, es, detail: repairs.append(code)
    es = normalize(game(rows), issue)
    aa = prepare(es, issue, repair)
    return constrain_deadball_awards(aa, es, issue, repair), issues, repairs


class DeadballAwardTests(unittest.TestCase):
    def test_conflicting_deadball_credit_and_foul_award_cannot_certify_counts(self):
        rows = game([event('Layup', clock='11:13', result='missed', value=2),
            event('Commits Foul', 'B', clock='11:11', text='Defender, foul personal'),
            event('Draw Foul', clock='11:11'),
            event('Deadball Rebound', 'B', clock='11:11', text='Team, rebound defensivedeadball'),
            event('Layup', clock='11:05', result='made', value=2)])
        r = reconstruct(rows)
        self.assertFalse(r['boundary_eligible'])
        self.assertFalse(r.get('count_certificate', {}).get('eligible'))
        self.assertIn('deadball_foul_award_conflict', r['issue_counts'])
        from hybrid_counts import independent_ledger
        self.assertFalse(independent_ledger(rows)['eligible'])

    def test_foul_recipient_consistent_with_deadball_credit_is_not_conflict(self):
        aa, issues, _ = prepared([event('Layup', clock='11:13', result='missed', value=2),
            event('Commits Foul', 'B', clock='11:11', text='Defender, foul personal'),
            event('Draw Foul', clock='11:11'),
            event('Deadball Rebound', clock='11:11', text='Team, rebound offensivedeadball')])
        self.assertNotIn('deadball_foul_award_conflict', issues)
        self.assertTrue(next(a for a in aa if a['kind'] == 'deadball').get('definite_deadball_award'))

    def test_recorded_turnover_separates_deadball_and_foul_phases(self):
        aa, issues, _ = prepared([event('Layup', clock='11:13', result='missed', value=2),
            event('Deadball Rebound', 'B', clock='11:11', text='Team, rebound defensivedeadball'),
            event('Commits Foul', 'B', clock='11:11', text='Defender, foul offensive'),
            event('Turnover', 'B', clock='11:11', text='Defender, turnover offensive'),
            event('Draw Foul', clock='11:11')])
        self.assertNotIn('deadball_foul_award_conflict', issues)

    def test_own_fts_cannot_explain_defensive_credit_on_opponents_miss(self):
        aa, _, _ = prepared([event('Free Throw', result='missed', value=1, text='Player, freethrow 1of2 missed'),
            event('Free Throw', result='made', value=1, text='Player, freethrow 2of2 made'),
            event('Layup', 'B', result='missed', value=2),
            event('Deadball Rebound', text='Team, rebound defensivedeadball')])
        award = next(a for a in aa if a['kind'] == 'deadball')
        self.assertTrue(award.get('definite_deadball_award'))
        self.assertEqual(award['must_follow_ids'], [3])

    def test_opponent_defensive_credit_resolves_final_missed_ft(self):
        r = reconstruct(game([event('Commits Foul', 'B', clock='00:01', text='Other, foul personal shooting;2freethrow;'),
            event('Free Throw', clock='00:01', result='missed', value=1, text='Player, freethrow 1of2 missed'),
            event('Free Throw', clock='00:01', result='missed', value=1, text='Player, freethrow 2of2 missed'),
            event('Deadball Rebound', 'B', clock='00:01', text='Team, rebound defensivedeadball')]))
        self.assertTrue(r['boundary_eligible'], r['issues'])
        self.assertEqual(r['period_count_proof'][0], (1, 1))
        self.assertIn('defensive_deadball_after_final_ft', [x['code'] for x in r['repairs']])

    def test_ft_offensive_deadball_credit_does_not_prove_terminal_award(self):
        aa, _, repairs = prepared([event('Free Throw', result='missed', value=1, text='Player, freethrow 1of2 missed'),
            event('Free Throw', result='missed', value=1, text='Player, freethrow 2of2 missed'),
            event('Deadball Rebound', text='Team, rebound offensivedeadball')])
        self.assertNotIn('defensive_deadball_after_final_ft', repairs)
        self.assertFalse(any(a.get('definite_deadball_award') for a in aa))

    def test_second_chance_miss_deadball_resolves_final_shot(self):
        r = reconstruct(game([event('Layup', clock='00:03', result='missed', value=2),
            event('Offensive Rebound', clock='00:01'),
            event('Layup', clock='00:01', result='missed', value=2, text='Player, 2pt layup 2ndchance; missed'),
            event('Deadball Rebound', 'B', clock='00:01', text='Team, rebound defensivedeadball')]))
        self.assertTrue(r['boundary_eligible'], r['issues'])
        self.assertEqual(r['counts'], {'A': 2, 'B': 1})

    def test_earlier_ft_rebound_resolves_ft_before_later_fg(self):
        aa, _, _ = prepared([event('Free Throw', clock='00:04', result='missed', value=1, text='Player, freethrow 1of1 missed'),
            event('Defensive Rebound', 'B', clock='00:03'),
            event('Layup', 'B', clock='00:01', result='missed', value=2),
            event('Deadball Rebound', clock='00:01', text='Team, rebound defensivedeadball')])
        self.assertTrue(next(a for a in aa if a['kind'] == 'deadball')['definite_deadball_award'])

    def test_rebound_after_an_intervening_fg_does_not_resolve_ft(self):
        aa, _, _ = prepared([event('Free Throw', clock='00:08', result='missed', value=1, text='Player, freethrow 1of1 missed'),
            event('Layup', clock='00:06', result='missed', value=2),
            event('Offensive Rebound', clock='00:05'),
            event('Layup', clock='00:01', result='missed', value=2),
            event('Deadball Rebound', 'B', clock='00:01', text='Team, rebound defensivedeadball')])
        self.assertFalse(next(a for a in aa if a['kind'] == 'deadball').get('definite_deadball_award'))

    def test_explicit_defensive_award_has_no_noop_branch(self):
        aa, issues, repairs = prepared([event('Layup', result='missed', value=2),
            event('Deadball Rebound', 'B', text='Team, rebound defensivedeadball')])
        bucket = [a for a in aa if a['period'] == 1]
        outcomes = solve_bucket((-1, -1), bucket, ['A', 'B'], 1200)
        self.assertEqual(set(outcomes), {(1, -1, 1, 0)})
        self.assertIn('explicit_non_ft_deadball_award', repairs)

    def test_offensive_award_retains_the_missed_possession(self):
        rows = game([event('Layup', result='missed', value=2),
            event('Deadball Rebound', text='Team, rebound offensivedeadball'),
            event('Layup', clock='18:50', result='made', value=2)])
        r = reconstruct(rows)
        self.assertTrue(r['boundary_eligible'], r['issues'])
        self.assertEqual(len([p for p in r['possessions'] if p['period'] == 1 and p['offense'] == 'A']), 1)

    def test_intermediate_ft_and_horn_annotations_are_not_awards(self):
        for clock, extra in [('19:00', [event('Free Throw', result='missed', value=1, text='Player, freethrow 1of2 missed')]), ('00:00', [])]:
            aa, _, _ = prepared([event('Layup', clock=clock, result='missed', value=2),
                event('Deadball Rebound', 'B', clock=clock, text='Team, rebound defensivedeadball'), *extra])
            self.assertFalse(any(a.get('definite_deadball_award') for a in aa))

    def test_lodged_ball_uses_deadball_credit_not_held_team(self):
        aa, issues, _ = prepared([event('Layup', result='missed', value=2),
            event('Jumpball (lodgedball)', text='Team, jumpball lodgedball'),
            event('Deadball Rebound', 'B', text='Team, rebound defensivedeadball')])
        held = next(a for a in aa if a['kind'] == 'held')
        self.assertEqual(held['held_awarded_team'], 'B')
        outcomes = solve_bucket((-1, -1), [a for a in aa if a['period'] == 1], ['A', 'B'], 1200)
        self.assertEqual(set(outcomes), {(1, -1, 1, 0)})
