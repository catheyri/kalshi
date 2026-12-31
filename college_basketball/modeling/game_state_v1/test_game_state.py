import unittest
import numpy as np
from build_states import clock, espn_events, cum
from state_analysis import features
from simulator import weighted_crps, Continuation, summary, simulate_halftime


class StateTests(unittest.TestCase):
    def test_clock_validation(self):
        self.assertEqual(clock("0:00.3"), 0.3)
        self.assertIsNone(clock("1:60"))
        self.assertIsNone(clock("21:00"))

    def test_zero_value_explicit_text_repair(self):
        base = dict(
            id=1,
            period_number=2,
            clock_display_value="1:00",
            team_id=10,
            scoring_play=True,
            score_value=0,
            text="Jane made Three Point Jumper.",
        )
        e, b = espn_events([base], 10, 20)
        self.assertFalse(b)
        self.assertEqual(int(e[0][2][0, 0]), 3)
        base["text"] = "Jane made Hook Shot."
        e, b = espn_events([base], 10, 20)
        self.assertEqual(int(e[0][2][0, 0]), 2)

    def test_no_guess_without_description(self):
        e, b = espn_events(
            [
                dict(
                    id=1,
                    period_number=2,
                    clock_display_value="1:00",
                    team_id=10,
                    scoring_play=True,
                    score_value=0,
                    text=None,
                )
            ],
            10,
            20,
        )
        self.assertFalse(e)
        self.assertEqual(b, [("invalid_espn_scoring_actor", 2)])

    def test_atomic_clock_group_order_invariance(self):
        e = [
            (2, 1100, np.array([[1], [0]]), 1),
            (2, 1100, np.array([[0], [2]]), 2),
            (2, 1101, np.array([[3], [0]]), 3),
        ]
        np.testing.assert_array_equal(
            cum(e, 2, 1100, 1), cum(list(reversed(e)), 2, 1100, 1)
        )
        np.testing.assert_array_equal(cum(e, 2, 1100, 1), [[1], [2]])

    def test_future_outcomes_never_features(self):
        g = dict(
            remaining=60,
            home_score=70,
            away_score=65,
            home_observed_fouls=8,
            away_observed_fouls=7,
            home_observed_fta=8,
            away_observed_fta=5,
        )
        x = features(g, 70, [1.1, 1.0], 34)
        g.update(
            home_final_reg=999,
            away_final_reg=1,
            home_remaining_fta=999,
            away_remaining_points=999,
            is_intentional_foul=True,
        )
        self.assertEqual(x, features(g, 70, [1.1, 1.0], 34))

    def test_score_state_changes_features(self):
        g = dict(
            remaining=60,
            home_score=70,
            away_score=65,
            home_observed_fouls=8,
            away_observed_fouls=7,
            home_observed_fta=8,
            away_observed_fta=5,
        )
        x = features(g, 70, [1.1, 1], 34)
        g["away_score"] = 40
        self.assertNotEqual(x, features(g, 70, [1.1, 1], 34))

    def test_weighted_crps_exact(self):
        self.assertAlmostEqual(
            weighted_crps(np.array([0, 2]), np.array([0.5, 0.5]), 1), 0.5
        )
        self.assertAlmostEqual(weighted_crps(np.array([2]), np.array([1.0]), 3), 1)

    def test_remaining_state_required(self):
        obj = Continuation.__new__(Continuation)
        obj.latest_training_day = 1
        with self.assertRaisesRegex(ValueError, "Pending"):
            obj.simulate(dict(period=2, clock_group_complete=False))
        with self.assertRaisesRegex(ValueError, "Pending"):
            obj.simulate(
                dict(period=2, clock_group_complete=True, pending_free_throws=2)
            )

    def test_no_future_donors(self):
        obj = Continuation.__new__(Continuation)
        obj.latest_training_day = 10
        with self.assertRaisesRegex(ValueError, "earlier"):
            obj.simulate(dict(period=2, clock_group_complete=True, asof_day=10))

    def test_zero_variance_summary(self):
        r = summary(np.array([[70, 65]] * 10))
        self.assertEqual(r["home_win_probability"], 1)
        self.assertEqual(r["home_margin"]["skew"], 0)

    def test_bad_halftime_exposure_rejected(self):
        with self.assertRaises(ValueError):
            simulate_halftime(70, [1, 1], [35, 30], [0, 34])


if __name__ == "__main__":
    unittest.main()
