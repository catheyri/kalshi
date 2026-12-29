import unittest
from unittest.mock import patch

from hybrid_counts import certify_periods
from ordering import prepare
from reconstruct import normalize
from test_reconstruct import event, game


def inputs(rows):
    events = normalize(game(rows), lambda *a, **kw: None)
    return prepare(events, lambda *a, **kw: None, lambda *a: None), events


class HybridCountAmbiguityTests(unittest.TestCase):
    def test_complete_graph_alternatives_cannot_be_selected_by_ledger(self):
        actions, events = inputs([event('won Jumpball', clock='20:00'),
                                  event('Jumpball (held ball)', clock='19:50'),
                                  event('Jumpball (held ball)', clock='19:49'),
                                  event('Layup', clock='19:40', result='made', value=2)])
        accounting = {'eligible':True, 'period_counts':[(1,1)], 'evidence':[{'diagnostic':'preserve me'}]}
        with patch('hybrid_counts.certify_counts', return_value=accounting):
            result = certify_periods(actions, events, ['A','B'], [1])
        self.assertFalse(result['eligible'])
        self.assertEqual(result['graph_issues'][0]['detail']['possible_counts'], [(1,1),(2,2)])
        self.assertEqual(result['ledger_rejection']['reason'], 'complete_graph_count_ambiguity')
        self.assertEqual(result['ledger_rejection']['diagnostic_ledger'], accounting)

    def test_positive_control_constraint_removes_graph_ambiguity(self):
        actions, events = inputs([event('won Jumpball', clock='20:00'),
                                  event('Jumpball (held ball)', clock='19:50'),
                                  event('Jumpball (held ball)', clock='19:49'),
                                  event('Layup', clock='19:40', result='made', value=2)])
        for action in actions:
            if action['kind'] == 'held':
                action['held_awarded_team'] = 'A'
        with patch('hybrid_counts.certify_counts', side_effect=AssertionError('No accounting override needed')):
            result = certify_periods(actions, events, ['A','B'], [1])
        self.assertTrue(result['eligible'])
        self.assertEqual(result['period_counts'], [(1,1)])
        self.assertEqual(result['proofs'][0]['method'], 'complete_event_graph')

    def test_unresolved_chronology_does_not_itself_claim_multiple_graph_counts(self):
        actions, events = inputs([event('Layup', clock='19:50', result='made', value=2),
                                  event('Layup', clock='19:40', result='made', value=2)])
        accounting = {'eligible':True, 'period_counts':[(2,1)], 'evidence':[]}
        with patch('hybrid_counts.certify_counts', return_value=accounting):
            result = certify_periods(actions, events, ['A','B'], [1])
        self.assertTrue(result['eligible'])
        self.assertEqual(result['proofs'][0]['method'], 'attempt_endpoint_ledgers')


if __name__ == '__main__':
    unittest.main()
