"""Behavioral tests for exposure, schedule adjustment and chronological isolation."""
from copy import deepcopy
from datetime import datetime, timezone
import unittest

import numpy as np
from scipy.sparse import csr_matrix

from data import assemble
from combine_pace import combine, score_metrics
from evaluate import baselines
from model import Config, EfficiencyExperiment, solve
from predict import predict


def game(
    i,
    day,
    home="A",
    away="B",
    hp=70.0,
    ap=65.0,
    hn=70.0,
    an=69.0,
    season=2025,
    tier="strict",
):
    return {
        "game_id": str(i),
        "day": day,
        "season": season,
        "home_id": home,
        "away_id": away,
        "home_name": home,
        "away_name": away,
        "home_points": hp,
        "away_points": ap,
        "home_possessions": hn,
        "away_possessions": an,
        "eligible": True,
        "tier": tier,
        "weight": 1.0 if tier == "strict" else 0.35,
        "neutral": 0.0,
        "conference": 0.0,
        "season_progress": 0.5,
    }


class ModelTests(unittest.TestCase):
    def test_exposure_scaling_and_offset(self):
        # A twice-as-long observation has twice the exposure, not twice the PPP.
        x = csr_matrix(np.ones((3, 1)))
        n = np.array([50.0, 70.0, 100.0])
        y = 1.2 * n
        for family in ["additive", "log"]:
            prior = np.array([1.2 if family == "additive" else np.log(1.2)])
            a = solve(x, y, n, np.ones(3), prior, np.ones(1), family)
            b = solve(x, 2 * y, 2 * n, np.full(3, 0.5), prior, np.ones(1), family)
            np.testing.assert_allclose(a, prior, atol=1e-9)
            np.testing.assert_allclose(a, b, atol=1e-9)

    def test_joint_opponent_adjustment_on_uneven_schedule(self):
        off = {"A": 0.10, "B": -0.03, "C": -0.07, "D": 0.0}
        defense = {"A": 0.03, "B": 0.05, "C": -0.10, "D": 0.02}
        for family in ["additive", "log"]:
            games = []
            for a in off:
                for b in off:
                    if a == b:
                        continue
                    repeats = 10 if (a, b) == ("A", "C") else 2
                    for _ in range(repeats):
                        rate = (
                            lambda t, o: 1.05 + off[t] + defense[o]
                            if family == "additive"
                            else 1.05 * np.exp(off[t] + defense[o])
                        )
                        games.append(
                            game(
                                len(games),
                                len(games),
                                a,
                                b,
                                70 * rate(a, b),
                                70 * rate(b, a),
                                70,
                                70,
                            )
                        )
            exp = EfficiencyExperiment(games, context_penalty=1e7)
            cfg = Config(family, "strict", None, 0.001, 0.0)
            coef = exp.end_fit(2025, cfg)
            a, b = exp.index["A"], exp.index["B"]
            self.assertAlmostEqual(coef[1 + a] - coef[1 + b], 0.13, delta=0.001)
            # The defense ordering is recovered independently of opponent offense.
            n = len(exp.teams)
            self.assertLess(coef[1 + n + exp.index["C"]], coef[1 + n + exp.index["B"]])

    def test_small_samples_shrink_toward_prior(self):
        x = csr_matrix(np.ones((2, 1)))
        for family in ["additive", "log"]:
            prior = np.array([1.0 if family == "additive" else 0.0])
            low = solve(
                x,
                np.full(2, 100.0),
                np.full(2, 70.0),
                np.ones(2),
                prior,
                np.array([1.0]),
                family,
            )
            high = solve(
                x,
                np.full(2, 100.0),
                np.full(2, 70.0),
                np.ones(2),
                prior,
                np.array([30.0]),
                family,
            )
            self.assertLess(abs(high[0] - prior[0]), abs(low[0] - prior[0]))

    def test_same_day_prior_day_and_future_results_cannot_leak(self):
        games = [
            game(0, 0),
            game(1, 8),
            game(2, 9),
            game(3, 10),
            game(4, 10),
            game(5, 11),
        ]
        changed = deepcopy(games)
        for g in changed:
            if g["day"] >= 9:
                g["home_points"] = 200.0
                g["away_points"] = 10.0
                g["home_possessions"] = 99.0
        for family in ["additive", "log"]:
            cfg = Config(family, "combined", 60, 2, 0.5)
            e1, e2 = EfficiencyExperiment(games), EfficiencyExperiment(changed)
            np.testing.assert_allclose(
                e1.fit_at(2025, 10, cfg), e2.fit_at(2025, 10, cfg), atol=1e-12
            )
            p, _ = e1.replay(2025, cfg)
            d = e1.prepared(2025)
            for gi in [3, 4]:
                eta = d["x"][2 * gi : 2 * gi + 2] @ e1.fit_at(2025, 10, cfg)
                expected = np.exp(eta) if family == "log" else eta
                np.testing.assert_allclose(p[gi], expected, atol=1e-8)

    def test_training_lanes_preserve_estimates_with_smaller_weight(self):
        games = [game(0, 0), game(1, 1, hp=150.0, tier="estimated")]
        e = EfficiencyExperiment(games)
        d = e.prepared(2025)
        strict = Config("additive", "strict", None, 2, 0)
        combined = Config("additive", "combined", None, 2, 0)
        np.testing.assert_array_equal(e.weights(d, strict), [1, 1, 0, 0])
        np.testing.assert_allclose(e.weights(d, combined), [1, 1, 0.35, 0.35])
        self.assertFalse(
            np.allclose(e.fit_at(2025, 4, strict), e.fit_at(2025, 4, combined))
        )

    def test_carryover_only_shrinks_team_effects(self):
        games = [game(0, 0, hp=90, season=2024), game(1, 300, season=2025)]
        for family in ["additive", "log"]:
            e = EfficiencyExperiment(games)
            cfg = Config(family, "strict", 60, 2, 0.5)
            end = e.end_fit(2024, cfg)
            prior, _ = e.prior(2025, cfg)
            self.assertEqual(prior[0], end[0])
            np.testing.assert_allclose(prior[1:5], 0.5 * end[1:5])
            np.testing.assert_array_equal(prior[5:], end[5:])

    def test_unavailable_games_still_receive_forecasts(self):
        games = [game(0, 0), game(1, 4)]
        games[1].update(eligible=False, home_points=None, home_possessions=None)
        p, _ = EfficiencyExperiment(games).replay(
            2025, Config("log", "combined", None, 2, 0)
        )
        self.assertTrue(np.isfinite(p).all())

    def test_baselines_obey_same_information_cutoff(self):
        games = [game(0, 0), game(1, 1), game(2, 2), game(3, 3)]
        changed = deepcopy(games)
        for g in changed[1:]:
            g["home_points"] = 150
        for key, a in baselines(games, games).items():
            b = baselines(changed, changed)[key]
            np.testing.assert_allclose(a[:3], b[:3])

    def test_predict_neutral_symmetry_and_historical_guard(self):
        e = EfficiencyExperiment([game(0, 0), game(1, 4, "B", "A")])
        for family in ["additive", "log"]:
            artifact = e.export(2025, 7, Config(family, "combined", None, 2, 0))
            a = predict(
                artifact,
                "A",
                "B",
                neutral=True,
                conference=False,
                season_progress=0.5,
                forecast_possessions=70,
            )
            b = predict(
                artifact,
                "B",
                "A",
                neutral=True,
                conference=False,
                season_progress=0.5,
                forecast_possessions=70,
            )
            self.assertAlmostEqual(a["home_ppp"], b["away_ppp"])
            self.assertAlmostEqual(a["regulation_total"], b["regulation_total"])
            self.assertAlmostEqual(
                a["regulation_home_margin"], -b["regulation_home_margin"]
            )
            unknown = predict(
                artifact,
                "NEW",
                "B",
                neutral=False,
                conference=False,
                season_progress=0.5,
            )
            self.assertEqual(unknown["unknown_teams"], ["NEW"])
            with self.assertRaises(ValueError):
                predict(
                    artifact,
                    "A",
                    "B",
                    neutral=False,
                    conference=False,
                    season_progress=0.5,
                    as_of_day=1,
                )


