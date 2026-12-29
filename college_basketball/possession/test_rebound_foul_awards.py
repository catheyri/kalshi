import unittest

from test_reconstruct import event, game
from reconstruct import normalize
from ordering import prepare, solve
from rebound_foul_awards import constrain_rebound_foul_awards


def prepared(raw):
    events = normalize(game(raw), lambda *args: None)
    actions = prepare(events, lambda *args: None, lambda *args: None)
    return constrain_rebound_foul_awards(actions, events, lambda *args: None, lambda *args: None)


class ReboundFoulTests(unittest.TestCase):
    def terminal_miss_sample(self):
        return [event('Layup', clock='19:02', result='missed', value=2),
            event('Defensive Rebound', 'B', text='Rebounder, rebound defensive'),
            event('Commits Foul', 'B', text='Other, foul personal oneandone;'),
            event('Draw Foul', text='Player, foulon'),
            event('Free Throw', result='made', value=1, text='Player, freethrow 1of2 made'),
            event('Free Throw', result='missed', value=1, text='Player, freethrow 2of2 missed'),
            event('Defensive Rebound', 'B', clock='18:59', text='Other, rebound defensive')]

    def test_actual_rebound_can_establish_control_before_missed_bonus(self):
        from reconstruct import reconstruct
        r = reconstruct(game(self.terminal_miss_sample()))
        self.assertTrue(r['boundary_eligible'], r['issues'])
        self.assertEqual(r['period_count_proof'][0], (2, 2))
        self.assertIn('named_rebound_ordinary_foul_control', [x['code'] for x in r['repairs']])
        self.assertFalse(r['exact_event_order'])

    def test_two_same_clock_rebounds_remain_exchangeable(self):
        from reconstruct import reconstruct
        raw = self.terminal_miss_sample()
        raw[-1]['clock'] = '19:00'
        r = reconstruct(game(raw))
        self.assertTrue(r['boundary_eligible'], r['issues'])
        self.assertEqual(r['period_count_proof'][0], (2, 2))
        actions = prepared(raw)
        foul = next(a for a in actions if a['kind'] == 'foul')
        self.assertFalse({2, 7} & set(foul.get('must_follow_ids', [])))

    def test_same_clock_foul_after_prior_shot_requires_named_rebound(self):
        raw = self.terminal_miss_sample()
        raw[1]['event_description'] = 'Team, rebound defensive team;'
        self.assertFalse(any(a.get('observed_rebound_control') for a in prepared(raw)))

    def test_second_chance_free_throws_do_not_prove_new_fouler_possession(self):
        raw = self.terminal_miss_sample()
        for row in raw:
            if row['event_type'] == 'Free Throw':
                row['event_description'] += ' 2ndchance;'
        self.assertFalse(any(a.get('observed_rebound_control') for a in prepared(raw)))

    def test_second_rebound_requires_another_observed_miss(self):
        raw = self.terminal_miss_sample()
        raw[-2].update(event_result='made', event_description='Player, freethrow 2of2 made')
        raw[-1]['clock'] = '19:00'
        self.assertFalse(any(a.get('observed_rebound_control') for a in prepared(raw)))

    def bonus_sample(self, final='made'):
        return [event('Layup', clock='19:01', result='missed', value=2),
                event('Commits Foul', 'B', text='Other, foul personal oneandone;'),
                event('Draw Foul', text='Player, foulon'),
                event('Free Throw', result='made', value=1, text='Player, freethrow 1of2 made'),
                event('Free Throw', result=final, value=1, text=f'Player, freethrow 2of2 {final}'),
                event('Defensive Rebound', 'B', clock='18:59')]

    def test_live_rebound_precedes_bonus_with_made_final_ft(self):
        from reconstruct import reconstruct
        raw = game(self.bonus_sample())
        from copy import deepcopy
        before = deepcopy(raw)
        r = reconstruct(raw)
        self.assertEqual(raw, before)
        self.assertTrue(r['boundary_eligible'], r['issues'])
        self.assertEqual(r['period_count_proof'][0], (2, 2))
        self.assertTrue(r['uncertain_event_clocks'])
        self.assertFalse(r['exact_event_order'])

    def test_missed_final_ft_does_not_force_rebound_before_bonus(self):
        actions = prepared(self.bonus_sample('missed'))
        self.assertFalse(any(a.get('rebound_foul_requires_box_match') for a in actions))

    def test_competing_live_action_blocks_bonus_rebound_repair(self):
        raw = self.bonus_sample()
        raw.append(event('Turnover', clock='19:00'))
        self.assertFalse(any(a.get('rebound_foul_requires_box_match') for a in prepared(raw)))

    def sample(self):
        return [event('Layup', result='missed', value=2),
                event('Defensive Rebound', 'B'),
                event('Commits Foul', 'B', text='Other, foul personal'),
                event('Draw Foul', text='Player, foulon'),
                event('Layup', clock='18:40', result='made', value=2)]

    def test_recorded_rebound_precedes_nonshooting_award(self):
        actions = prepared(self.sample())
        foul = next(a for a in actions if a['kind'] == 'foul')
        self.assertTrue(foul['observed_rebound_control'])
        self.assertNotIn(2, foul.get('must_follow_ids', []))
        result = solve(actions, ['A', 'B'], [1, 2], lambda *args: None, lambda *args: None)
        self.assertIsNotNone(result)
        self.assertEqual(result['period_counts'][0], (2, 2))

    def test_foul_can_precede_the_same_clock_miss_and_rebound(self):
        from reconstruct import reconstruct
        raw = self.sample()
        raw[-1]['event_team'] = 'B'
        r = reconstruct(game(raw))
        self.assertTrue(r['boundary_eligible'], r['issues'])
        self.assertEqual(r['period_count_proof'][0], (2, 1))

    def test_competing_event_or_missing_drawn_evidence_rejected(self):
        for changed in ['ft', 'held', 'drawn', 'shooting', 'team_rebound']:
            raw = self.sample()
            if changed == 'ft':
                raw.append(event('Free Throw', result='made', value=1, text='Player, freethrow 1of1 made'))
            if changed == 'held':
                raw.append(event('Jumpball (Held)', text='Team, jumpball heldball'))
            if changed == 'drawn':
                raw.pop(3)
            if changed == 'shooting':
                raw[2]['event_description'] = 'Other, foul personal shooting;2freethrow;'
            if changed == 'team_rebound':
                raw[1]['event_description'] = 'Team, rebound defensive team;'
            self.assertFalse(any(a.get('rebound_foul_requires_box_match') for a in prepared(raw)), changed)


if __name__ == '__main__':
    unittest.main()
