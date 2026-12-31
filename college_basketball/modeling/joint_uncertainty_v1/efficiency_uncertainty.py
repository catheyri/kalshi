"""Curvature-based rating uncertainty; no Poisson predictive-variance claim."""
from shared import np, CONFIG
from scipy.linalg import cho_factor, cho_solve
from scipy.sparse import diags


def projected_ppp_covariance(x_train, exposure, weights, beta, penalty, x_forecast,
                             forecast_ppp, scale=0.02):
    """Delta-method covariance from the exact penalized log-mean Hessian.

    Training arrays must already obey the information cutoff. Prior precision
    represents season-start uncertainty; previous-season prior means are held
    fixed, consistent with the frozen mean model's empirical-Bayes convention.
    """
    active = np.asarray(weights) > 0
    x = x_train[active]
    n = np.asarray(exposure)[active]
    w = np.asarray(weights)[active]
    information = w * n * np.exp(x @ beta) / 70.0
    hessian = (x.T @ x.multiply(information[:, None]) + diags(penalty)).toarray()
    xf = x_forecast.toarray() if hasattr(x_forecast, 'toarray') else np.asarray(x_forecast)
    if len(xf) % 2:
        raise ValueError('Forecast rows must be paired home/away')
    solved = cho_solve(cho_factor(hessian, lower=True, check_finite=False), xf.T,
                      check_finite=False)
    diagonal = np.einsum('ij,ji->i', xf, solved)
    cross = np.einsum('ij,ji->i', xf[::2], solved[:, 1::2])
    ppp = np.asarray(forecast_ppp).reshape(-1, 2)
    covariance = np.zeros((len(ppp), 2, 2))
    covariance[:, 0, 0] = scale * ppp[:, 0]**2 * diagonal[::2]
    covariance[:, 1, 1] = scale * ppp[:, 1]**2 * diagonal[1::2]
    covariance[:, 0, 1] = covariance[:, 1, 0] = scale * ppp[:, 0] * ppp[:, 1] * cross
    if not np.isfinite(covariance).all() or np.any(np.linalg.eigvalsh(covariance) <= 0):
        raise ValueError('Invalid projected rating covariance')
    return covariance


def replay_uncertainty(experiment, season, cfg, expected_ppp):
    d = experiment.prepared(season)
    _, penalty = experiment.prior(season, cfg)
    covariance = np.zeros((len(d['games']), 2, 2))
    information_games = np.zeros((len(d['games']), 2))
    predicted = np.zeros_like(expected_ppp)
    beta = None
    audit = []
    for day in sorted(set(d['days'])):
        beta = experiment.fit_at(season, day, cfg, beta)
        indices = np.flatnonzero(d['days'] == day)
        ids = indices[::2] // 2
        xf = d['x'][indices]
        ppp = np.exp(xf @ beta).reshape(-1, 2)
        predicted[ids] = ppp
        np.testing.assert_allclose(ppp, expected_ppp[ids], atol=1e-9, rtol=0)
        w = experiment.weights(d, cfg, day)
        active = w > 0
        if active.any() and d['days'][active].max() > day - 2:
            raise ValueError('Efficiency information from the future')
        covariance[ids] = projected_ppp_covariance(
            d['x'], d['n'], w, beta, penalty, xf, ppp,
            scale=CONFIG['efficiency_curvature_scale'])
        # Weighted possession exposure attached to each team's offense rating;
        # diagnostic only, not a separate input to the uncertainty formula.
        counts = np.asarray(d['x'][:, 1:1+len(experiment.teams)].T @ (w*d['n']/70.)).ravel()
        for i in ids:
            g = d['games'][i]
            information_games[i] = [counts[experiment.index[g[s+'_id']]] for s in ['home','away']]
        audit.append({'forecast_day':int(day), 'latest_training_day':int(d['days'][active].max()) if active.any() else None,
                      'training_team_observations':int(active.sum())})
    return covariance, information_games, audit
