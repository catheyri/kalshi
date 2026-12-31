"""Empirical outcome distributions and a deliberately limited live-state benchmark.

The checkpoint method resamples historical remaining outcomes conditional on
state. It is not an event-by-event ownership/shot-clock/free-throw engine.
"""
from support import *
from scipy.spatial import cKDTree
from scipy.linalg import solve_triangular
from state_analysis import features, SAMPLE_TIMES, OUTCOMES
from halftime import design


def quantile(values, weights, q):
    order = np.argsort(values)
    v = np.asarray(values)[order]
    w = np.asarray(weights)[order]
    return float(v[min(np.searchsorted(np.cumsum(w), q), len(v) - 1)])


def weighted_crps(values, weights, actual):
    order = np.argsort(values)
    v = np.asarray(values)[order]
    w = np.asarray(weights)[order]
    before = np.cumsum(w) - w
    return float(np.sum(w * abs(v - actual)) - np.sum(w * v * (2 * before + w - 1)))


def summary(draws):
    from scipy.stats import skew

    out = {}
    for name, x in [
        ("total", draws.sum(axis=1)),
        ("home_margin", draws[:, 0] - draws[:, 1]),
    ]:
        out[name] = {
            "mean": float(x.mean()),
            "sd": float(x.std()),
            "skew": float(skew(x)) if x.std() > 0 else 0.0,
            "q05_q50_q95": np.quantile(x, [0.05, 0.5, 0.95]).tolist(),
        }
    out["home_win_probability"] = float(np.mean(draws[:, 0] > draws[:, 1]))
    out["tie_probability"] = float(np.mean(draws[:, 0] == draws[:, 1]))
    return out


class Continuation:
    def __init__(self):
        self.z = np.load(DATA / "state_library.npz")
        self.train = self.z["seasons"] == 2025
        self.trees = {}
        self.latest_training_day = int(self.z["days"][self.train].max())

    def neighbors(self, remaining, x, state=True, neighbors=200):
        if remaining not in SAMPLE_TIMES:
            raise ValueError(
                "Supported completed clock checkpoints: " + str(SAMPLE_TIMES)
            )
        key = (remaining, state)
        if key not in self.trees:
            ix = np.flatnonzero(self.train & (self.z["remaining"] == remaining))
            field = "x" if state else "x_static"
            self.trees[key] = (ix, cKDTree(self.z[field][ix]))
        ids, tree = self.trees[key]
        distance, local = tree.query(np.asarray(x), k=min(neighbors, len(ids)))
        one = np.asarray(distance).ndim == 1
        if one:
            distance = distance[None, :]
            local = local[None, :]
        weights = np.exp(-0.5 * (distance**2 - distance[:, 0, None] ** 2))
        weights /= weights.sum(axis=1, keepdims=True)
        found = ids[local]
        return (
            (found[0], weights[0], distance[0]) if one else (found, weights, distance)
        )

    def simulate(self, state, draws=20000, seed=20261231):
        if state.get("period") != 2:
            raise ValueError(
                "Continuation benchmark supports second-half checkpoints only"
            )
        if not state.get("clock_group_complete") or state.get("pending_free_throws", 0):
            raise ValueError(
                "Pending/ambiguous stoppage: ownership and FT-trip engine is not yet certified"
            )
        if state.get("asof_day", -1) <= self.latest_training_day:
            raise ValueError("Training outcomes are not earlier than this live state")
        if draws < 1:
            raise ValueError("Positive draw count required")
        for k in [
            "home_score",
            "away_score",
            "home_observed_fouls",
            "away_observed_fouls",
            "home_observed_fta",
            "away_observed_fta",
        ]:
            if (
                k not in state
                or not np.isfinite(state[k])
                or state[k] < 0
                or state[k] != int(state[k])
            ):
                raise ValueError("Missing/invalid observed state: " + k)
        pace = float(state["pregame_pace"])
        ppp = np.array(state["pregame_ppp"], dtype=float)
        half1 = float(state["first_half_pace"])
        if (
            not 30 < pace < 130
            or ppp.shape != (2,)
            or not np.isfinite(ppp).all()
            or np.any(ppp <= 0)
            or not 10 < half1 < 80
        ):
            raise ValueError("Invalid pregame/halftime inputs")
        x = features(state, pace, ppp, half1)
        ids, w, d = self.neighbors(state["remaining"], x)
        rng = np.random.default_rng(seed)
        chosen = rng.choice(ids, size=draws, p=w)
        future = self.z["y"][chosen]
        regulation = future[:, :2] + np.array(
            [state["home_score"], state["away_score"]]
        )
        result = {
            "method": "historical conditional continuation, 2025 library",
            "scope": "research benchmark at completed clock checkpoints; not certified live betting prices",
            "draws": draws,
            "seed": seed,
            "training_season": 2025,
            "neighbor_games": len(ids),
            "effective_neighbor_games": float(1 / np.sum(w * w)),
            "nearest_standardized_distance": float(d[0]),
            "remaining_mean_points": (w @ self.z["y"][ids, :2]).tolist(),
            "remaining_mean_fta": (w @ self.z["y"][ids, 2:4]).tolist(),
            "remaining_mean_foul_events": (w @ self.z["y"][ids, 4:6]).tolist(),
            "remaining_possession_count": None,
            "possession_count_reason": "Fine-clock count/ownership not certified; shot attempts are not labeled possessions.",
            "regulation": summary(regulation),
            "default_changed": False,
        }
        # Overtime remains an explicit terminal-outcome bootstrap, not a detailed
        # overtime strategy model. Each donor includes all actual OT periods.
        final = add_overtime(regulation, pace, ppp, rng)
        result["including_overtime"] = summary(final)
        result[
            "overtime_method"
        ] = "2025 empirical complete-OT outcomes conditional on pregame pace/PPP; no player or period-specific OT policy"
        return result, regulation, final


