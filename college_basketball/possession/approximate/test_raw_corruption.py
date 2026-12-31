import random
import sys
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from approximate.raw_corruption import corrupt_raw
from test_reconstruct import event, game


class RawCorruptionTests(unittest.TestCase):
    def sources(self):
        raw = game(
            [
                event(
                    "Layup", result="missed", value=2, text="Player, 2pt layup missed"
                ),
                event(
                    "Offensive Rebound", clock="18:59", text="Player, rebound offensive"
                ),
                event(
                    "Layup",
                    clock="18:50",
                    result="made",
                    value=2,
                    text="Player, 2pt layup made",
                ),
            ]
        )
        for r in raw:
            r.update(home_espn_team_id=1, away_espn_team_id=2)
        refs = [
            dict(
                period_number=1,
                team_id=1,
                clock_display_value="18:59",
                type_text="OffensiveRebound",
                text="Player Offensive Rebound.",
            )
        ]
        return raw, refs

    def test_removal_hits_both_raw_feeds_and_leaves_inputs(self):
        raw, refs = self.sources()
        before = deepcopy((raw, refs))
        result = corrupt_raw(raw, refs, "missing_rebound", random.Random(1))
        changed, other, forced, meta = result
        self.assertEqual((raw, refs), before)
        self.assertNotIn(2, [r["game_play_number"] for r in changed])
        self.assertEqual(other, [])
        self.assertEqual(len(changed), len(raw) - 1)
        self.assertEqual(forced, [])
        self.assertEqual(meta["removed_event_ids"], [2])

    def test_both_clocks_delayed_seven_seconds_once(self):
        raw, refs = self.sources()
        changed, other, _, _ = corrupt_raw(
            raw, refs, "delayed_rebound", random.Random(1)
        )
        self.assertEqual(changed[1]["clock"], "18:52")
        self.assertEqual(other[0]["clock_display_value"], "18:52")
        self.assertEqual(changed[1]["event_description"], raw[1]["event_description"])

    def test_unknown_ft_admin_removed_but_attempts_stay(self):
        raw = game(
            [
                event("Commits Foul", "B", text="Defender, foul personal 2freethrow;"),
                event("Draw Foul", text="Player, foulon"),
                event(
                    "Free Throw",
                    result="made",
                    value=1,
                    text="Player, freethrow 1of2 made",
                ),
                event(
                    "Free Throw",
                    result="missed",
                    value=1,
                    text="Player, freethrow 2of2 missed",
                ),
            ]
        )
        refs = [
            dict(
                period_number=1,
                team_id=2,
                clock_display_value="19:00",
                type_text="PersonalFoul",
                text="Foul on Defender.",
            )
        ]
        changed, other, forced, meta = corrupt_raw(
            raw, refs, "unknown_ft_role", random.Random(1)
        )
        self.assertEqual(other, [])
        self.assertEqual(meta["removed_event_ids"], [1, 2])
        self.assertEqual(
            [r for r in changed if r["event_type"] == "Free Throw"], raw[2:4]
        )
        self.assertEqual(forced[0]["event_ids"], [3, 4])

    def test_no_fake_case_when_not_enough_events(self):
        raw, refs = self.sources()
        self.assertIsNone(
            corrupt_raw(raw, refs, "three_missing_rebounds", random.Random(1))
        )


if __name__ == "__main__":
    unittest.main()
