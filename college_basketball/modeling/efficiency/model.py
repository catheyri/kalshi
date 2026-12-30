"""Sparse regularized additive and Poisson-mean log-link efficiency models.

Points / own possessions is the response. Possessions are training exposure,
never a known pregame predictor. The log fit estimates a mean only, not a
Poisson score distribution. Penalties identify the joint offense/defense fit.
"""
from dataclasses import asdict, dataclass

import numpy as np
from scipy.sparse import csr_matrix, diags
from scipy.sparse.linalg import spsolve

OBSERVATION_LAG_DAYS = 2
FEATURES = ["venue", "neutral", "conference", "season_progress"]
EXPOSURE_SCALE = 70.0


@dataclass(frozen=True)
class Config:
    family: str
    lane: str
    half_life: float | None
    shrinkage: float
    carryover: float

    def __post_init__(self):
        if self.family not in {"additive", "log"} or self.lane not in {
            "strict",
            "combined",
        }:
            raise ValueError("Unknown model family or training lane")
        if self.shrinkage <= 0 or not 0 <= self.carryover <= 1:
            raise ValueError("Invalid shrinkage/carryover")
        if self.half_life is not None and self.half_life <= 0:
            raise ValueError("Half life must be positive")

    @property
    def key(self):
        return f"{self.family}_{self.lane}_h{self.half_life or 'flat'}_l{self.shrinkage}_r{self.carryover}"

    def to_dict(self):
        return asdict(self)


def inverse_link(eta, family):
    # Additive models can extrapolate below zero; fixed numerical guard, audited.
    return np.exp(eta) if family == "log" else np.maximum(eta, 0.05)


def solve(x, points, exposure, weights, prior, penalty, family, initial=None):
    if np.any(penalty <= 0):
        raise ValueError("All parameters need positive prior precision")
    active = weights > 0
    if not active.any():
        return prior.copy()
    x = x[active]
    y, n, w = points[active], exposure[active], weights[active]
    if np.any(n <= 0) or np.any(y < 0) or not np.isfinite(y + n + w).all():
        raise ValueError("Invalid points or exposure")
    regularizer = diags(penalty, format="csc")
    if family == "additive":
        precision = w * n / EXPOSURE_SCALE
        hessian = x.T @ x.multiply(precision[:, None]) + regularizer
        rhs = x.T @ (w * y / EXPOSURE_SCALE) + penalty * prior
        return spsolve(hessian.tocsc(), rhs)
    if family != "log":
        raise ValueError("Unknown link")
    w = w / EXPOSURE_SCALE
    beta = prior.copy() if initial is None else initial.copy()

    def objective(b):
        eta = x @ b
        if np.max(eta) > 50:
            return np.inf
        return float(
            np.sum(w * (n * np.exp(eta) - y * eta))
            + 0.5 * np.sum(penalty * (b - prior) ** 2)
        )

    for _ in range(40):
        eta = x @ beta
        mu = n * np.exp(eta)
        gradient = x.T @ (w * (mu - y)) + penalty * (beta - prior)
        if np.max(np.abs(gradient)) < 1e-7:
            return beta
        hessian = x.T @ x.multiply((w * mu)[:, None]) + regularizer
        step = spsolve(hessian.tocsc(), gradient)
        old = objective(beta)
        rate = 1.0
        for _ in range(30):
            candidate = beta - rate * step
            if (
                objective(candidate)
                <= old - 1e-4 * rate * float(gradient @ step) + 1e-10
            ):
                break
            rate *= 0.5
        else:
            raise RuntimeError("Log-link line search failed")
        beta = candidate
    raise RuntimeError("Log-link fit did not converge")


