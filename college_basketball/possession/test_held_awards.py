import unittest
from copy import deepcopy

from held_awards import cross_source_held_awards


def ncaa(**kwargs):
    return {'espn_game_id': '100', 'game_play_number': 20, 'period': 1, 'clock': '09:00',
            'home': 'A State', 'away': 'B', 'home_espn_team_id': 1, 'away_espn_team_id': 2,
            'event_team': 'B', 'event_type': 'Jumpball (held ball)',
            'event_description': 'Team, jumpball heldball', **kwargs}


def espn(**kwargs):
    return {'game_id': 100, 'game_play_number': 21, 'id': '100001', 'period_number': 1,
            'clock_display_value': '9:00', 'team_id': 1, 'type_id': 615, 'type_text': 'Jumpball',
            'text': 'Jump Ball won by A State', 'home_team_id': 1, 'away_team_id': 2,
            'home_team_name': 'A State', 'away_team_name': 'B', **kwargs}


class HeldAwardTests(unittest.TestCase):
    def test_exact_clock_explicit_winner_preserves_original_event(self):
        rows = [ncaa()]
        original = deepcopy(rows)
        fixed, repairs = cross_source_held_awards(rows, [espn()])
        self.assertEqual(rows, original)
        self.assertIsNot(rows[0], fixed[0])
        self.assertEqual(fixed[0]['_held_awarded_team'], 'A State')
        self.assertEqual(fixed[0]['event_team'], 'B')
        self.assertEqual(fixed[0]['clock'], '09:00')
        self.assertEqual(repairs[0]['event_ids'], [20])
        self.assertEqual(repairs[0]['detail']['espn_play_id'], '100001')
        self.assertTrue(repairs[0]['detail']['source_event_team_differs'])

    def test_explicit_opposing_loser_is_compatible(self):
        loser = espn(id='100002', team_id=2, text='Jump Ball lost by B')
        self.assertEqual(len(cross_source_held_awards([ncaa()], [espn(), loser])[1]), 1)

    def test_no_clock_tolerance_or_period_game_inference(self):
        for kwargs in [{'clock_display_value': '9:01'}, {'period_number': 2}, {'game_id': 101},
                       {'clock_display_value': '9:00.1'}]:
            self.assertFalse(cross_source_held_awards([ncaa()], [espn(**kwargs)])[1])

    def test_equal_fractional_clocks_are_exact(self):
        self.assertEqual(len(cross_source_held_awards([ncaa(clock='00:09.50')],
                                                    [espn(clock_display_value='0:09.5')])[1]), 1)

    def test_ambiguous_or_conflicting_winner_events_are_rejected(self):
        for extra in [espn(), espn(id='100002', team_id=2, text='Jump Ball won by B'),
                      espn(id='100002', text='Jump Ball lost by A State'),
                      espn(id='100002', text='Jump Ball')]:
            self.assertFalse(cross_source_held_awards([ncaa()], [espn(), extra])[1])
        self.assertFalse(cross_source_held_awards([ncaa(), ncaa(game_play_number=22)], [espn()])[1])

    def test_winner_text_and_identity_must_agree(self):
        for kwargs in [{'team_id': 2}, {'text': 'Jump Ball won by B'}, {'team_id': 3},
                       {'away_team_id': 3}, {'home_team_name': 'Unrelated'}, {'id': None},
                       {'text': 'Possession A State'}, {'type_id': 598, 'type_text': 'Turnover'}]:
            self.assertFalse(cross_source_held_awards([ncaa()], [espn(**kwargs)])[1])

    def test_source_home_away_orientation_can_differ(self):
        ref = espn(home_team_id=2, home_team_name='B', away_team_id=1, away_team_name='A State')
        fixed, repairs = cross_source_held_awards([ncaa()], [ref])
        self.assertEqual(fixed[0]['_held_awarded_team'], 'A State')
        self.assertEqual(len(repairs), 1)

    def test_provider_possession_labels_cannot_supply_or_change_award(self):
        row = ncaa(poss_team='B', poss_num=25)
        ref = espn(offense_team_id=2, possession_number=42)
        fixed, _ = cross_source_held_awards([row], [ref])
        self.assertEqual(fixed[0]['_held_awarded_team'], 'A State')
        self.assertFalse(cross_source_held_awards([row], [espn(text='Jump Ball', offense_team_id=1)])[1])

    def test_nonheld_and_inconsistent_source_identity_stay_unchanged(self):
        self.assertFalse(cross_source_held_awards([ncaa(event_description='Player, jumpball won')], [espn()])[1])
        self.assertFalse(cross_source_held_awards([ncaa(), ncaa(game_play_number=22, clock='08:00', home='Other')], [espn()])[1])
        self.assertFalse(cross_source_held_awards([ncaa(_held_awarded_team='B')], [espn()])[1])


if __name__ == '__main__':
    unittest.main()