def raw_fixture():
    g = {
        "game_id": "1",
        "season": 2025,
        "start_time_utc": datetime(2025, 1, 1, tzinfo=timezone.utc),
        "start_time_valid": True,
        "home_team_id": "A",
        "away_team_id": "B",
        "home_team_name": "A",
        "away_team_name": "B",
        "home_conference_id": 1,
        "away_conference_id": 1,
        "neutral_site": False,
        "pace_tier": "strict",
        "reliability_weight": 1.0,
        "overtime": True,
        "special_foul_game": False,
        "lineup_has_reliable_stretches": False,
        "usable_for_pace": True,
        "home_regulation_score": 70,
        "away_regulation_score": 70,
        "regulation_pace": 69.5,
    }
    teams, periods = [], []
    for side, t, o, n in [("home", "A", "B", 35), ("away", "B", "A", 34.5)]:
        teams.append(
            {
                "game_id": "1",
                "team_id": t,
                "opponent_team_id": o,
                "season": 2025,
                "side": side,
                "regulation_points": 70,
                "box_identity_verified": True,
                "box_score_matches_schedule": True,
            }
        )
        for p in [1, 2, 3]:
            periods.append(
                {
                    "game_id": "1",
                    "team_id": t,
                    "season": 2025,
                    "side": side,
                    "period": p,
                    "points": 35 if p < 3 else 15,
                    "possessions": n if p < 3 else 10,
                    "count_eligible": True,
                    "period_points_reconcile_to_final": True,
                }
            )
    return [g], teams, periods


