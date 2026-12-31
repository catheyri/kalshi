"""Guard against false passes and misleading zeroes in the validation audit."""

import unittest

from validate_sample import elapsed, event_stats, points, stream_checks, strict_sum


class ValidationTests(unittest.TestCase):
    def test_made_free_throw_does_not_need_made_shot_flag(self):
        event = {"event_result": "made", "shot_value": 1, "is_made_shot": False}
        self.assertEqual(points(event, "ncaa"), 1)

    def test_missed_shot_value_does_not_count_as_points(self):
        self.assertEqual(points({"scoring_play": False, "score_value": 3}, "espn"), 0)

    def test_invalid_scoring_value_is_not_inferred_from_scoreboard(self):
        self.assertEqual(points({"scoring_play": True, "score_value": 0}, "espn"), 0)
        self.assertIsNone(points({"scoring_play": True, "score_value": None}, "espn"))

    def test_missing_or_empty_sum_is_not_a_clean_zero(self):
        self.assertIsNone(strict_sum([]))
        self.assertIsNone(strict_sum([2, None]))
        self.assertEqual(strict_sum([0, 0]), 0)

    def test_missing_shot_values_make_three_point_counts_unavailable(self):
        event = {"is_field_goal": True, "shot_value": None, "scoring_play": True,
                 "is_free_throw": False, "is_turnover": False}
        stats = event_stats([event], "espn")
        self.assertEqual(stats["fgm"], 1)
        self.assertIsNone(stats["tpa"])
        self.assertIsNone(stats["tpm"])

    def test_clock_period_boundaries_and_overtime(self):
        self.assertEqual(elapsed(1, "20:00"), 0)
        self.assertEqual(elapsed(2, "20:00"), 1200)
        self.assertEqual(elapsed(3, "05:00"), 2400)
        self.assertEqual(elapsed(4, "00:00"), 3000)
        self.assertIsNone(elapsed(1, "20:01"))
        self.assertIsNone(elapsed(1, "01:60"))
        self.assertIsNone(elapsed(3, "20:00"))
        self.assertIsNone(elapsed(1, None))

    def test_balanced_final_score_still_flags_split_free_throw_trip(self):
        base = {"period": 2, "event_team": "A", "poss_team": "A", "home": "A", "away": "B",
                "away_running_score": 0, "is_free_throw": True, "is_field_goal": False,
                "event_result": "made", "shot_value": 1, "ft_trip_id": 7, "event_description": "Free throw"}
        events = [dict(base, game_play_number=1, poss_num=11, clock="03:49", home_running_score=1),
                  dict(base, game_play_number=2, poss_num=12, clock="03:44", home_running_score=2)]
        checks = stream_checks(events, "ncaa")
        self.assertEqual(checks["score_change_vs_event_mismatches"], [])
        self.assertEqual(len(checks["split_free_throw_trips"]), 1)

    def test_event_score_disagreement_survives_correct_final_score(self):
        event = {"period_number": 1, "clock_display_value": "19:00", "game_play_number": 1, "id": 1,
                 "team_id": 10, "home_team_id": 10, "away_team_id": 20, "possession_number": 1,
                 "offense_team_id": 10, "home_score": 2, "away_score": 0, "scoring_play": True,
                 "score_value": 3, "shot_value": 3, "is_field_goal": True, "text": "Made three"}
        checks = stream_checks([event], "espn")
        self.assertEqual(checks["score_change_vs_event_mismatches"][0]["score_change_home_away"], [2, 0])
        self.assertEqual(checks["score_change_vs_event_mismatches"][0]["event_points_home_away"], [3, 0])


if __name__ == "__main__":
    unittest.main()
