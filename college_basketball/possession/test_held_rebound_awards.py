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

    def test_different_clocks_do_not_supply_simultaneous_pair(self):
        raw = game([event('Layup', clock='19:00', result='missed', value=2),
                    event('Defensive Rebound', 'B', clock='18:58'),
                    event('Jumpball (held ball)', clock='18:57')])
        _, _, repairs = infer(raw)
        self.assertFalse(repairs)


if __name__ == '__main__':
    unittest.main()
