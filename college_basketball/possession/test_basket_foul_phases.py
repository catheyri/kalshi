import unittest
from copy import deepcopy

from basket_foul_phases import model_basket_foul_phases
from count_ledger import certify_counts
from ordering import prepare, solve, solve_bucket, transitions
from reconstruct import normalize
from test_reconstruct import event, game


def prepared(rows):
    events = [e for e in normalize(game(rows), lambda *a, **kw: None) if e['period'] == 1]
    actions = prepare(events, lambda *a, **kw: None, lambda *a: None)
    return model_basket_foul_phases(actions, events, lambda *a: None), events


class BasketFoulPhaseTests(unittest.TestCase):
    def test_same_scorer_retention_resolves_control_without_invented_opponent_possession(self):
        actions, events = prepared([
            event('won Jumpball', clock='20:00'),
            event('Layup', clock='19:50', result='made', value=2),
            event('Layup', 'B', clock='19:40', result='made', value=2, text='Scorer, 2pt layup made'),
            event('Commits Foul', clock='19:40', text='Defender, foul personal looseball;'),
            event('Draw Foul', 'B', clock='19:40', text='Scorer, foulon'),
            event('Layup', 'B', clock='19:20', result='made', value=2)])
        issues = []
        result = solve(actions, ['A', 'B'], [1],
                       lambda code, ids=None, detail=None: issues.append((code, detail)), lambda *a: None)
        self.assertIsNotNone(result)
        self.assertEqual(result['period_counts'], [(2, 1)])
        self.assertFalse(issues)
        self.assertEqual(certify_counts(actions, events, ['A', 'B'], [1])['reason'],
                         'full_graph_control_required')

    def test_multi_foul_bucket_keeps_all_matching_phases(self):
        actions, _ = prepared([
            event('Layup', result='made', value=2, text='Scorer, 2pt layup made'),
            event('Commits Foul', 'B', text='First, foul personal'),
            event('Draw Foul', text='Teammate, foulon'),
            event('Commits Foul', 'B', text='Second, foul personal'),
            event('Draw Foul', text='Scorer, foulon')])
        self.assertTrue(actions[0]['retention_candidate'])
        fouls = [a for a in actions if a['kind'] == 'foul']
        self.assertTrue(all(a['basket_foul_phase_requires_graph'] for a in fouls))
        outcomes = solve_bucket((0, -1), actions, ['A', 'B'], 1200)
        self.assertEqual({(h + (owner == 0), a + (owner == 1))
                          for owner, miss, h, a in outcomes}, {(1, 0), (1, 1)})

    def test_later_opposing_offense_can_prove_an_invariant_count(self):
        actions, _ = prepared([
            event('Layup', result='made', value=2, text='Scorer, 2pt layup made'),
            event('Commits Foul', 'B', text='Defender, foul personal'),
            event('Draw Foul', text='Scorer, foulon'),
            event('Layup', 'B', clock='18:40', result='made', value=2)])
        result = solve(actions, ['A', 'B'], [1], lambda *a, **kw: None, lambda *a: None)
        self.assertIsNotNone(result)
        self.assertEqual(result['period_counts'], [(2, 1)])

    def test_new_retention_does_not_erase_a_later_supported_foul_award_path(self):
        from additional_control import ordinary_award_evidence
        rows = [event('Layup', clock='19:50', result='made', value=2),
                event('Layup', 'B', clock='19:40', result='made', value=2),
                event('Commits Foul', clock='19:40', text='First, foul personal'),
                event('Draw Foul', 'B', clock='19:40', text='Other, foulon'),
                event('Commits Foul', clock='19:40', text='Second, foul personal'),
                event('Draw Foul', 'B', clock='19:40', text='Player, foulon'),
                event('Commits Foul', clock='19:30', text='Third, foul personal oneandone;'),
                event('Draw Foul', 'B', clock='19:30', text='Player, foulon'),
                event('Free Throw', 'B', clock='19:30', result='made', value=1, text='Player, freethrow 1of2 made'),
                event('Free Throw', 'B', clock='19:30', result='made', value=1, text='Player, freethrow 2of2 made'),
                event('Layup', clock='19:10', result='made', value=2)]
        events = normalize(game(rows), lambda *a, **kw: None)
        actions = prepare(events, lambda *a, **kw: None, lambda *a: None)
        actions = ordinary_award_evidence(actions, events, lambda *a, **kw: None, lambda *a: None)
        self.assertTrue(next(a for a in actions if a['id'] == 7)['observed_foul_award'])
        actions = model_basket_foul_phases(actions, events, lambda *a: None)
        proof = next(a for a in actions if a['id'] == 7)['foul_award_prior_control_proof']
        self.assertEqual(proof['conditional_on_ordinary_basket_event_ids'], [2])
        issues = []
        result = solve(actions, ['A', 'B'], [1],
                       lambda code, ids=None, detail=None: issues.append((code, detail)), lambda *a: None)
        self.assertIsNone(result)
        self.assertEqual(issues[-1][1]['possible_counts'], [(2, 2), (3, 3)])

    def test_bare_entitlement_does_not_supply_an_extra_foul_ending(self):
        actions, _ = prepared([
            event('Layup', result='made', value=2),
            event('Commits Foul', 'B', text='Defender, foul personal'),
            event('Draw Foul', text='Player, foulon')])
        foul = next(a for a in actions if a['kind'] == 'foul')
        result = transitions((1, -1), foul, ['A', 'B'], 1200,
                             bucket_initial_owner=0, prior_endings=1)
        self.assertEqual(result, [((1, -1), -1, -1)])
        foul['observed_foul_award'] = True
        self.assertFalse(transitions((1, -1), foul, ['A', 'B'], 1200,
                                    bucket_initial_owner=0, prior_endings=1))
        actions, _ = prepared([
            event('Layup', result='made', value=2),
            event('Commits Foul', 'B', clock='18:59', text='Defender, foul personal'),
            event('Draw Foul', clock='18:59', text='Player, foulon')])
        self.assertFalse(any(a.get('basket_foul_phase_requires_graph') for a in actions))

    def test_shooting_special_and_missing_drawn_evidence_are_not_reinterpreted(self):
        for label in ['personal shooting;1freethrow;', 'technical classa;', 'personal offensive;']:
            actions, _ = prepared([
                event('Layup', result='made', value=2),
                event('Commits Foul', 'B', text=f'Defender, foul {label}'),
                event('Draw Foul', text='Player, foulon')])
            self.assertFalse(any(a.get('basket_foul_phase_requires_graph') for a in actions))
        actions, _ = prepared([event('Layup', result='made', value=2),
                               event('Commits Foul', 'B', text='Defender, foul personal')])
        self.assertFalse(any(a.get('basket_foul_phase_requires_graph') for a in actions))

    def test_all_alternative_paths_retain_every_source_action(self):
        actions, _ = prepared([
            event('Layup', result='made', value=2),
            event('Layup', 'B', result='made', value=2),
            event('Layup', result='made', value=2),
            event('Layup', 'B', result='made', value=2),
            event('Commits Foul', text='Defender, foul personal'),
            event('Draw Foul', 'B', text='Player, foulon')])
        original = sorted(e['id'] for a in actions for e in a['events'])
        for a in actions:
            if a['kind'] == 'fg':
                a['retention_candidate'] = True
        expected = set()
        def visit(todo, state, hc, ac):
            if not todo:
                expected.add((*state, hc, ac))
                return
            for i, action in enumerate(todo):
                for after, ended, started in transitions(state, action, ['A', 'B'], 1200,
                        bucket_initial_owner=0, prior_endings=hc+ac):
                    visit(todo[:i]+todo[i+1:], after, hc+(ended == 0), ac+(ended == 1))
        visit(actions, (0, -1), 0, 0)
        outcomes = solve_bucket((0, -1), deepcopy(actions), ['A', 'B'], 1200)
        self.assertEqual(set(outcomes), expected)
        for path, ambiguous in outcomes.values():
            self.assertEqual(sorted(e['id'] for step in path for e in step['action']['events']), original)


if __name__ == '__main__':
    unittest.main()
