"""Joint Gaussian filter for static season coefficients and team random walks.

Calendar/baseline coefficients have zero process variance. Observation age never
discounts their likelihood. A zero-drift model is exactly the original flat ridge
model, including its prior, quality weights, and conservative availability lag.
"""
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
import sys

import numpy as np
from scipy.linalg import cho_factor, cho_solve, solve_triangular

PARENT = Path(__file__).resolve().parents[1]
if str(PARENT) not in sys.path:
    sys.path.insert(0, str(PARENT))
from pace import Config, FEATURES, OBSERVATION_LAG_DAYS, PaceExperiment


@dataclass(frozen=True)
class DriftConfig:
    monthly_std: float
    shrinkage: float
    carryover: float
    variant: str = 'rotation'
    lane: str = 'combined'
    observation_std: float = 4.0

    def __post_init__(self):
        if self.monthly_std < 0 or self.observation_std <= 0 or self.shrinkage <= 0:
            raise ValueError('Invalid drift, noise or shrinkage parameter')
        if self.variant not in FEATURES or self.lane not in ['strict', 'combined']:
            raise ValueError('Unknown feature variant or training lane')
        if not 0 <= self.carryover <= 1:
            raise ValueError('Carryover must be between zero and one')

    @property
    def key(self):
        return f'{self.lane}_{self.variant}_s{self.monthly_std:g}_l{self.shrinkage:g}_r{self.carryover:g}'

    def to_dict(self):
        return asdict(self)

    def static_config(self):
        return Config(None, self.shrinkage, self.carryover, self.variant, self.lane)


class DriftExperiment:
    def __init__(self, games, baseline=70., baseline_penalty=20., context_penalty=20.):
        self.static = PaceExperiment(games, baseline, baseline_penalty, context_penalty)
        self.teams = self.static.teams

    def initialize(self, season, cfg):
        data = self.static.prepared(season, cfg.variant, cfg.lane)
        prior, penalty = self.static.prior(season, cfg.static_config())
        nstatic = len(prior)
        mean = np.concatenate([prior, np.zeros(len(self.teams))])
        covariance = np.zeros((len(mean), len(mean)))
        np.fill_diagonal(covariance[:nstatic, :nstatic], cfg.observation_std**2 / penalty)
        nov1 = (date(season - 1, 11, 1) - date(1970, 1, 1)).days
        start = min(nov1, min(g['day'] for g in data['games']))
        return data, mean, covariance, start, nstatic

    def indices(self, games):
        home = np.array([self.static.index[g['home_id']] for g in games], dtype=int)
        away = np.array([self.static.index[g['away_id']] for g in games], dtype=int)
        return home, away

    @staticmethod
    def predict_mean(x, home, away, mean, nstatic):
        return x @ mean[:nstatic] + mean[nstatic + home - 1] + mean[nstatic + away - 1]

    def cross_covariance(self, covariance, x, home, away, nstatic):
        # P H' using the two team entries and a small dense context block.
        cross = (covariance[:, 0, None] + covariance[:, home] + covariance[:, away]
                 + covariance[:, nstatic + home - 1] + covariance[:, nstatic + away - 1])
        context = 1 + len(self.teams)
        if context < nstatic:
            cross += covariance[:, context:nstatic] @ x[:, context:nstatic].T
        return cross

    def project(self, cross, x, home, away, nstatic):
        result = (cross[0, None, :] + cross[home, :] + cross[away, :]
                  + cross[nstatic + home - 1, :] + cross[nstatic + away - 1, :])
        context = 1 + len(self.teams)
        if context < nstatic:
            result += x[:, context:nstatic] @ cross[context:nstatic, :]
        return result

    @staticmethod
    def advance(covariance, elapsed, nstatic, cfg):
        if elapsed < 0:
            raise ValueError('Cannot update a filter backwards in observation time')
        dynamic = np.arange(nstatic, len(covariance))
        covariance[dynamic, dynamic] += elapsed * cfg.monthly_std**2 / 30

    def update(self, mean, covariance, x, home, away, y, weight, nstatic, cfg):
        cross = self.cross_covariance(covariance, x, home, away, nstatic)
        innovation_cov = self.project(cross, x, home, away, nstatic)
        innovation_cov.flat[::len(y) + 1] += cfg.observation_std**2 / weight
        factor = cho_factor(innovation_cov, lower=True, check_finite=False)
        error = y - self.predict_mean(x, home, away, mean, nstatic)
        mean += cross @ cho_solve(factor, error, check_finite=False)
        whitened = solve_triangular(factor[0], cross.T, lower=True, check_finite=False)
        covariance -= whitened.T @ whitened
        covariance[:] = .5 * (covariance + covariance.T)

    def replay(self, season, cfg, details=False, trace=False, finish_day=None):
        data, mean, covariance, state_day, nstatic = self.initialize(season, cfg)
        home, away = self.indices(data['games'])
        available = 0
        predictions = np.empty(len(data['games']))
        records, snapshots = [], []
        forecasts = [(day, ids, x) for day, ids, x, _, _ in data['days']]
        if finish_day is not None:
            if finish_day < forecasts[-1][0]:
                raise ValueError('Finish date must not precede the last forecast date')
            forecasts.append((finish_day, np.array([], dtype=int), None))
        for day, ids, x in forecasts:
            # Assimilate in original event time, only when the two-day lag clears.
            # This avoids treating a delayed box score as a current-state reading.
            while available < len(data['days']) and data['days'][available][0] <= day - OBSERVATION_LAG_DAYS:
                source_day, source_ids, xx, ww, yy = data['days'][available]
                valid = ww > 0
                if np.any(valid):
                    self.advance(covariance, source_day - state_day, nstatic, cfg)
                    self.update(mean, covariance, xx[valid], home[source_ids][valid],
                                away[source_ids][valid], yy[valid], ww[valid], nstatic, cfg)
                    state_day = source_day
                available += 1
            if len(ids):
                predictions[ids] = self.predict_mean(x, home[ids], away[ids], mean, nstatic)
            if details and len(ids):
                cross = self.cross_covariance(covariance, x, home[ids], away[ids], nstatic)
                latent_variance = np.diag(self.project(cross, x, home[ids], away[ids], nstatic)).copy()
                latent_variance += 2 * (day - state_day) * cfg.monthly_std**2 / 30
                for position, i in enumerate(ids):
                    a, b = home[i], away[i]
                    stable = mean[a] + mean[b]
                    deviation = mean[nstatic + a - 1] + mean[nstatic + b - 1]
                    records.append({'game_id': data['games'][i]['game_id'], 'prediction': float(predictions[i]),
                                    'baseline': float(mean[0]), 'stable_team_sum': float(stable),
                                    'home_drift': float(mean[nstatic + a - 1]),
                                    'away_drift': float(mean[nstatic + b - 1]),
                                    'drift_sum': float(deviation),
                                    'context_effect': float(predictions[i] - mean[0] - stable - deviation),
                                    'conditional_mean_std': float(np.sqrt(max(0., latent_variance[position])))})
            if trace:
                snapshots.append({'day': day, 'baseline': float(mean[0]),
                                  'stable': mean[1:1 + len(self.teams)].tolist(),
                                  'drift': mean[nstatic:].tolist(),
                                  'context': mean[1 + len(self.teams):nstatic].tolist()})
        final_day = forecasts[-1][0]
        self.advance(covariance, final_day - state_day, nstatic, cfg)
        return predictions, records, snapshots, {'mean': mean, 'covariance': covariance,
                                                'day': final_day, 'nstatic': nstatic}
