"""Exact empirical-bank integration and deterministic Gaussian-copula rectangles."""
from joint_support import *

NODES, WEIGHTS = np.polynomial.legendre.leggauss(64)


def gaussian_copula(u, v, rho):
    u, v = np.broadcast_arrays(np.asarray(u, float), np.asarray(v, float))
    if abs(rho) >= 1:
        raise ValueError("Nondegenerate correlation required")
    a = special.ndtri(np.clip(u, 1e-15, 1 - 1e-15))
    b = special.ndtri(np.clip(v, 1e-15, 1 - 1e-15))
    # Integrate the bivariate-normal density derivative with respect to rho.
    t = rho * (NODES + 1) / 2
    exponent = -(
        a[..., None] ** 2 - 2 * a[..., None] * b[..., None] * t + b[..., None] ** 2
    ) / (2 * (1 - t * t))
    value = u * v + rho / (4 * np.pi) * np.sum(
        WEIGHTS * np.exp(exponent) / np.sqrt(1 - t * t), axis=-1
    )
    value = np.where((u == 0) | (v == 0), 0, value)
    value = np.where(u == 1, v, np.where(v == 1, u, value))
    return np.clip(value, np.maximum(0, u + v - 1), np.minimum(u, v))


def empirical_cdf(bank, cuts):
    """bank is (donors, total/margin); cuts are (2, number of thresholds)."""
    n = cuts.shape[1]
    orders = np.argsort(cuts, axis=1)
    sorted_cuts = np.take_along_axis(cuts, orders, axis=1)
    it = np.searchsorted(sorted_cuts[0], bank[:, 0], side="left")
    im = np.searchsorted(sorted_cuts[1], bank[:, 1], side="left")
    h = np.bincount(it * (n + 1) + im, minlength=(n + 1) ** 2).reshape(n + 1, n + 1)
    f = h.cumsum(0).cumsum(1) / len(bank)
    inv = np.argsort(orders, axis=1)
    marginal = np.array([f[:-1, -1][inv[0]], f[-1, :-1][inv[1]]])
    return marginal, f[:-1, :-1][np.ix_(inv[0], inv[1])]


def rectangle_cells(marginal, cdf, tids, mids):
    out = np.zeros((len(tids) + 2, len(mids) + 2))
    out[1:-1, 1:-1] = cdf[np.ix_(tids, mids)]
    out[1:-1, -1] = marginal[0, tids]
    out[-1, 1:-1] = marginal[1, mids]
    out[-1, -1] = 1
    cells = np.diff(np.diff(out, axis=0), axis=1).ravel()
    if cells.min() < -1e-9:
        raise AssertionError(("Negative rectangle mass", cells.min()))
    cells = np.maximum(cells, 0)
    return cells / cells.sum()


def distributions(bank, cuts, rho, families):
    out = {}
    for name, tn, mn in [
        ("normal", "normal_fixed", "normal_fixed"),
        ("normal_fitted", "normal_fitted", "normal_fitted"),
        ("student_t", "student_t", "student_t"),
        ("skew_normal", "skew_normal", "skew_normal"),
        ("hybrid", "skew_normal", "student_t"),
    ]:
        m = np.array(
            [families["total"][tn].cdf(cuts[0]), families["margin"][mn].cdf(cuts[1])]
        )
        out[name] = (m, gaussian_copula(m[0, :, None], m[1, None, :], rho))
    em, ec = empirical_cdf(bank, cuts)
    out["empirical_raw"] = (em, ec)
    nm, nc = out["normal"]
    mix = 0.95 * em + 0.05 * nm
    out["empirical_95"] = (mix, 0.95 * ec + 0.05 * nc)
    out["empirical_gaussian"] = (
        mix,
        gaussian_copula(mix[0, :, None], mix[1, None, :], rho),
    )
    out["empirical_independent"] = (mix, mix[0, :, None] * mix[1, None, :])
    return out
