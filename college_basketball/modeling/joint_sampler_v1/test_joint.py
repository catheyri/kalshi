import unittest
from models import *
from evaluate import categorical, binary


class JointTests(unittest.TestCase):
    def test_copula_independence_and_boundaries(self):
        u = np.array([0, 0.01, 0.2, 0.8, 1.0])[:, None]
        v = np.array([0, 0.1, 0.5, 1.0])[None, :]
        np.testing.assert_allclose(gaussian_copula(u, v, 0), u * v, atol=1e-14)
        for rho in [-0.7, 0.7]:
            c = gaussian_copula(u, v, rho)
            np.testing.assert_allclose(c[0], 0)
            np.testing.assert_allclose(c[-1], v[0])
            np.testing.assert_allclose(c[:, -1], u[:, 0])

    def test_copula_against_independent_numerical_integration(self):
        from scipy.integrate import quad

        for rho in [-0.9, -0.4, 0.4, 0.9]:
            for a, b in [(-3, -2), (-1, 1), (0, 0), (2, 1)]:
                exact = quad(
                    lambda x: stats.norm.pdf(x)
                    * stats.norm.cdf((b - rho * x) / np.sqrt(1 - rho * rho)),
                    -np.inf,
                    a,
                    epsabs=1e-11,
                )[0]
                got = gaussian_copula(stats.norm.cdf(a), stats.norm.cdf(b), rho)
                self.assertAlmostEqual(float(got), exact, places=9)

    def test_empirical_cdf_preserves_pairs_and_ties(self):
        b = np.array([[-2, 2], [-1, 1], [0, 0], [1, -1], [2, -2]], float)
        cuts = np.array([[1, -1, 0, 0], [0.5, -0.5, 1, -2.0]])
        m, c = empirical_cdf(b, cuts)
        for i in range(4):
            self.assertAlmostEqual(m[0, i], np.mean(b[:, 0] <= cuts[0, i]))
            for j in range(4):
                self.assertAlmostEqual(
                    c[i, j], np.mean((b[:, 0] <= cuts[0, i]) & (b[:, 1] <= cuts[1, j]))
                )

    def test_joint_cells_are_coherent(self):
        cuts = np.array([[-1, 1], [-1, 1]])
        m = stats.norm.cdf(cuts)
        cdf = gaussian_copula(m[0, :, None], m[1, None, :], 0.35)
        p = rectangle_cells(m, cdf, [0, 1], [0, 1]).reshape(3, 3)
        self.assertTrue(np.all(p >= 0))
        self.assertAlmostEqual(p.sum(), 1.0)
        np.testing.assert_allclose(
            p.sum(axis=1), [m[0, 0], m[0, 1] - m[0, 0], 1 - m[0, 1]]
        )
        np.testing.assert_allclose(
            p.sum(axis=0), [m[1, 0], m[1, 1] - m[1, 0], 1 - m[1, 1]]
        )

    def test_empirical_controls_have_identical_marginals(self):
        b = np.random.default_rng(6).normal(size=(300, 2))
        b[:, 1] += 0.3 * b[:, 0]
        d = distributions(
            b, np.array([[-2.0, 0, 2], [-2.0, 0, 2]]), 0.1, frozen_families()
        )
        for name in ["empirical_gaussian", "empirical_independent"]:
            np.testing.assert_array_equal(d[name][0], d["empirical_95"][0])

    def test_raw_donor_cells_are_integer_counts(self):
        bank = np.random.default_rng(23).normal(size=(5708, 2))
        cuts = np.array([[-3.0, 3.0], [-3.0, 3.0]])
        m, c = empirical_cdf(bank, cuts)
        counts = np.rint(rectangle_cells(m, c, [0, 1], [0, 1]) * len(bank)).astype(int)
        actual = np.zeros(9, int)
        for row in bank:
            a = np.searchsorted(cuts[0], row[0], side="left")
            b = np.searchsorted(cuts[1], row[1], side="left")
            actual[3 * a + b] += 1
        np.testing.assert_array_equal(counts, actual)

    def test_multicategory_scores_and_zero_detection(self):
        p = np.array([[[0.2, 0.3, 0.5], [0.0, 0.5, 0.5]]])
        y = np.array([[2, 0]])
        score, py = categorical(p, y)
        np.testing.assert_allclose(score["brier"], [[0.38, 1.5]])
        self.assertEqual(py[0, 1], 0)
        self.assertAlmostEqual(score["log_loss"][0, 1], -np.log(1e-12))

    def test_binary_bool_scores(self):
        r = binary(np.array([0.2, 0.8]), np.array([False, True]))
        np.testing.assert_allclose(r["brier"], [0.04, 0.04])


if __name__ == "__main__":
    unittest.main()
