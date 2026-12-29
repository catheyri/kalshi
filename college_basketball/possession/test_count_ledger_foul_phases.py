import unittest
from copy import deepcopy
from unittest.mock import patch

from reconstruct import normalize
from ordering import prepare, solve
from count_ledger import certify_counts, _unmodeled_made_basket_foul_phases
from control_repairs import repair_actions
from additional_control import ordinary_award_evidence
from test_reconstruct import event, game


def prepared(rows):
    events = normalize(game(rows), lambda *a, **kw: None)
    actions = prepare(events, lambda *a, **kw: None, lambda *a: None)
    actions, _ = repair_actions(actions, events, lambda *a, **kw: None, lambda *a: None)
    actions = ordinary_award_evidence(actions, events, lambda *a, **kw: None, lambda *a: None)
    return actions, events


class MadeBasketFoulPhaseTests(unittest.TestCase):
    def test_same_scorer_nonshooting_descriptions_are_not_proved_endpoints(self):
        for description in ['personal', 'personal nonshooting', 'personal looseball;']:
            aa, es = prepared([event('Layup', result='made', value=2, text='Scorer, 2pt layup made'),
                               event('Commits Foul', 'B', text=f'Defender, foul {description}'),
                               event('Draw Foul', text='Scorer, foulon')])
            result = certify_counts(aa, es, ['A', 'B'], [1])
            self.assertFalse(result['eligible'])
            self.assertEqual(result['reason'], 'unmodeled_made_basket_foul_phase')
            self.assertEqual(result['evidence'][0]['made_fg_event_id'], 1)

    def test_other_player_clock_shooting_and_special_fouls_do_not_match_guard(self):
        for player, clock, description in [('Teammate', '19:00', 'personal looseball;'),
                                            ('Scorer', '18:59', 'personal looseball;'),
                                            ('Scorer', '19:00', 'personal shooting;1freethrow;'),
                                            ('Scorer', '19:00', 'technical classa;2freethrow;')]:
            aa, es = prepared([event('Layup', result='made', value=2, text='Scorer, 2pt layup made'),
                               event('Commits Foul', 'B', clock=clock, text=f'Defender, foul {description}'),
                               event('Draw Foul', clock=clock, text=f'{player}, foulon')])
            self.assertFalse(_unmodeled_made_basket_foul_phases(aa, es))

    def test_grouped_and_one_and_existing_retention_alternatives_are_separate(self):
        aa, es = prepared([event('Layup', result='made', value=2, text='Scorer, 2pt layup made'),
                           event('Commits Foul', 'B', text='Defender, foul personal shooting;1freethrow;'),
                           event('Draw Foul', text='Scorer, foulon'),
                           event('Free Throw', result='made', value=1, text='Scorer, freethrow 1of1 made')])
        self.assertTrue(any(a['kind'] == 'and_one' for a in aa))
        self.assertFalse(_unmodeled_made_basket_foul_phases(aa, es))
        aa, es = prepared([event('Layup', result='made', value=2, text='Scorer, 2pt layup made'),
                           event('Commits Foul', 'B', text='Defender, foul personal looseball;'),
                           event('Draw Foul', text='Scorer, foulon')])
        next(a for a in aa if a['kind'] == 'fg')['retention_candidate'] = True
        self.assertFalse(_unmodeled_made_basket_foul_phases(aa, es))

    def test_multiple_fouls_drawn_players_and_baskets_do_not_hide_unmodeled_phases(self):
        aa, es = prepared([event('Layup', result='made', value=2, text='First, 2pt layup made'),
                           event('Commits Foul', 'B', text='Defender, foul personal'),
                           event('Draw Foul', text='First, foulon'),
                           event('Layup', result='made', value=2, text='Second, 2pt layup made'),
                           event('Commits Foul', 'B', text='Other, foul personal'),
                           event('Draw Foul', text='Teammate, foulon')])
        self.assertFalse(any(a.get('retention_candidate') for a in aa))
        result = certify_counts(aa, es, ['A', 'B'], [1])
        self.assertEqual(result['reason'], 'unmodeled_made_basket_foul_phase')
        self.assertEqual({e['made_fg_event_id'] for e in result['evidence']}, {1, 4})

    def test_33_33_accounting_agreement_does_not_rule_out_33_32_complete_path(self):
        rows = [event('won Jumpball', clock='20:00'),
                event('Layup', clock='19:50', result='made', value=2),
                event('Layup', 'B', clock='19:40', result='made', value=2, text='Scorer, 2pt layup made'),
                event('Commits Foul', clock='19:40', text='Defender, foul personal looseball;'),
                event('Draw Foul', 'B', clock='19:40', text='Scorer, foulon'),
                event('Layup', 'B', clock='19:20', result='made', value=2)]
        for i in range(60):
            remaining = 1140 - 10 * i
            rows.append(event('Layup', 'A' if i % 2 == 0 else 'B',
                              clock=f'{remaining//60:02d}:{remaining%60:02d}', result='made', value=2))
        rows += [event('Layup', clock='00:04', result='missed', value=2),
                 event('Defensive Rebound', 'B', clock='00:01'),
                 event('Layup', clock='00:00', result='missed', value=2, text='Player, 2pt layup fromturnover missed'),
                 event('Defensive Rebound', 'B', clock='00:00'),
                 event('Turnover', 'B', clock='00:00', text='Other, turnover badpass'),
                 event('Steal', clock='00:00')]
        aa, es = prepared(rows)
        with patch('count_ledger._unmodeled_made_basket_foul_phases', return_value=[]):
            unsafe = certify_counts(aa, es, ['A', 'B'], [1])
        self.assertTrue(unsafe['eligible'])
        self.assertEqual(unsafe['period_counts'], [(33, 33)])
        alternative = deepcopy(aa)
        next(a for a in alternative if a['id'] == 3)['retention_candidate'] = True
        complete = solve(alternative, ['A', 'B'], [1], lambda *a, **kw: None, lambda *a: None)
        self.assertIsNotNone(complete)
        self.assertEqual(complete['period_counts'], [(33, 32)])
        self.assertEqual(sorted(e['id'] for a in aa for e in a['events']),
                         sorted(e['id'] for a in alternative for e in a['events']))
        self.assertEqual(certify_counts(aa, es, ['A', 'B'], [1])['reason'],
                         'unmodeled_made_basket_foul_phase')


if __name__ == '__main__':
    unittest.main()
