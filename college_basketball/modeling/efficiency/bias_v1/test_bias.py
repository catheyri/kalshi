"""Tests of the structural fix, chronology and source adapter."""
from copy import deepcopy
from pathlib import Path
import sys, unittest
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from test_efficiency import game
from model import Config
from model_v1 import DebiasedEfficiency, reciprocal_pairs
from build_fresh import period_scores
from evaluate_fresh import paired_blocks
from predict_v1 import predict


class BiasTests(unittest.TestCase):
    def fixtures(self, season=2025):
        # Large ability difference, tiny venue effect; venue must not absorb it.
        h = 0.018
        strength = 0.35
        return [
            game(
                0,
                0,
                hp=70 * np.exp(strength + h),
                ap=70 * np.exp(-h),
                hn=70,
                an=70,
                season=season,
            ),
            game(
                1,
                7,
                home="B",
                away="A",
                hp=70 * np.exp(h),
                ap=70 * np.exp(strength - h),
                hn=70,
                an=70,
                season=season,
            ),
        ]

    def test_pairs_cancel_unequal_team_strength(self):
        self.assertAlmostEqual(reciprocal_pairs(self.fixtures())[0]["beta"], 0.018)

    def test_neutral_and_unpaired_games_supply_no_venue_evidence(self):
        g = self.fixtures()
        g[1]["neutral"] = 1
        self.assertEqual(reciprocal_pairs(g), [])
        self.assertEqual(reciprocal_pairs(self.fixtures()[:1]), [])

    def test_pairs_are_disjoint(self):
        g = self.fixtures()
        g += [{**g[0], "game_id": "2", "day": 9}]
        self.assertEqual(len(reciprocal_pairs(g)), 1)

    def test_pair_requires_both_results_and_observation_lag(self):
        e = DebiasedEfficiency(self.fixtures())
        self.assertEqual(e.venue_at(2025, 8)[1]["current_pairs"], 0)
        self.assertEqual(e.venue_at(2025, 9)[1]["current_pairs"], 1)

    def test_future_pair_results_cannot_leak(self):
        g = self.fixtures()
        c = deepcopy(g)
        c[1]["home_points"] = 200
        cfg = Config("log", "combined", None, 8, 0.5)
        a, b = DebiasedEfficiency(g), DebiasedEfficiency(c)
        np.testing.assert_allclose(a.fit_at(2025, 8, cfg), b.fit_at(2025, 8, cfg))

    def test_fixed_venue_is_independent_of_team_penalty(self):
        g = self.fixtures()
        g += [game(3, 10, hp=150, ap=40)]
        for penalty in [0.01, 8, 100]:
            e = DebiasedEfficiency(g)
            b = e.fit_at(2025, 13, Config("log", "combined", None, penalty, 0.5))
            self.assertAlmostEqual(b[e.venue_index], 0.018)

    def test_nonconference_term_does_not_enter_conference_or_neutral_games(self):
        g = [game(0, 0), game(1, 1), game(2, 2)]
        g[1]["conference"] = 1
        g[2]["neutral"] = 1
        e = DebiasedEfficiency(g)
        d = e.prepared(2025)
        np.testing.assert_array_equal(
            d["x"][:, -1].toarray().ravel(), [1, -1, 0, 0, 0, 0]
        )

    def test_previous_season_pairs_provide_cold_start(self):
        g = self.fixtures(2024) + [game(2, 365, season=2025)]
        e = DebiasedEfficiency(g)
        self.assertAlmostEqual(e.venue_at(2025, 365)[0], 0.018)
        self.assertEqual(
            e.venue_at(2025, 365)[1], {"previous_pairs": 1, "current_pairs": 0}
        )

    def test_overtime_period_scores_require_final_score_reconciliation(self):
        raw = "[{'value': 30}, {'value': 35}, {'value': 10}]"
        self.assertEqual(period_scores(raw, 3, 75), [30, 35, 10])
        self.assertIsNone(period_scores(raw, 2, 75))
        self.assertIsNone(period_scores(raw, 3, 77))

    def test_paired_bootstrap_preserves_known_bias_and_error_change(self):
        games = [game(i, i) for i in range(3)]
        truth = np.array([5.0, -4.0, 0.0])
        old = truth + 2.0
        new = truth + 0.5
        result = paired_blocks(games, truth, old, new, replicates=100)
        self.assertAlmostEqual(result["old_bias"]["estimate"], 2.0)
        self.assertAlmostEqual(result["new_bias"]["estimate"], 0.5)
        self.assertAlmostEqual(result["mae_change"]["high"], -1.5)
        self.assertAlmostEqual(result["absolute_bias_change"]["estimate"], -1.5)

    def test_exported_candidate_interface_matches_full_design_including_interaction(
        self,
    ):
        games = self.fixtures() + [game(2, 10, hp=130, ap=40)]
        exp = DebiasedEfficiency(games)
        cfg = Config("log", "combined", None, 8, 0.5)
        coef = exp.fit_at(2025, 13, cfg)
        artifact = exp.export(2025, 13, cfg)
        result = predict(
            artifact, "A", "B", neutral=False, conference=False, season_progress=0.5
        )
        expected = np.exp(exp.prepared(2025)["x"][:2] @ coef)
        np.testing.assert_allclose([result["home_ppp"], result["away_ppp"]], expected)
        self.assertIn("Not promoted", result["candidate_status"])


if __name__ == "__main__":
    unittest.main()
