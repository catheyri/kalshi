"""Integration invariants for routed means, curvature and past-only calibration."""
import unittest
from copy import deepcopy
from dependencies import np, efficiency, DebiasedEfficiency, variance
from core import route_efficiency, distribution_features, predict
from uncertainty import corrected_covariance
from combined_statistics import paired


def games():
    return [
        dict(
            game_id=f"{season}_{i}",
            season=season,
            day=start + 2 * i,
            home_id="A" if i % 2 == 0 else "B",
            away_id="B" if i % 2 == 0 else "A",
            home_points=75 + i,
            away_points=63 + i,
            home_possessions=70.0,
            away_possessions=69.0,
            eligible=True,
            weight=1.0,
            tier="strict",
            neutral=0.0,
            conference=float(i > 2),
            season_progress=i / 100,
        )
        for season, start in [(2024, 10), (2025, 200), (2026, 600)]
        for i in range(8)
    ]


def rows():
    return [
        dict(
            game_id=str(i),
            season=2025,
            day=200 + i,
            tier="strict",
            eff_eligible=True,
            score_eligible=True,
            target=70.0,
            points=[77.0, 70.0],
            own_poss=[70.0, 70.0],
            home_prior_games=i,
            away_prior_games=i,
            strength_mismatch=0.0,
            neutral=0.0,
            conference=1.0,
        )
        for i in range(8)
    ]


