"""Lagged sufficient statistics for separating historical rating uncertainty."""
from shared import np, CONFIG


def context_key(g):
    return (4*int(min(g['home_prior_games'],g['away_prior_games'])<5)
            +2*int(g['strength_mismatch']>1.5)+int(bool(g['neutral'])))


class CalibrationHistory:
    """Updates consume past games; snapshot refuses information newer than day-2."""
    def __init__(self):
        self.n = 0
        self.error_sum = np.zeros((3,3))
        self.rating_sum = np.zeros((3,3))
        self.pace_n = 0
        self.pace_error2 = 0.
        self.pace_rating = 0.
        self.cells = np.zeros((8,3))  # n, sum(error^2), sum(pregame rating variance)
        self.latest = None
        self.seen = set()

    def _record(self, kind, game_id, source_day):
        key = (kind, str(game_id))
        if key in self.seen:
            raise ValueError('Duplicate calibration observation')
        self.seen.add(key)
        self.latest = source_day if self.latest is None else max(source_day,self.latest)

    def add_pace(self, game_id, source_day, error, rating_variance, cell):
        if rating_variance < 0 or not np.isfinite(error+rating_variance):
            raise ValueError('Invalid pace calibration observation')
        self._record('pace',game_id,source_day)
        self.pace_n += 1
        self.pace_error2 += error**2
        self.pace_rating += rating_variance
        self.cells[cell] += [1,error**2,rating_variance]

    def add_joint(self, game_id, source_day, errors, rating_covariance):
        e = np.asarray(errors)
        u = np.asarray(rating_covariance)
        if e.shape != (3,) or u.shape != (3,3) or not np.isfinite(e).all() or not np.isfinite(u).all():
            raise ValueError('Invalid joint calibration observation')
        if not np.allclose(u,u.T) or np.linalg.eigvalsh(u).min() < -1e-12:
            raise ValueError('Invalid rating covariance')
        self._record('joint',game_id,source_day)
        self.n += 1
        self.error_sum += np.outer(e,e)
        self.rating_sum += u

    def snapshot(self, forecast_day, cell):
        if self.latest is not None and self.latest > forecast_day-2:
            raise ValueError('Calibration information has not cleared the two-date lag')
        k = CONFIG['prior_games']; kc = CONFIG['context_prior_games']
        prior = np.diag(CONFIG['prior_variances'])
        ncell, cell_error2, cell_u = self.cells[cell]
        pooled_pace = (self.pace_error2+k*prior[0,0])/(self.pace_n+k)
        return {
            'global_total_cov':(self.error_sum+k*prior)/(self.n+k),
            'global_rating_past':self.rating_sum/(self.n+k),
            'global_prior_fraction':k/(self.n+k),
            'context_pace_total':(cell_error2+kc*pooled_pace)/(ncell+kc),
            'context_pace_rating_past':(cell_u+kc*self.pace_rating/(self.pace_n+k))/(ncell+kc),
            'context_pace_rating_self_weight':kc*k/((ncell+kc)*(self.pace_n+k)),
            'joint_training_games':self.n,
            'pace_training_games':self.pace_n,
            'context_training_games':int(ncell),
            'latest_calibration_day':self.latest if self.latest is not None else -1,
        }


def build_features(rows, pace_history, rating_covariances):
    history = CalibrationHistory()
    pace_history = sorted(pace_history,key=lambda g:(g['day'],g['game_id']))
    ip = ij = 0
    snapshots = []
    for g in rows:
        day = g['day']
        while ip < len(pace_history) and pace_history[ip]['day'] <= day-2:
            old = pace_history[ip]
            if old['tier']=='strict' and old['target'] is not None:
                history.add_pace(old['game_id'],old['day'],old['target']-old['baseline_prediction'],
                                 old['latent_variance'],context_key(old))
            ip += 1
        while ij < len(rows) and rows[ij]['day'] <= day-2:
            old = rows[ij]
            if old['tier']=='strict' and old['eff_eligible'] and old['score_eligible']:
                error = [old['target']-old['baseline_prediction']]
                error += [old['points'][s]/old['own_poss'][s]-old['ppp'][s] for s in [0,1]]
                history.add_joint(old['game_id'],old['day'],error,rating_covariances[ij])
            ij += 1
        snapshots.append(history.snapshot(day,context_key(g)))
    return {key:np.array([s[key] for s in snapshots]) for key in snapshots[0]}
