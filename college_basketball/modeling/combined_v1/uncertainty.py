"""Conditional rating covariance for the fixed-venue corrected mean model."""
from dependencies import np, projected_ppp_covariance


def corrected_covariance(experiment, season, day, cfg, beta, indices):
    """Use the fitted free parameters, with venue in the exposure offset.

    Reciprocal-pair venue and season-start prior means are conditioned on, not
    assigned an invented posterior variance. Their estimation uncertainty is
    a limitation, as is the calibrated curvature approximation itself.
    """
    d = experiment.prepared(season)
    _, penalty = experiment.prior(season, cfg)
    vi = experiment.venue_index
    free = np.arange(len(beta)) != vi
    offset = d["x"][:, vi].toarray().ravel() * beta[vi]
    ppp = np.exp(d["x"][indices] @ beta).reshape(-1, 2)
    cov = projected_ppp_covariance(
        d["x"][:, free],
        d["n"] * np.exp(offset),
        experiment.weights(d, cfg, day),
        beta[free],
        penalty[free],
        d["x"][indices][:, free],
        ppp,
        scale=0.02,
    )
    return ppp, cov


def replay_corrected(experiment, season, cfg, expected_ppp):
    d = experiment.prepared(season)
    cov = np.zeros((len(d["games"]), 2, 2))
    predicted = np.zeros_like(expected_ppp)
    audit = []
    beta = None
    for day in np.unique(d["days"]):
        beta = experiment.fit_at(season, int(day), cfg, beta)
        indices = np.flatnonzero(d["days"] == day)
        game_indices = indices[::2] // 2
        ppp, u = corrected_covariance(experiment, season, int(day), cfg, beta, indices)
        np.testing.assert_allclose(ppp, expected_ppp[game_indices], atol=1e-9, rtol=0)
        cov[game_indices] = u
        predicted[game_indices] = ppp
        weights = experiment.weights(d, cfg, day)
        active = weights > 0
        latest = int(d["days"][active].max()) if active.any() else None
        if latest is not None and latest > day - 2:
            raise ValueError("Uncleared efficiency observation")
        current = [p for p in experiment.pairs.get(season, []) if p["day"] <= day - 2]
        audit.append(
            {
                "day": int(day),
                "latest_training_day": latest,
                "latest_current_venue_pair_day": max(
                    (p["day"] for p in current), default=None
                ),
                **experiment.venue_at(season, int(day))[1],
            }
        )
    return predicted, cov, audit