class DataTests(unittest.TestCase):
    def test_regulation_only_own_exposure_and_no_lineup_exclusion(self):
        result = assemble(*raw_fixture())[0]
        self.assertTrue(result["eligible"])
        self.assertEqual(result["home_points"], 70)
        self.assertEqual(result["home_possessions"], 70)
        self.assertEqual(result["away_possessions"], 69)
        self.assertFalse(result["lineup_has_reliable_stretches"])

    def test_identity_and_duplicate_checks(self):
        games, teams, periods = raw_fixture()
        with self.assertRaises(ValueError):
            assemble(games, teams + teams[:1], periods)
        with self.assertRaises(ValueError):
            assemble(games, teams, periods + periods[:1])
        teams[0]["opponent_team_id"] = "wrong"
        with self.assertRaises(ValueError):
            assemble(games, teams, periods)

    def test_bad_period_scores_and_missing_exposure_are_retained_as_unusable(self):
        games, teams, periods = raw_fixture()
        periods[0]["period_points_reconcile_to_final"] = False
        periods[1]["possessions"] = None
        result = assemble(games, teams, periods)[0]
        self.assertFalse(result["eligible"])
        self.assertIn("home_regulation_score", result["reasons"])
        self.assertIn("home_regulation_exposure", result["reasons"])


class IntegrationTests(unittest.TestCase):
    def test_joins_forecast_pace_not_observed_exposure(self):
        g = game(0, 1, hn=80, an=78)
        pace = [
            {
                "game_id": "0",
                "home_id": "A",
                "away_id": "B",
                "day": 1,
                "season": 2025,
                "model": "locked",
                "prediction": 65.0,
                "target": 79.0,
            }
        ]
        result = combine([g], pace, np.array([[1.1, 1.0]]), "locked")
        np.testing.assert_allclose(result, [[71.5, 65.0]])
        metrics = score_metrics(np.array([[70.0, 67.0]]), result)
        self.assertAlmostEqual(metrics["regulation_total"]["mae"], 0.5)
        self.assertAlmostEqual(metrics["regulation_home_margin"]["mae"], 3.5)
        pace[0]["home_id"] = "wrong"
        with self.assertRaises(ValueError):
            combine([g], pace, np.array([[1.1, 1.0]]), "locked")

    def test_rejects_duplicate_or_missing_pace_forecasts(self):
        g = game(0, 1)
        pace = [
            {
                "game_id": "0",
                "home_id": "A",
                "away_id": "B",
                "day": 1,
                "season": 2025,
                "model": "locked",
                "prediction": 65.0,
                "target": 69.5,
            }
        ]
        with self.assertRaises(ValueError):
            combine([g], pace * 2, np.ones((1, 2)), "locked")
        with self.assertRaises(ValueError):
            combine([g], [], np.ones((1, 2)), "locked")


if __name__ == "__main__":
    unittest.main()
