import unittest

from test_reconstruct import event, game
from validate import check_game


def fixture():
    raw = game([event("Layup", result="made", value=2)])
    for row in raw:
        row["contest_id"] = "test"
        row["home_espn_team_id"], row["away_espn_team_id"] = "1", "2"
    boxes = []
    for side, tid, score in [("home", 1, 2), ("away", 2, 0)]:
        home = side == "home"
        boxes.append({"team_home_away": side, "team_id": tid, "team_score": score,
                      "team_display_name": "A" if home else "B", "field_goals_attempted": int(home),
                      "field_goals_made": int(home), "three_point_field_goals_attempted": 0,
                      "three_point_field_goals_made": 0, "free_throws_attempted": 0, "free_throws_made": 0,
                      "offensive_rebounds": 0, "total_turnovers": int(home), "assists": 0})
    return {"ncaa_pbp": raw, "ncaa_possessions": [], "ncaa_team_box": [], "espn_pbp": [],
            "espn_team_box": boxes, "espn_schedule": [{"status_type_completed": True, "status_period": 2,
                                                       "home_id": 1, "away_id": 2,
                                                       "home_score": 2, "away_score": 0}]}


class GateTests(unittest.TestCase):
    def test_clean_game_has_pace_and_complete_duration(self):
        _, quality = check_game(fixture())
        self.assertTrue(quality["eligible_for_pace"])
        self.assertIsNotNone(quality["pace_per_40"])
        self.assertEqual(quality["duration_coverage_seconds"], 2400)

    def test_score_mismatch_withholds_pace(self):
        tables = fixture()
        tables["espn_team_box"][0]["team_score"] = 3
        _, quality = check_game(tables)
        self.assertFalse(quality["eligible_for_pace"])
        self.assertIsNone(quality["pace_per_40"])
        self.assertIn("score_mismatch", quality["blockers"])

    def test_missing_period_metadata_and_boxes_fail_closed(self):
        tables = fixture()
        tables["espn_schedule"][0]["status_period"] = None
        self.assertIn("period_count_disagreement", check_game(tables)[1]["blockers"])
        tables["espn_team_box"] = []
        self.assertFalse(check_game(tables)[1]["eligible_for_pace"])

    def test_missing_missed_shot_not_hidden_by_correct_score(self):
        tables = fixture()
        tables["espn_team_box"][0]["field_goals_attempted"] = 2
        quality = check_game(tables)[1]
        self.assertFalse(quality["eligible_for_pace"])
        self.assertIn("box_stat_mismatch", quality["blockers"])

    def test_neutral_site_reversed_roles_match_by_team_id(self):
        tables = fixture()
        for box in tables["espn_team_box"]:
            box["team_home_away"] = "away" if box["team_id"] == 1 else "home"
        tables["espn_schedule"][0].update(home_id=2, away_id=1, home_score=0, away_score=2)
        quality = check_game(tables)[1]
        self.assertTrue(quality["eligible_for_pace"])
        self.assertTrue(quality["source_home_away_reversed"])
        self.assertTrue(quality["teams"]["home"]["score_match"])

    def test_unmapped_opponent_uses_only_unique_remaining_box(self):
        tables = fixture()
        for row in tables["ncaa_pbp"]:
            row["away_espn_team_id"] = None
        self.assertTrue(check_game(tables)[1]["eligible_for_pace"])
        for row in tables["ncaa_pbp"]:
            row["home_espn_team_id"] = None
        self.assertIn("unresolved_team_identity", check_game(tables)[1]["blockers"])


if __name__ == "__main__":
    unittest.main()
