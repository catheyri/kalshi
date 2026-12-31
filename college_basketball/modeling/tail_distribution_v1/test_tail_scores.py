import unittest
from audit import (
    np,
    stats,
    halfpoint,
    binary_scores,
    interval_mass,
    censored_score,
    WeeklyBootstrap,
    lock,
)


class TailScoresTests(unittest.TestCase):
    def test_boolean_outcomes_and_perfect_forecasts(self):
        scores = binary_scores(np.array([0.2, 0.8]), np.array([False, True]))
        np.testing.assert_allclose(scores["brier"], [0.04, 0.04])
        np.testing.assert_allclose(scores["log_loss"], [-np.log(0.8)] * 2)

    def test_proper_binary_scores_penalize_inflated_tails(self):
        # Exact expectation under a true 1% event rate.
        for name in ["brier", "log_loss"]:
            expected = []
            for probability in [0.01, 0.03]:
                a = binary_scores(np.array([probability] * 2), np.array([0.0, 1.0]))[
                    name
                ]
                expected.append(0.99 * a[0] + 0.01 * a[1])
            self.assertLess(expected[0], expected[1])

    def test_halfpoints_exclude_integer_pushes(self):
        y = np.arange(-10, 11)
        b = halfpoint(y + 0.2)
        self.assertTrue(np.all(np.abs(b - np.round(b)) == 0.5))
        self.assertTrue(np.all(y < b))

    def test_far_upper_tail_mass_stays_positive(self):
        d = stats.norm()
        self.assertEqual(float(d.cdf(10.5) - d.cdf(9.5)), 0.0)
        self.assertGreater(float(interval_mass(d, np.array(9.5), np.array(10.5))), 0.0)

    def test_censoring_partition_has_unit_probability(self):
        d = stats.norm()
        y = np.arange(-20, 21, dtype=float)
        lo, hi = -1.5, 1.5
        mass = np.exp(-censored_score(d, y, np.zeros(len(y)), np.ones(len(y)), lo, hi))
        total = mass[(y < lo) | (y > hi)].sum() + mass[y == 0][0]
        self.assertAlmostEqual(float(total), 1.0)
        self.assertAlmostEqual(float(mass[y == -2][0]), float(mass[y == 2][0]))

    def test_weekly_bootstrap_pairing(self):
        boot = WeeklyBootstrap(np.arange(100))
        a = boot.summary(np.full(100, 0.125))
        np.testing.assert_allclose([a["mean"]] + a["ci95"], [0.125] * 3)

    def test_frozen_protocol_sources(self):
        p = lock()
        self.assertEqual(p["primary"], [0.05, 0.01])


if __name__ == "__main__":
    unittest.main()
