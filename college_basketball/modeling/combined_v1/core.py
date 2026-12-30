"""Composable mean routing and independently recalibrated score distributions."""
from dependencies import np, routing, build_features, variance


def route_efficiency(rows, old_ppp, new_ppp, old_cov, new_cov):
    ppp, mask = routing.combine(rows, old_ppp, new_ppp)
    old_cov, new_cov = np.asarray(old_cov), np.asarray(new_cov)
    if old_cov.shape != (len(rows), 2, 2) or new_cov.shape != old_cov.shape:
        raise ValueError("Unaligned efficiency covariance")
    for c in [old_cov, new_cov]:
        if (
            not np.isfinite(c).all()
            or not np.allclose(c, np.swapaxes(c, 1, 2))
            or np.any(np.linalg.eigvalsh(c) <= 0)
        ):
            raise ValueError("Invalid efficiency covariance")
    u = old_cov.copy()
    u[mask] = new_cov[mask]
    np.testing.assert_array_equal(u[~mask], old_cov[~mask])
    return ppp, u, mask


def distribution_features(rows, pace, ppp, efficiency_cov):
    """Rebuild residual history for this mean model, never reuse v0 residuals."""
    pace, ppp = np.asarray(pace), np.asarray(ppp)
    if pace.shape != (len(rows),) or ppp.shape != (len(rows), 2):
        raise ValueError("Unaligned means")
    if len({g["game_id"] for g in rows}) != len(rows):
        raise ValueError("Duplicate game identities")
    if [(g["day"], g["game_id"]) for g in rows] != sorted(
        (g["day"], g["game_id"]) for g in rows
    ):
        raise ValueError("Calibration needs chronological rows")
    if (
        not np.isfinite(pace).all()
        or np.any(pace <= 0)
        or not np.isfinite(ppp).all()
        or np.any(ppp <= 0)
    ):
        raise ValueError("Invalid means")
    rating = np.zeros((len(rows), 3, 3))
    rating[:, 1:, 1:] = efficiency_cov
    changed = [
        {
            **g,
            "baseline_prediction": float(pace[i]),
            "ppp": ppp[i].tolist(),
            "latent_variance": 0.0,
        }
        for i, g in enumerate(rows)
    ]
    # Selected ctx0_p0_e2 has no context or pace-rating term. No extra pace
    # variance is invented; empirical pace error remains in global covariance.
    f = build_features(changed, [], rating)
    f.update(
        pace_mean=pace, ppp_mean=ppp, rating_cov=rating, score_mean=pace[:, None] * ppp
    )
    days = np.array([g["day"] for g in rows])
    if not np.all(f["latest_calibration_day"] <= days - 2):
        raise ValueError("Calibration leakage")
    return f


def predict(features, selected_uncertainty):
    cfg = variance.VarianceConfig(False, 0.0, 2.0 if selected_uncertainty else 0.0)
    mean, cov, details = variance.predict_distribution(features, cfg)
    np.testing.assert_array_equal(mean, features["score_mean"])
    return mean, cov, details
