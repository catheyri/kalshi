import unittest
from reconstruct import normalize
from ordering import prepare, solve
from test_reconstruct import event, game
from held_rebound_awards import infer_held_rebound_awards


def infer(raw, mutate=None):
    issues, repairs = [], []
    events = normalize(raw, lambda *a,**kw: None)
    actions = prepare(events, lambda *a,**kw: None, lambda *a: None)
    if mutate: mutate(actions)
    result = infer_held_rebound_awards(actions, events,
        lambda code, ids=None, detail=None: issues.append((code, ids, detail)),
        lambda code, es, detail: repairs.append((code, [e['id'] for e in es], detail)))
    return result, issues, repairs


class HeldReboundAwardTests(unittest.TestCase):
    def source(self, team='B', kind='Defensive Rebound', text=None):
        return game([event('Layup', clock='19:00', result='missed', value=2),
                     event(kind, team, clock='18:58', text=text),
                     event('Jumpball (held ball)', clock='18:58')])

    def test_defensive_rebound_identifies_award_without_double_count(self):
        actions, issues, repairs = infer(self.source())
        held = next(a for a in actions if a['kind'] == 'held')
        rebound = next(a for a in actions if a['kind'] == 'dreb')
        self.assertEqual(held['held_awarded_team'], 'B')
        self.assertIn(rebound['id'], held['must_follow_ids'])
        self.assertTrue(held['held_rebound_award_requires_box_match'])
        self.assertFalse(issues)
        self.assertEqual(len(repairs), 1)
        solution = solve(actions, ['A','B'], [1], lambda *a,**kw: None, lambda *a: None)
        self.assertEqual(solution['period_counts'], [(1,1)])

    def test_offensive_rebound_proves_retention(self):
        actions, _, _ = infer(self.source(team='A', kind='Offensive Rebound'))
        self.assertEqual(next(a for a in actions if a['kind'] == 'held')['held_awarded_team'], 'A')
        solution = solve(actions, ['A','B'], [1], lambda *a,**kw: None, lambda *a: None)
        self.assertEqual(solution['period_counts'], [(1,0)])

    def test_team_rebound_is_not_named_simultaneous_retrieval_evidence(self):
        actions, _, repairs = infer(self.source(text='Team, rebound defensive team;'))
        self.assertFalse(repairs)
        self.assertFalse(next(a for a in actions if a['kind'] == 'held').get('held_awarded_team'))

    def test_recorded_turnover_prevents_inference(self):
        raw = self.source()
        raw.insert(3, event('Turnover', 'B', clock='18:57'))
        _, _, repairs = infer(game(raw))
        self.assertFalse(repairs)

    def test_competing_miss_prevents_inference(self):
        raw = game([event('Layup', clock='19:00', result='missed', value=2),
                    event('Layup', clock='18:59', result='missed', value=2),
                    event('Defensive Rebound', 'B', clock='18:58'),
                    event('Jumpball (held ball)', clock='18:58')])
        _, _, repairs = infer(raw)
        self.assertFalse(repairs)

    def test_special_penalty_prevents_inference(self):
        raw = self.source()
        raw.insert(3, event('Commits Foul', clock='18:58', text='Player, foul technical classa;2freethrow;'))
        _, _, repairs = infer(game(raw))
        self.assertFalse(repairs)

    def test_conflicting_explicit_winner_rejects_without_overwriting(self):
        def mutate(actions):
            next(a for a in actions if a['kind'] == 'held')['held_awarded_team'] = 'A'
        actions, issues, repairs = infer(self.source(), mutate)
        self.assertEqual([x[0] for x in issues], ['held_rebound_winner_conflict'])
        self.assertFalse(repairs)
        self.assertEqual(next(a for a in actions if a['kind'] == 'held')['held_awarded_team'], 'A')

    def test_two_second_clock_difference_does_not_supply_pair(self):
        raw = game([event('Layup', clock='19:00', result='missed', value=2),
                    event('Defensive Rebound', 'B', clock='18:58'),
                    event('Jumpball (held ball)', clock='18:56')])
        _, _, repairs = infer(raw)
        self.assertFalse(repairs)

    def test_one_second_late_offensive_rebound_is_same_held_award(self):
        raw = game([event('Layup', clock='19:00', result='missed', value=2),
                    event('Jumpball (held ball)', clock='18:55'),
                    event('Offensive Rebound', clock='18:54'),
                    event('Layup', clock='18:40', result='made', value=2)])
        actions, issues, repairs = infer(raw)
        held = next(a for a in actions if a['kind'] == 'held')
        rebound = next(a for a in actions if a['kind'] == 'oreb')
        self.assertEqual(held['held_awarded_team'], 'A')
        self.assertEqual(held['time'], rebound['time'])
        self.assertNotEqual(held['events'][0]['time'], rebound['events'][0]['time'])
        self.assertEqual(held['held_rebound_clock_window'], [65, 66])
        solution = solve(actions, ['A','B'], [1], lambda *a,**kw: None, lambda *a: None)
        self.assertEqual(solution['period_counts'], [(1,1)])
        self.assertFalse(issues)
        self.assertEqual(len(repairs), 1)

    def test_held_one_second_after_named_rebound_is_same_award(self):
        raw = game([event('Layup', clock='19:00', result='missed', value=2),
                    event('Defensive Rebound', 'B', clock='18:58'),
                    event('Jumpball (held ball)', clock='18:57')])
        actions, issues, repairs = infer(raw)
        self.assertEqual(next(a for a in actions if a['kind'] == 'held')['held_awarded_team'], 'B')
        self.assertFalse(issues)
        self.assertTrue(repairs)

    def test_displaced_out_of_bounds_arrow_does_not_relabel_rebound_as_simultaneous(self):
        raw = game([event('Layup', clock='19:00', result='missed', value=2),
                    event('Offensive Rebound', clock='18:58'),
                    event('Jumpball (out of bounds)', 'B', clock='18:57', text='Team, jumpball outofbounds')])
        actions, issues, repairs = infer(raw)
        self.assertFalse(repairs)
        self.assertIsNone(next(a for a in actions if a['kind'] == 'held').get('held_awarded_team'))

    def test_exact_pair_remains_valid_with_a_separate_next_clock_held_marker(self):
        raw = game([event('Layup', clock='19:00', result='missed', value=2),
                    event('Defensive Rebound', 'B', clock='19:00'),
                    event('Jumpball (held ball)', 'B', clock='19:00'),
                    event('Jumpball (held ball)', 'B', clock='18:59')])
        actions, issues, repairs = infer(raw)
        held = [a for a in actions if a['kind'] == 'held']
        self.assertEqual(held[0]['held_awarded_team'], 'B')
        self.assertIsNone(held[1].get('held_awarded_team'))
        self.assertEqual(len(repairs), 1)

    def test_displaced_pair_with_another_action_is_not_collapsed(self):
        for other in [event('Layup', clock='18:57', result='missed', value=2),
                      event('Commits Foul', 'B', clock='18:57', text='Player, foul personal')]:
            with self.subTest(kind=other['event_type']):
                raw = game([event('Layup', clock='19:00', result='missed', value=2),
                            event('Jumpball (held ball)', clock='18:58'),
                            other, event('Offensive Rebound', clock='18:57')])
                actions, issues, repairs = infer(raw)
                self.assertFalse(repairs)
                self.assertIsNone(next(a for a in actions if a['kind'] == 'held').get('held_awarded_team'))


if __name__ == '__main__':
    unittest.main()