def add_overtime(scores, pace, ppp, rng):
    scores = np.asarray(scores).copy()
    tied = scores[:, 0] == scores[:, 1]
    if not tied.any():
        return scores
    panel, _ = load_panel()
    z = np.load(ROOT / "data/modeling/combined_v1/inputs.npz")
    ids = [
        i
        for i, g in enumerate(panel)
        if g["season"] == 2025
        and primary(g)
        and g["points"][0] == g["points"][1]
        and g["status_period"] > 2
    ]
    if not ids:
        raise ValueError("No validated historical overtime donors")
    outcomes = np.array(
        [
            [
                panel[i]["home_score"] - panel[i]["points"][0],
                panel[i]["away_score"] - panel[i]["points"][1],
            ]
            for i in ids
        ]
    )
    if np.any(outcomes < 0) or np.any(outcomes[:, 0] == outcomes[:, 1]):
        raise ValueError("Invalid completed overtime outcome")
    x = np.column_stack(
        [(z["pace_richer"][ids] - pace) / 6, (z["ppp_hybrid"][ids] - ppp) / 0.15]
    )
    dist = (x * x).sum(axis=1)
    w = np.exp(-0.5 * (dist - dist.min()))
    w /= w.sum()
    scores[tied] += outcomes[rng.choice(len(ids), size=int(tied.sum()), p=w)]
    return scores


def simulate_halftime(pace, ppp, points, possessions, draws=20000, seed=20261231):
    ppp = np.asarray(ppp)
    points = np.asarray(points)
    poss = np.asarray(possessions)
    if (
        points.shape != (2,)
        or poss.shape != (2,)
        or ppp.shape != (2,)
        or np.any(poss <= 0)
        or np.any(points < 0)
        or np.any(ppp <= 0)
    ):
        raise ValueError("Two valid team scores/counts/PPP required")
    b = read(DATA / "halftime_bundle.json")
    x = design(
        np.array([pace]),
        ppp[None, :],
        np.array([poss.mean()]),
        points[None, :],
        poss[None, :],
    )
    delta = (x @ np.asarray(b["coefficients"]))[0]
    rng = np.random.default_rng(seed)
    residual = np.asarray(b["residuals"])
    future = delta + residual[rng.integers(len(residual), size=draws)]
    n = np.maximum(1, pace / 2 + 5 * future[:, 0])
    eff = np.maximum(0.05, ppp + 0.2 * future[:, 1:])
    scores = points + n[:, None] * eff
    return {
        "scope": "halftime empirical joint pace/PPP, continuous regulation outcome; no FT/possession sequence",
        "expected_second_half_pace": float(pace / 2 + 5 * delta[0]),
        "expected_second_half_ppp": (ppp + 0.2 * delta[1:]).tolist(),
        "regulation": summary(scores),
    }, scores


def simulate_pregame(mean, covariance, draws=20000, seed=20261231, method="empirical"):
    mean = np.asarray(mean)
    cov = np.asarray(covariance)
    factor = np.linalg.cholesky(cov)
    rng = np.random.default_rng(seed)
    if method == "normal":
        errors = rng.normal(size=(draws, 2))
    elif method == "empirical":
        panel, z = load_panel()
        ids = [i for i, g in enumerate(panel) if g["season"] == 2025 and primary(g)]
        actual = np.array([panel[i]["points"] for i in ids])
        mu = z["p1e1u1_mean"][ids]
        c = z["p1e1u1_cov"][ids]
        whitened = np.array(
            [
                solve_triangular(np.linalg.cholesky(cc), e, lower=True)
                for cc, e in zip(c, actual - mu)
            ]
        )
        # Joint rows preserve score dependence, skew and heavy tails. Recenter to
        # preserve the supplied pregame means; no normality is imposed.
        whitened -= whitened.mean(axis=0)
        errors = whitened[rng.integers(len(ids), size=draws)]
    else:
        raise ValueError("Choose normal or empirical")
    samples = mean + errors @ factor.T
    return {
        "method": method,
        "scope": "continuous regulation scores",
        "distribution": summary(samples),
    }, samples
