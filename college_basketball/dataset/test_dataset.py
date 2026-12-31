import unittest

from prepare import period_scores
from worker import canonicalize_lineups, identity_check
import worker


class AdapterTests(unittest.TestCase):
    def test_source_home_away_reversal_uses_ids(self):
        result = {
            "teams": [
                {"team_id": "20", "side": "home"},
                {"team_id": "10", "side": "away"},
            ],
            "stints": [{"team_id": "20", "side": "home"}],
            "joint_stints": [{"home_player_ids": ["B"], "away_player_ids": ["A"]}],
        }
        fixed = canonicalize_lineups(result, {"home_id": 10, "away_id": 20})
        self.assertTrue(fixed["source_home_away_reversed"])
        self.assertEqual(fixed["stints"][0]["side"], "away")
        self.assertEqual(fixed["joint_stints"][0]["home_player_ids"], ["A"])

    def test_missing_player_boxes_do_not_disqualify_pace(self):
        self.assertEqual(
            identity_check({"player_boxes": []}, {"home_id": 10, "away_id": 20}), []
        )

    def test_player_identity_conflict_is_lineup_specific(self):
        issues = identity_check(
            {
                "player_boxes": [
                    {"athlete_id": 1, "team_id": 10},
                    {"athlete_id": 1, "team_id": 20},
                ]
            },
            {"home_id": 10, "away_id": 20},
        )
        self.assertEqual(
            issues, [{"code": "duplicate_player_box_identity", "scope": "lineups"}]
        )

    def test_period_points_must_reconcile(self):
        text = "[{'value': 30.0} {'value': 35.0} {'value': 10.0}]"
        self.assertEqual(period_scores(text, 3, 75), [30, 35, 10])
        self.assertIsNone(period_scores(text, 2, 75))
        self.assertIsNone(period_scores(text, 3, 74))

    def test_missing_native_player_id_is_not_a_shared_person(self):
        previous = worker.CHECK
        seen = []

        def fake_check(raw, boxes, schedule, refs):
            seen.extend(boxes)
            return {"teams": [], "stints": [], "joint_stints": []}

        worker.CHECK = fake_check
        try:
            tables = {
                "ncaa_pbp": [],
                "espn_pbp": [],
                "player_boxes": [
                    {"athlete_id": 1, "team_id": 10},
                    {"athlete_id": 2, "team_id": 20},
                    {"athlete_id": None, "team_id": 20},
                    {"athlete_id": None, "team_id": 20},
                ],
            }
            result = worker.lineup_result(tables, {"home_id": 10, "away_id": 20})
            self.assertEqual(len(seen), 2)
            self.assertEqual(len(result["unresolved_player_box_rows"]), 2)
            self.assertEqual(result["identity_issues"][0]["scope"], "reference_only")
        finally:
            worker.CHECK = previous


if __name__ == "__main__":
    unittest.main()