class EfficiencyExperiment:
    def __init__(
        self, games, baseline=1.05, baseline_penalty=20.0, context_penalty=20.0
    ):
        self.games = sorted(games, key=lambda g: (g["season"], g["day"], g["game_id"]))
        self.teams = sorted({g[k] for g in games for k in ["home_id", "away_id"]})
        self.index = {t: i for i, t in enumerate(self.teams)}
        self.baseline = baseline
        self.baseline_penalty = baseline_penalty
        self.context_penalty = context_penalty
        self.cache = {}
        self.end_cache = {}

    def prepared(self, season):
        if season in self.cache:
            return self.cache[season]
        games = [g for g in self.games if g["season"] == season]
        size = 1 + 2 * len(self.teams) + len(FEATURES)
        rows, cols, vals, points, exposure, days, weights, strict = (
            [],
            [],
            [],
            [],
            [],
            [],
            [],
            [],
        )
        for gi, g in enumerate(games):
            for si, (side, other) in enumerate([("home", "away"), ("away", "home")]):
                indices = [
                    0,
                    1 + self.index[g[side + "_id"]],
                    1 + len(self.teams) + self.index[g[other + "_id"]],
                ]
                values = [1.0, 1.0, 1.0]
                features = [(1.0 if side == "home" else -1.0) * (1 - g["neutral"])]
                features += [g[f] for f in FEATURES[1:]]
                indices += list(range(1 + 2 * len(self.teams), size))
                values += features
                rows.extend([2 * gi + si] * len(indices))
                cols.extend(indices)
                vals.extend(values)
                points.append(
                    g[side + "_points"] if g[side + "_points"] is not None else 0.0
                )
                exposure.append(
                    g[side + "_possessions"]
                    if g[side + "_possessions"] is not None
                    else 1.0
                )
                days.append(g["day"])
                weights.append(g["weight"] if g["eligible"] else 0.0)
                strict.append(g["eligible"] and g["tier"] == "strict")
        d = {
            "games": games,
            "x": csr_matrix((vals, (rows, cols)), shape=(2 * len(games), size)),
            "y": np.array(points),
            "n": np.array(exposure),
            "days": np.array(days),
            "w": np.array(weights),
            "strict": np.array(strict, dtype=bool),
        }
        self.cache[season] = d
        return d

    def prior(self, season, cfg):
        size = 1 + 2 * len(self.teams) + len(FEATURES)
        p = np.zeros(size)
        p[0] = np.log(self.baseline) if cfg.family == "log" else self.baseline
        if any(g["season"] == season - 1 for g in self.games):
            p = self.end_fit(season - 1, cfg).copy()
            p[1 : 1 + 2 * len(self.teams)] *= cfg.carryover
        penalty = np.full(size, float(cfg.shrinkage))
        penalty[0] = self.baseline_penalty
        penalty[1 + 2 * len(self.teams) :] = self.context_penalty
        return p, penalty

    def weights(self, d, cfg, day=None):
        w = d["w"].copy()
        if cfg.lane == "strict":
            w *= d["strict"]
        if day is not None:
            ages = day - d["days"]
            w *= ages >= OBSERVATION_LAG_DAYS
            if cfg.half_life is not None:
                w *= 2.0 ** (-np.maximum(ages, 0) / cfg.half_life)
        return w

    def end_fit(self, season, cfg):
        # Identical flat previous-season priors across decay candidates.
        key = (season, cfg.family, cfg.lane, cfg.shrinkage, cfg.carryover)
        if key not in self.end_cache:
            d = self.prepared(season)
            p, penalty = self.prior(season, cfg)
            self.end_cache[key] = solve(
                d["x"], d["y"], d["n"], self.weights(d, cfg), p, penalty, cfg.family
            )
        return self.end_cache[key]

    def fit_at(self, season, day, cfg, initial=None):
        d = self.prepared(season)
        p, penalty = self.prior(season, cfg)
        return solve(
            d["x"],
            d["y"],
            d["n"],
            self.weights(d, cfg, day),
            p,
            penalty,
            cfg.family,
            initial,
        )

    def replay(self, season, cfg):
        d = self.prepared(season)
        pred = np.empty(len(d["y"]))
        beta = None
        floors = 0
        for day in sorted(set(d["days"])):
            beta = self.fit_at(season, day, cfg, beta)
            ids = np.flatnonzero(d["days"] == day)
            eta = d["x"][ids] @ beta
            floors += int(np.sum(eta < 0.05)) if cfg.family == "additive" else 0
            pred[ids] = inverse_link(eta, cfg.family)
        return pred.reshape((-1, 2)), {"additive_floor_uses": floors}

    def export(self, season, day, cfg):
        beta = self.fit_at(season, day, cfg)
        n = len(self.teams)
        names = {
            g[side + "_id"]: g[side + "_name"]
            for g in self.games
            for side in ["home", "away"]
        }
        return {
            "config": cfg.to_dict(),
            "season": season,
            "as_of_day": int(day),
            "baseline": float(beta[0]),
            "context_coefficients": dict(zip(FEATURES, map(float, beta[1 + 2 * n :]))),
            "team_effects": {
                t: {
                    "name": names[t],
                    "offense": float(beta[1 + i]),
                    "defense": float(beta[1 + n + i]),
                }
                for i, t in enumerate(self.teams)
            },
            "unknown_team_effect": 0.0,
            "positive_defense_means": "allows more scoring",
            "units": "points per own regulation possession; coefficients in PPP or log PPP per family",
            "warning": "Historical season-end fit; not a live/current-season forecast. No calibrated score distribution.",
        }
