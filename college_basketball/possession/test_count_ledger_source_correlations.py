import unittest

from count_ledger import (certify_counts, _local_accounting_options,
                          _unmodeled_ordinary_award_phases, _replay_rebound_conflicts)
from ordering import prepare
from reconstruct import normalize
from test_reconstruct import event, game


def prepared(rows):
    events = normalize(game(rows), lambda *a, **kw: None)
    actions = prepare(events, lambda *a, **kw: None, lambda *a: None)
    return [a for a in actions if a['period'] == 1], events


class LedgerSourceCorrelationTests(unittest.TestCase):
    def test_two_ordinary_awards_cannot_silently_choose_neutral_incoming_foul(self):
        actions, events = prepared([
            event('Layup', clock='19:10', result='made', value=2),
            event('Commits Foul', 'B', text='Other, foul personal oneandone;'),
            event('Draw Foul', text='Player, foulon'),
            event('Free Throw', result='made', value=1, text='Player, freethrow 1of2 made'),
            event('Free Throw', result='missed', value=1, text='Player, freethrow 2of2 missed'),
            event('Commits Foul', text='Player, foul personal shooting;2freethrow;'),
            event('Draw Foul', 'B', text='Other, foulon'),
            event('Free Throw', 'B', result='missed', value=1, text='Other, freethrow 1of2 missed'),
            event('Free Throw', 'B', result='made', value=1, text='Other, freethrow 2of2 made'),
            event('Layup', clock='18:40', result='made', value=2),
        ])
        evidence = _unmodeled_ordinary_award_phases(actions, events)
        self.assertEqual([e['foul_event_id'] for e in evidence], [2])
        result = certify_counts(actions, events, ['A', 'B'], [1])
        self.assertFalse(result['eligible'])
        self.assertEqual(result['reason'], 'unmodeled_ordinary_foul_award_phase')
        for action in actions:
            if action['kind'] == 'foul':
                action['observed_foul_award'] = True
        self.assertEqual(_unmodeled_ordinary_award_phases(actions, events), [])

    def test_later_turnover_does_not_erase_prior_ft_award(self):
        actions, events = prepared([
            event('Layup', clock='19:30', result='made', value=2),
            event('Commits Foul', 'B', text='Other, foul personal shooting;2freethrow;'),
            event('Draw Foul', text='Player, foulon'),
            event('Free Throw', result='made', value=1, text='Player, freethrow 1of2 made'),
            event('Free Throw', result='missed', value=1, text='Player, freethrow 2of2 missed'),
            event('Defensive Rebound', 'B'),
            event('Turnover', 'B', clock='18:47', text='Other, turnover offensive'),
        ])
        self.assertEqual([e['foul_event_id'] for e in _unmodeled_ordinary_award_phases(actions, events)], [2])

    def test_ordinary_defensive_foul_does_not_trigger_incoming_owner_guard(self):
        actions, events = prepared([
            event('Layup', 'B', clock='19:30', result='made', value=2),
            event('Commits Foul', 'B', text='Other, foul personal shooting;2freethrow;'),
            event('Draw Foul', text='Player, foulon'),
            event('Free Throw', result='made', value=1, text='Player, freethrow 1of2 made'),
            event('Free Throw', result='made', value=1, text='Player, freethrow 2of2 made'),
        ])
        self.assertEqual(_unmodeled_ordinary_award_phases(actions, events), [])

    def test_prior_observed_award_is_not_dropped_from_incoming_control(self):
        actions, events = prepared([
            event('Layup', clock='19:30', result='made', value=2),
            event('Commits Foul', 'B', clock='19:10', text='Other, foul personal'),
            event('Draw Foul', clock='19:10', text='Player, foulon'),
            event('Commits Foul', 'B', text='Other, foul personal shooting;2freethrow;'),
            event('Draw Foul', text='Player, foulon'),
            event('Free Throw', result='made', value=1, text='Player, freethrow 1of2 made'),
            event('Free Throw', result='made', value=1, text='Player, freethrow 2of2 made'),
        ])
        next(a for a in actions if a['id'] == 2)['observed_foul_award'] = True
        self.assertEqual(_unmodeled_ordinary_award_phases(actions, events), [])

    def test_unique_recorded_transfer_and_tagged_matched_trip_already_count_award(self):
        actions, events = prepared([
            event('Layup', clock='19:30', result='made', value=2),
            event('Turnover', 'B', text='Other, turnover lostball'),
            event('Steal', text='Player, steal'),
            event('Commits Foul', 'B', text='Other, foul personal shooting;2freethrow;'),
            event('Draw Foul', text='Player, foulon'),
            event('Free Throw', result='made', value=1, text='Player, freethrow 1of2 fromturnover; made'),
            event('Free Throw', result='made', value=1, text='Player, freethrow 2of2 fromturnover; made'),
        ])
        trip = next(a for a in actions if a['kind'] == 'ft_trip')
        trip['must_follow_ids'] = [4]
        self.assertEqual(_unmodeled_ordinary_award_phases(actions, events), [])
        trip['must_follow_ids'] = []
        self.assertEqual([e['foul_event_id'] for e in _unmodeled_ordinary_award_phases(actions, events)], [4])

    def test_recorded_transfer_without_positive_trip_origin_does_not_select_foul_phase(self):
        actions, events = prepared([
            event('Layup', clock='19:30', result='made', value=2),
            event('Turnover', 'B', text='Other, turnover lostball'),
            event('Steal', text='Player, steal'),
            event('Commits Foul', 'B', text='Other, foul personal shooting;2freethrow;'),
            event('Draw Foul', text='Player, foulon'),
            event('Free Throw', result='made', value=1, text='Player, freethrow 1of2 made'),
            event('Free Throw', result='made', value=1, text='Player, freethrow 2of2 made'),
        ])
        next(a for a in actions if a['kind'] == 'ft_trip')['must_follow_ids'] = [4]
        self.assertEqual([e['foul_event_id'] for e in _unmodeled_ordinary_award_phases(actions, events)], [4])

    def test_delayed_live_rebound_prevents_second_resolution_of_final_ft_miss(self):
        actions, events = prepared([
            event('Free Throw', result='made', value=1, text='Player, freethrow 1of2 made'),
            event('Free Throw', result='missed', value=1, text='Player, freethrow 2of2 missed'),
            event('Deadball Rebound', clock='18:59', text='Team, rebound offensivedeadball'),
            event('Defensive Rebound', 'B', clock='18:55'),
        ])
        options = _local_accounting_options(actions, ['A', 'B'], events)
        self.assertEqual(options, [((0, 0), (0, 0), [])])

    def test_new_attempt_between_deadball_and_rebound_preserves_valid_retention(self):
        actions, events = prepared([
            event('Layup', result='missed', value=2),
            event('Deadball Rebound', clock='18:59', text='Team, rebound offensivedeadball'),
            event('Layup', clock='18:45', result='missed', value=2),
            event('Defensive Rebound', 'B', clock='18:42'),
        ])
        options = _local_accounting_options(actions, ['A', 'B'], events)
        self.assertTrue(any(da == (-1, 0) and evidence[0]['miss_action_id'] == 1
                            for da, de, evidence in options if evidence))

    def test_unique_new_same_clock_miss_rebound_pair_does_not_reuse_old_miss(self):
        actions, events = prepared([
            event('Layup', result='missed', value=2),
            event('Deadball Rebound', clock='18:59', text='Team, rebound offensivedeadball'),
            event('Layup', clock='18:45', result='missed', value=2),
            event('Defensive Rebound', 'B', clock='18:45'),
        ])
        options = _local_accounting_options(actions, ['A', 'B'], events)
        self.assertTrue(any(da == (-1, 0) and evidence[0]['miss_action_id'] == 1
                            for da, de, evidence in options if evidence))

    def test_accepted_out_of_bounds_challenge_cannot_certify_stale_team_rebound(self):
        actions, events = prepared([
            event('Layup', result='missed', value=2),
            event('Challenge (Out of Bounds)', clock='18:58', text='Team, headcoachchallenge outofbounds accepted;'),
            event('Defensive Rebound', 'B', clock='18:58', text='Team, rebound defensive team;'),
            event('Layup', clock='18:40', result='made', value=2),
        ])
        self.assertEqual(_replay_rebound_conflicts(actions, events),
                         [{'challenge_event_id': 2, 'rebound_event_ids': [3]}])
        result = certify_counts(actions, events, ['A', 'B'], [1])
        self.assertFalse(result['eligible'])
        self.assertEqual(result['reason'], 'replay_rebound_control_requires_graph')

    def test_rejected_review_does_not_claim_changed_rebound_control(self):
        actions, events = prepared([
            event('Layup', result='missed', value=2),
            event('Challenge (Out of Bounds)', clock='18:58', text='Team, headcoachchallenge outofbounds rejected;'),
            event('Defensive Rebound', 'B', clock='18:58', text='Team, rebound defensive team;'),
        ])
        self.assertEqual(_replay_rebound_conflicts(actions, events), [])


if __name__ == '__main__':
    unittest.main()
