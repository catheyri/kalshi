import json, sys, unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_reconstruct import event, game
from approximate.preparation import prepare_game
from approximate.solver import recover
from approximate.pipeline import label_game
from approximate.evaluate import corrupt
import random


def sample():
    return game(
        [
            event("Layup", result="missed", value=2),
            event("Offensive Rebound", clock="18:59"),
            event("Layup", clock="18:50", result="made", value=2),
            event("Layup", "B", clock="18:30", result="made", value=2),
            event("Layup", clock="18:00", result="made", value=2),
        ]
    )


class EstimateTests(unittest.TestCase):
    def test_clean_source_and_score_conservation(self):
        raw = sample()
        before = deepcopy(raw)
        p = prepare_game(raw)
        copy = deepcopy(p)
        r = recover(p)
        self.assertTrue(r["available"])
        self.assertEqual(r["minimum_repairs"], 0)
        self.assertEqual(r["counts"], {"A": 3, "B": 2})
        self.assertEqual(raw, before)
        self.assertEqual(p, copy)
        self.assertEqual(r["scoring"], r["allocated_scoring"])
        self.assertEqual(
            sorted(e for s in r["segments"] for e in s["event_ids"]),
            list(range(1, len(raw) + 1)),
        )

    def test_missing_oreb_keeps_other_possessions_and_resumes(self):
        p = prepare_game(sample())
        clean = recover(p)
        bad, change = corrupt(p, "missing_rebound", random.Random(3))
        r = recover(bad)
        self.assertEqual(r["counts"], clean["counts"])
        self.assertEqual(r["minimum_repairs"], 1)
        self.assertTrue(r["assumptions"])
        self.assertTrue(any(not s["local_control_consistent"] for s in r["segments"]))
        self.assertTrue(r["segments"][-2]["local_control_consistent"])
        self.assertEqual(r["scoring"], clean["scoring"])
        self.assertFalse(
            any(s["eligible_for_possession_features"] for s in r["segments"])
        )

    def test_missing_opponent_turnover_is_explicit_latent_boundary(self):
        p = prepare_game(
            game(
                [
                    event("Layup", result="made", value=2),
                    event("Layup", clock="18:30", result="made", value=2),
                ]
            )
        )
        r = recover(p)
        self.assertTrue(r["available"])
        self.assertEqual(r["minimum_repairs"], 1)
        self.assertTrue(
            any(a.get("unobserved_boundary_team") == "B" for a in r["assumptions"])
        )
        self.assertEqual(r["counts"], {"A": 3, "B": 2})
        self.assertEqual(len(p["events"]), 3)

    def test_horn_alternatives_are_retained(self):
        p = prepare_game(game([event("Layup", clock="00:01", result="made", value=2)]))
        a = next(a for a in p["actions"] if a["kind"] == "fg")
        a["endpoint_time_options"] = [1199, 1200]
        r = recover(p)
        self.assertEqual(r["periods"][0]["candidate_counts"], [[1, 0], [1, 1]])
        self.assertEqual(r["pace_support"], [1, 1.5])
        self.assertEqual(r["minimum_repairs"], 0)
        self.assertFalse(r["candidate_range_is_error_bound"])
        self.assertTrue(any(not s["local_control_consistent"] for s in r["segments"]))

    def test_no_silent_search_pruning(self):
        p = prepare_game(
            game(
                [event("Turnover", team="A" if i % 2 == 0 else "B") for i in range(13)]
            )
        )
        r = recover(p)
        self.assertFalse(r["available"])
        self.assertIn("search_limit", r["reason"])

    def test_repair_budget(self):
        events = [
            event("Layup", clock=f"{19-i}:00", result="made", value=2) for i in range(7)
        ]
        self.assertFalse(
            recover(prepare_game(game(events)), max_repairs=2)["available"]
        )

    def test_duplicate_and_unknown_source_fail(self):
        p = prepare_game(sample())
        p["events"].append(deepcopy(p["events"][0]))
        self.assertEqual(recover(p)["reason"], "duplicate_event_id")
        p = prepare_game(game([event("Unrecognized")]))
        self.assertEqual(recover(p)["reason"], "structural_source_problem")

    def test_unconsumed_scoring_action_fails(self):
        p = prepare_game(sample())
        p["actions"] = [a for a in p["actions"] if a["kind"] != "fg"]
        self.assertEqual(recover(p)["reason"], "unconsumed_scoring_event")

    def test_clock_corruption_is_seven_seconds_once(self):
        p = prepare_game(sample())
        q, meta = corrupt(p, "delayed_rebound", random.Random(1))
        eid = meta["event_ids"][0]
        before = next(e["time"] for e in p["events"] if e["id"] == eid)
        after = next(e["time"] for e in q["events"] if e["id"] == eid)
        self.assertEqual(after - before, 7)
        self.assertEqual(next(a["time"] for a in q["actions"] if a["id"] == eid), after)

    def test_strict_labels_never_replaced(self):
        artifact = {
            "quality": {
                "eligible_for_pace": True,
                "pace_per_40": 72.5,
                "blockers": [],
                "ordering_status": "count_certified",
            },
            "reconstruction": {
                "counts": {"A": 72, "B": 73},
                "period_count_proof": [[35, 36], [37, 37]],
            },
        }
        copy = deepcopy(artifact)
        label, detail = label_game([], [], artifact)
        self.assertEqual(artifact, copy)
        self.assertEqual(label["pace_per_40"], 72.5)
        self.assertEqual(label["tier"], "strict")
        self.assertIsNone(detail)
        self.assertEqual(label["reliability_weight"], 1)

    def test_core_mismatch_is_not_guessed(self):
        artifact = {
            "quality": {
                "eligible_for_pace": False,
                "pace_per_40": None,
                "blockers": ["box_stat_mismatch"],
            },
            "reconstruction": {},
        }
        label, detail = label_game([], [], artifact)
        self.assertFalse(label["usable_for_pace"])
        self.assertIsNone(label["pace_per_40"])
        self.assertIsNone(detail)

    def test_estimate_has_weight_interval_and_retains_strict_failure(self):
        raw = game(
            sample()[:-1]
            + [
                event(
                    "Layup",
                    "B" if i % 2 == 0 else "A",
                    clock=f"{17-i}:00",
                    result="made",
                    value=2,
                )
                for i in range(12)
            ]
        )
        p = prepare_game(raw)
        p, _ = corrupt(p, "missing_rebound", random.Random(1))
        truth = recover(prepare_game(raw))
        q = {
            "eligible_for_pace": False,
            "pace_per_40": None,
            "blockers": ["no_consistent_event_order"],
            "teams": {
                s: {"score_match": True, "box_stat_errors": {}, "box_estimate": v}
                for s, v in zip(["home", "away"], truth["counts"].values())
            },
        }
        artifact = {
            "quality": q,
            "reconstruction": {"scoring": truth["scoring"], "game_minutes": 40},
        }
        with patch("approximate.pipeline.prepare_game", return_value=p):
            label, detail = label_game(raw, [], artifact, uncertainty_floor=1.5)
        self.assertEqual(label["tier"], "estimated")
        self.assertFalse(label["strict_eligible"])
        self.assertEqual(label["strict_blockers"], ["no_consistent_event_order"])
        self.assertLess(label["reliability_weight"], 1)
        self.assertGreater(label["reliability_weight"], 0)
        self.assertLessEqual(label["pace_interval"][0], truth["pace_per_40"])
        self.assertGreaterEqual(label["pace_interval"][1], truth["pace_per_40"])
        self.assertFalse(label["interval_is_calibrated_probability"])


if __name__ == "__main__":
    unittest.main()
