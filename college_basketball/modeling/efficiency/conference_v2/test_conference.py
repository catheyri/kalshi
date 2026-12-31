"""Routing exactness and fresh-period acceptance behavior."""
from copy import deepcopy
from datetime import date
import unittest
import numpy as np

from routing import combine, correction_applies, predict, validate_bundle
from validation import decision


def bundle():
    baseline = {
        "season": 2027,
        "as_of_day": 20000,
        "config": {
            "family": "log",
            "lane": "combined",
            "half_life": None,
            "shrinkage": 8,
            "carryover": 0.5,
        },
        "baseline": 0.05,
        "context_coefficients": {
            "venue": 0.03,
            "neutral": 0.01,
            "conference": 0.02,
            "season_progress": 0.01,
        },
        "team_effects": {
            "A": {"offense": 0.1, "defense": -0.04},
            "B": {"offense": -0.02, "defense": 0.03},
        },
        "warning": "research",
    }
    fixed = deepcopy(baseline)
    fixed.update(version="efficiency_bias_v1", mode="paired_plus_nonconference")
    fixed["context_coefficients"].update(venue=0.015, nonconference_venue=0.05)
    fixed["team_effects"]["A"]["offense"] = 0.11
    return {
        "version": "efficiency_conference_v2",
        "baseline": baseline,
        "corrected": fixed,
    }


class RoutingTests(unittest.TestCase):
    def test_single_week_pilot_does_not_report_a_spurious_zero_width_interval(self):
        from run_snapshot import comparison

        games = [{"day": 1}, {"day": 2}]
        result = comparison(
            games,
            np.zeros(2),
            np.ones(2) * 2,
            np.ones(2),
            {"bootstrap": {"replicates": 100, "seed": 1}},
        )
        self.assertEqual(result["mae_change"]["estimate"], -1)
        self.assertIsNone(result["mae_change"]["low"])
        self.assertIsNone(result["mae_change"]["high"])

    def test_routes_only_known_nonneutral_conference_context(self):
        for c, n, expected in [
            (1, 0, True),
            (1, 1, False),
            (0, 0, False),
            (0, 1, False),
            (None, 0, False),
            (1, None, False),
        ]:
            self.assertEqual(
                correction_applies({"conference": c, "neutral": n}), expected
            )
        with self.assertRaises(ValueError):
            correction_applies({"conference": "False", "neutral": 0})

    def test_elsewhere_is_bitwise_unchanged_and_inputs_not_mutated(self):
        games = [
            {"game_id": str(i), "conference": c, "neutral": n}
            for i, (c, n) in enumerate([(1, 0), (0, 0), (1, 1)])
        ]
        base = np.array([[1.1, 1.0], [0.9, 1.2], [1.05, 1.06]])
        fixed = base + 0.05
        before = base.copy()
        hybrid, route = combine(games, base, fixed)
        np.testing.assert_array_equal(route, [True, False, False])
        np.testing.assert_array_equal(hybrid[~route], base[~route])
        np.testing.assert_array_equal(hybrid[route], fixed[route])
        np.testing.assert_array_equal(before, base)

    def test_rejects_duplicate_or_unaligned_forecasts(self):
        g = {"game_id": "1", "conference": 1, "neutral": 0}
        with self.assertRaises(ValueError):
            combine([g, g], np.ones((2, 2)), np.ones((2, 2)))
        with self.assertRaises(ValueError):
            combine([g], np.ones((1, 2)), np.ones((2, 2)))

    def test_interface_preserves_v0_numeric_predictions_elsewhere(self):
        from predict import predict as v0

        b = bundle()
        for c, n in [(False, False), (True, True), (False, True)]:
            args = dict(
                neutral=n, conference=c, season_progress=0.5, forecast_possessions=68
            )
            old = v0(b["baseline"], "A", "B", **args)
            r = predict(b, "A", "B", **args)
            for k, v in old.items():
                self.assertEqual(r[k], v)
            self.assertEqual(r["model_route"], "v0")

    def test_interface_uses_complete_correction_component(self):
        from predict_v1 import predict as corrected

        b = bundle()
        args = dict(
            neutral=False, conference=True, season_progress=0.5, forecast_possessions=68
        )
        expected = corrected(b["corrected"], "A", "B", **args)
        actual = predict(b, "A", "B", **args)
        for k in ["home_ppp", "away_ppp", "regulation_total", "regulation_home_margin"]:
            self.assertEqual(expected[k], actual[k])
        self.assertEqual(actual["model_route"], "conference_correction")

    def test_requires_matching_component_dates_and_identity(self):
        b = bundle()
        b["corrected"]["as_of_day"] += 1
        with self.assertRaises(ValueError):
            validate_bundle(b)
        b = bundle()
        del b["corrected"]["team_effects"]["B"]
        with self.assertRaises(ValueError):
            validate_bundle(b)

    def test_tiny_or_partial_period_cannot_promote_even_perfect_results(self):
        p = {
            "confirmation_end_utc": "2027-02-07",
            "minimum_corrected_games": 300,
            "minimum_corrected_weeks": 6,
        }
        games = [{"day": 20000 + i} for i in range(14)]
        route = [True] * 14
        r = decision(
            p,
            "2026-12-30",
            games,
            route,
            {"bias": 3, "mae": 12},
            {"bias": 0, "mae": 8},
            {"mae_change": {"high": -2}},
        )
        self.assertFalse(r["eligible_for_promotion"])
        self.assertEqual(r["status"], "pilot_insufficient_evidence")

    def test_complete_test_still_requires_bias_and_error_evidence(self):
        p = {
            "confirmation_end_utc": "2027-02-07",
            "minimum_corrected_games": 300,
            "minimum_corrected_weeks": 6,
        }
        games = [{"day": 20000 + i // 8} for i in range(400)]
        for bias, high, passed in [(0, -0.1, True), (4, -0.1, False), (0, 0.1, False)]:
            r = decision(
                p,
                "2027-02-07",
                games,
                [True] * 400,
                {"bias": 2, "mae": 12},
                {"bias": bias, "mae": 11},
                {"mae_change": {"high": high}},
            )
            self.assertEqual(r["eligible_for_promotion"], passed)


if __name__ == "__main__":
    unittest.main()
