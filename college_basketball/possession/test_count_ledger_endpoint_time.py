import unittest
from count_ledger import certify_counts
from ordering import prepare, solve, ft_stoppage_windows
from reconstruct import normalize
from test_reconstruct import event, game


def evaluate(rows):
    events = normalize(game(rows), lambda *a, **kw: None)
    actions = prepare(events, lambda *a, **kw: None, lambda *a: None)
    original_clocks = [(e['id'], e['time']) for e in events]
    widened = ft_stoppage_windows(actions, lambda *a: None)
    assert widened is not None
    graph = solve(widened, ['A', 'B'], [1], lambda *a, **kw: None, lambda *a: None)
    ledger = certify_counts(widened, events, ['A', 'B'], [1])
    assert original_clocks == [(e['id'], e['time']) for e in events]
    return widened, graph, ledger


def opening():
    return [event('won Jumpball', 'B', clock='20:00'),
            event('Layup', 'B', clock='00:03', result='missed', value=2)]


def shots(first='00:02', last='00:02'):
    return [event('Free Throw', 'B', clock=first, result='made', value=1, text='Shooter, freethrow 1of2 made'),
            event('Free Throw', 'B', clock=last, result='made', value=1, text='Shooter, freethrow 2of2 made')]


class LedgerEndpointTimeTests(unittest.TestCase):
    def check_counts(self, rows, expected):
        widened, graph, ledger = evaluate(rows)
        self.assertIsNotNone(graph)
        self.assertTrue(ledger['eligible'], ledger)
        self.assertEqual(graph['period_counts'], [expected])
        self.assertEqual(ledger['period_counts'], [expected])
        return widened

    def test_positive_made_fg_endpoint_keeps_unfinished_opponent_control(self):
        rows = opening() + shots() + [event('Layup', clock='00:01', result='made', value=2),
                                       event('Offensive Rebound', 'B', clock='00:00')]
        widened = self.check_counts(rows, (1, 2))
        basket = next(a for a in widened if a['kind']=='fg' and a['result']=='made')
        self.assertEqual((basket['time'], basket['endpoint_time']), (1200, 1199))

    def test_actual_horn_basket_does_not_create_silent_extra_control(self):
        self.check_counts(opening() + shots() + [event('Layup', clock='00:00', result='made', value=2),
                                                event('Offensive Rebound', 'B', clock='00:00')], (1, 1))

    def test_positive_ft_terminal_time_is_shared_by_graph_and_ledger(self):
        self.check_counts(opening() + shots('00:01', '00:01') +
                          [event('Offensive Rebound', 'B', clock='00:00')], (1, 1))

    def test_first_ft_before_horn_does_not_move_terminal_horn_ft_earlier(self):
        widened = self.check_counts(opening() + shots('00:01', '00:00') +
                                     [event('Offensive Rebound', 'B', clock='00:00')], (0, 1))
        trip = next(a for a in widened if a['kind']=='ft_trip')
        self.assertEqual(trip['endpoint_time'], 1200)

    def test_positive_live_turnover_endpoint_keeps_unfinished_control(self):
        self.check_counts(opening() + shots() +
                          [event('Turnover', clock='00:01', text='Player, turnover badpass'),
                           event('Offensive Rebound', 'B', clock='00:00')], (1, 2))


    def test_endpoint_timing_alternatives_cannot_be_selected_by_accounting(self):
        rows = opening() + shots() + [event('Layup', clock='00:01', result='made', value=2),
                                       event('Offensive Rebound', 'B', clock='00:00')]
        events = normalize(game(rows), lambda *a, **kw: None)
        actions = prepare(events, lambda *a, **kw: None, lambda *a: None)
        widened = ft_stoppage_windows(actions, lambda *a: None)
        basket = next(a for a in widened if a['kind']=='fg' and a['result']=='made')
        basket['endpoint_time_options'] = [1199, 1200]
        issues = []
        graph = solve(widened, ['A', 'B'], [1],
                      lambda code, ids=None, detail=None: issues.append((code, detail)), lambda *a: None)
        ledger = certify_counts(widened, events, ['A', 'B'], [1])
        self.assertIsNone(graph)
        self.assertEqual(issues[-1][0], 'ambiguous_possession_count')
        self.assertFalse(ledger['eligible'])
        self.assertEqual(ledger['reason'], 'ledger_count_ambiguity')


if __name__ == '__main__':
    unittest.main()