class CombinedTests(unittest.TestCase):
    def test_routing_keeps_v0_covariance_as_well_as_ppp_elsewhere(self):
        gs = [
            dict(game_id=str(i), conference=c, neutral=n)
            for i, (c, n) in enumerate([(1, 0), (0, 0), (1, 1)])
        ]
        a = np.ones((3, 2))
        b = a + 0.2
        ua = np.tile(np.array([[0.01, 0.002], [0.002, 0.02]]), (3, 1, 1))
        ub = ua * 2
        p, u, mask = route_efficiency(gs, a, b, ua, ub)
        np.testing.assert_array_equal(mask, [True, False, False])
        np.testing.assert_array_equal(p[~mask], a[~mask])
        np.testing.assert_array_equal(u[~mask], ua[~mask])
        np.testing.assert_array_equal(u[mask], ub[mask])
        np.testing.assert_array_equal(a, np.ones((3, 2)))

    def test_invalid_or_misaligned_covariance_rejected(self):
        g = [dict(game_id="1", conference=1, neutral=0)]
        for c in [
            np.ones((2, 2)),
            np.array([[[1, 2], [2, 1]]]),
            np.array([[[1, 1], [0, 1]]]),
        ]:
            with self.assertRaises(ValueError):
                route_efficiency(
                    g, np.ones((1, 2)), np.ones((1, 2)), np.eye(2)[None], c
                )

    def test_corrected_curvature_matches_dense_conditional_hessian(self):
        ex = DebiasedEfficiency(games())
        cfg = efficiency.Config("log", "combined", None, 8, 0.5)
        day = 212
        d = ex.prepared(2025)
        beta = ex.fit_at(2025, day, cfg)
        indices = np.flatnonzero(d["days"] == day)
        ppp, u = corrected_covariance(ex, 2025, day, cfg, beta, indices)
        free = np.arange(len(beta)) != ex.venue_index
        x = d["x"].toarray()
        w = ex.weights(d, cfg, day)
        _, pen = ex.prior(2025, cfg)
        information = w * d["n"] * np.exp(x @ beta) / 70
        h = x[:, free].T @ (information[:, None] * x[:, free]) + np.diag(pen[free])
        gradient = np.diag(ppp[0]) @ x[indices][:, free]
        expected = 0.02 * gradient @ np.linalg.inv(h) @ gradient.T
        np.testing.assert_allclose(u[0], expected, rtol=0, atol=1e-12)

    def test_future_results_and_unfinished_pairs_cannot_affect_corrected_covariance(
        self,
    ):
        source = games()
        changed = deepcopy(source)
        day = 209
        for g in changed:
            if g["day"] > day - 2:
                g.update(home_points=400, away_points=10, home_possessions=250.0)
        results = []
        cfg = efficiency.Config("log", "combined", None, 8, 0.5)
        for gs in [source, changed]:
            ex = DebiasedEfficiency(gs)
            d = ex.prepared(2025)
            b = ex.fit_at(2025, day, cfg)
            indices = np.flatnonzero(d["days"] == 210)
            results.append(corrected_covariance(ex, 2025, day, cfg, b, indices))
        for a, b in zip(results[0], results[1]):
            np.testing.assert_array_equal(a, b)

    def test_each_mean_model_uses_its_own_errors(self):
        gs = rows()
        u = np.tile(np.eye(2) * 0.003, (8, 1, 1))
        p = np.ones((8, 2))
        a = distribution_features(gs, np.full(8, 70.0), p, u)
        b = distribution_features(gs, np.full(8, 67.0), p + 0.1, u)
        self.assertGreater(
            np.max(abs(a["global_total_cov"][4] - b["global_total_cov"][4])), 0
        )
        np.testing.assert_array_equal(
            a["global_total_cov"][:2], b["global_total_cov"][:2]
        )

    def test_future_outcomes_and_rating_covariances_do_not_enter_calibration(self):
        gs = rows()
        u = np.tile(np.eye(2) * 0.003, (8, 1, 1))
        p = np.ones((8, 2))
        pace = np.full(8, 70.0)
        a = distribution_features(gs, pace, p, u)
        changed = deepcopy(gs)
        changed[2].update(points=[200.0, 10.0], target=100.0)
        uu = u.copy()
        uu[2] *= 5
        b = distribution_features(changed, pace, p, uu)
        for key in ["global_total_cov", "global_rating_past", "global_prior_fraction"]:
            np.testing.assert_array_equal(a[key][:4], b[key][:4])
        self.assertGreater(
            np.max(abs(a["global_total_cov"][4] - b["global_total_cov"][4])), 0
        )

    def test_unavailable_counts_keep_predictions_but_not_calibration(self):
        gs = rows()
        gs[0].update(
            eff_eligible=False, tier="unavailable", target=None, own_poss=[None, None]
        )
        f = distribution_features(
            gs, np.full(8, 70.0), np.ones((8, 2)), np.tile(np.eye(2) * 0.003, (8, 1, 1))
        )
        self.assertEqual(f["joint_training_games"][2], 0)
        self.assertEqual(predict(f, True)[0].shape, (8, 2))

    def test_uncertainty_leaves_means_unchanged_and_decomposition_adds_up(self):
        gs = rows()
        p = np.tile([1.1, 1.02], (8, 1))
        pace = np.linspace(65, 72, 8)
        f = distribution_features(gs, pace, p, np.tile(np.eye(2) * 0.003, (8, 1, 1)))
        for selected in [False, True]:
            m, c, d = predict(f, selected)
            np.testing.assert_array_equal(m, pace[:, None] * p)
            np.testing.assert_allclose(
                c,
                d["score_background_linear"]
                + d["score_rating_linear"]
                + d["score_product_quadratic"],
                atol=1e-12,
            )
            self.assertTrue((np.linalg.eigvalsh(c) > 0).all())

    def test_equal_current_and_historical_rating_uncertainty_cancels(self):
        gs = rows()
        u = np.tile(np.eye(2) * 0.001, (8, 1, 1))
        f = distribution_features(gs, np.full(8, 70.0), np.ones((8, 2)), u)
        a = predict(f, False)[1]
        b = predict(f, True)[1]
        np.testing.assert_allclose(a, b, rtol=0, atol=1e-10)

    def test_simulator_matches_combined_covariance(self):
        f = distribution_features(
            rows(),
            np.full(8, 70.0),
            np.ones((8, 2)),
            np.tile(np.eye(2) * 0.003, (8, 1, 1)),
        )
        mean, cov, _ = predict(f, True)
        draws = variance.sample_scores(mean[-1], cov[-1], 150000, 12)
        np.testing.assert_allclose(draws.mean(axis=0), mean[-1], atol=0.15, rtol=0)
        np.testing.assert_allclose(np.cov(draws.T), cov[-1], atol=1.5, rtol=0)

    def test_single_week_intervals_are_unavailable(self):
        result = paired(
            [{"day": 8}, {"day": 9}], np.array([2.0, 4.0]), np.array([1.0, 2.0])
        )
        self.assertEqual(result["difference"], 1.5)
        self.assertIsNone(result["high"])

    def test_calibration_rejects_duplicate_or_unordered_games(self):
        for gs in [rows()[::-1], rows()[:-1] + [rows()[0]]]:
            with self.assertRaises(ValueError):
                distribution_features(
                    gs,
                    np.full(8, 70.0),
                    np.ones((8, 2)),
                    np.tile(np.eye(2) * 0.003, (8, 1, 1)),
                )


if __name__ == "__main__":
    unittest.main()
