"""Independent checks of the state model, delayed observations and static limit."""
import os
os.environ['OPENBLAS_NUM_THREADS'] = '1'
import copy
import unittest

import numpy as np

try:
    from .drift import DriftConfig, DriftExperiment
except ImportError:
    from drift import DriftConfig, DriftExperiment
from pace import Config, PaceExperiment


def game(i, day, target, season=2025, home=1, away=2, tier='strict', weight=1.):
    return {'game_id': str(i), 'season': season, 'day': day, 'target': target,
            'home_id': home, 'away_id': away, 'tier': tier, 'reliability_weight': weight,
            'conference': float(i % 2), 'neutral': 0., 'season_progress': i / 20,
            'strength_mismatch': .3, 'rotation_change': 0., 'rotation_missing': 1.}


class DriftTests(unittest.TestCase):
    def test_zero_drift_equals_flat_ridge_with_context_and_priors(self):
        games = [game(0, 1, 75, 2024), game(1, 5, 68, 2024, home=2, away=3)]
        games += [game(2, 366, 80), game(3, 370, 65, home=2, away=3, tier='estimated', weight=.2),
                  game(4, 374, 70, home=1, away=3), game(5, 378, None, home=3, away=4)]
        for variant in ['team', 'calendar', 'rotation']:
            for lane in ['strict', 'combined']:
                cfg = DriftConfig(0, 5, .5, variant, lane)
                actual, _, _, state = DriftExperiment(games).replay(2025, cfg, finish_day=380)
                ref = PaceExperiment(games)
                expected, _ = ref.replay(2025, cfg.static_config())
                np.testing.assert_allclose(actual, expected, atol=1e-9)
                np.testing.assert_allclose(state['mean'][:state['nstatic']],
                                           ref.fit_at(2025, 380, cfg.static_config()), atol=1e-9)
                np.testing.assert_array_equal(state['mean'][state['nstatic']:], 0)

    def test_filter_matches_independent_gaussian_batch_posterior(self):
        games = [game(0, 1, 75), game(1, 4, 65, home=2, away=3, tier='estimated', weight=.25),
                 game(2, 4, 73, home=1, away=4), game(3, 9, 70, home=3, away=4),
                 game(4, 15, 69, home=1, away=3)]
        cfg = DriftConfig(1.5, 5, .5)
        model = DriftExperiment(games)
        pred, records, _, _ = model.replay(2025, cfg, details=True)
        data, _, _, start, _ = model.initialize(2025, cfg)
        prior, penalty = model.static.prior(2025, cfg.static_config())
        static_cov = np.diag(cfg.observation_std**2 / penalty)
        memberships = [{g['home_id'], g['away_id']} for g in games]
        q = cfg.monthly_std**2 / 30
        def kernel(i, j):
            return (data['x'][i] @ static_cov @ data['x'][j]
                    + q * (min(games[i]['day'], games[j]['day']) - start)
                    * len(memberships[i] & memberships[j]))
        for i, g in enumerate(games):
            past = [j for j, old in enumerate(games) if old['day'] <= g['day'] - 2]
            expected = data['x'][i] @ prior
            variance = kernel(i, i)
            if past:
                cov = np.array([[kernel(j, k) for k in past] for j in past])
                cov += np.diag([cfg.observation_std**2 / games[j]['reliability_weight'] for j in past])
                cross = np.array([kernel(i, j) for j in past])
                error = np.array([games[j]['target'] - data['x'][j] @ prior for j in past])
                expected += cross @ np.linalg.solve(cov, error)
                variance -= cross @ np.linalg.solve(cov, cross)
            self.assertAlmostEqual(pred[i], expected, places=9)
            self.assertAlmostEqual(records[i]['conditional_mean_std']**2, variance, places=8)

    def test_no_overnight_same_day_or_future_leakage(self):
        games = [game(0, 1, 80), game(1, 2, 65), game(2, 2, 66, home=3, away=4), game(3, 3, 70)]
        cfg = DriftConfig(1, 5, .5)
        original = DriftExperiment(games).replay(2025, cfg)[0]
        changed = copy.deepcopy(games)
        changed[0]['target'] = 110
        changed[-1]['target'] = -100
        updated = DriftExperiment(changed).replay(2025, cfg)[0]
        np.testing.assert_allclose(original[:3], updated[:3])
        self.assertNotAlmostEqual(original[-1], updated[-1])

    def test_future_season_cannot_affect_validation(self):
        games = [game(0, 1, 72, 2024), game(1, 366, 70), game(2, 370, 75), game(3, 730, 60, 2026)]
        cfg = DriftConfig(.5, 5, .5)
        before = DriftExperiment(games).replay(2025, cfg)[0]
        games[-1]['target'] = 1000
        np.testing.assert_allclose(before, DriftExperiment(games).replay(2025, cfg)[0])

    def test_same_date_update_is_order_invariant(self):
        games = [game(0, 1, 80), game(1, 1, 60, home=2, away=3), game(2, 4, 70, home=1, away=3)]
        cfg = DriftConfig(1, 5, .5)
        a = DriftExperiment(games).replay(2025, cfg)[0][-1]
        games[0]['game_id'], games[1]['game_id'] = games[1]['game_id'], games[0]['game_id']
        b = DriftExperiment(games).replay(2025, cfg)[0][-1]
        self.assertAlmostEqual(a, b, places=10)

    def test_calendar_and_baseline_have_no_process_noise(self):
        model = DriftExperiment([game(0, 1, 70)])
        cfg = DriftConfig(1, 5, .5)
        _, _, cov, _, nstatic = model.initialize(2025, cfg)
        original = cov.copy()
        model.advance(cov, 30, nstatic, cfg)
        np.testing.assert_array_equal(cov[:nstatic, :nstatic], original[:nstatic, :nstatic])
        np.testing.assert_allclose(np.diag(cov)[nstatic:], 1.)

    def test_unobserved_gap_changes_uncertainty_not_mean(self):
        games = [game(0, 1, 80), game(1, 4, None), game(2, 34, None)]
        cfg = DriftConfig(1, 5, .5, 'team')
        pred, detail, _, _ = DriftExperiment(games).replay(2025, cfg, details=True)
        self.assertAlmostEqual(pred[1], pred[2])
        self.assertAlmostEqual(detail[2]['conditional_mean_std']**2 - detail[1]['conditional_mean_std']**2, 2.)

    def test_drift_moves_after_persistent_change(self):
        games = [game(i, 1 + i*4, 70 if i < 12 else 80, home=1, away=2) for i in range(24)]
        games.append(game(24, 100, 80))
        static = DriftExperiment(games).replay(2025, DriftConfig(0, 5, 0, 'team'))[0][-1]
        dynamic, records, _, _ = DriftExperiment(games).replay(2025, DriftConfig(2, 5, 0, 'team'), details=True)
        self.assertGreater(dynamic[-1], static)
        self.assertGreater(records[-1]['home_drift'], 0)

    def test_estimated_and_missing_targets_obey_training_lane(self):
        games = [game(0, 1, 100, tier='estimated', weight=.1), game(1, 4, None), game(2, 8, 70)]
        strict = DriftExperiment(games).replay(2025, DriftConfig(1, 5, 0, 'team', 'strict'))[0]
        combined = DriftExperiment(games).replay(2025, DriftConfig(1, 5, 0, 'team', 'combined'))[0]
        np.testing.assert_allclose(strict, 70)
        self.assertGreater(combined[-1], strict[-1])


if __name__ == '__main__':
    unittest.main()
