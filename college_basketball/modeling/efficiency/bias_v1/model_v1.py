"""Separate home court from nonconference scheduling and shrinkage effects."""
from pathlib import Path
import sys

import numpy as np
from scipy.sparse import hstack, csr_matrix

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from model import EfficiencyExperiment, Config, FEATURES, OBSERVATION_LAG_DAYS, solve


def reciprocal_pairs(games):
    """Disjoint reciprocal fixtures; each pair becomes available after game two.

    With log PPP = offense + opposing defense +/- h, adding the log home/away
    PPP ratios in the two fixtures cancels stable team effects, leaving 4h.
    This is a matched-fixture statistical estimate, not a causal experiment.
    """
    from collections import defaultdict

    pending = defaultdict(list)
    pairs = []
    for g in sorted(games, key=lambda r: (r["day"], r["game_id"])):
        if not g["eligible"] or g["tier"] != "strict" or g["neutral"]:
            continue
        if min(g["home_points"], g["away_points"]) <= 0:
            continue
        key = (g["home_id"], g["away_id"])
        reverse = (key[1], key[0])
        if pending[reverse]:
            first = pending[reverse].pop(0)

            def ratio(r):
                return np.log(r["home_points"] / r["home_possessions"]) - np.log(
                    r["away_points"] / r["away_possessions"]
                )

            pairs.append(
                {
                    "first_id": first["game_id"],
                    "second_id": g["game_id"],
                    "day": g["day"],
                    "beta": float((ratio(first) + ratio(g)) / 4),
                }
            )
        else:
            pending[key].append(g)
    return pairs


class DebiasedEfficiency(EfficiencyExperiment):
    def __init__(self, games, mode="paired_plus_nonconference", fallback_venue=0.02):
        super().__init__(games)
        if mode not in {"paired_only", "paired_plus_nonconference", "interaction_only"}:
            raise ValueError("Unknown venue ablation")
        self.mode = mode
        self.features = FEATURES + (
            ["nonconference_venue"] if mode != "paired_only" else []
        )
        self.fallback_venue = fallback_venue
        self.pairs = {
            s: reciprocal_pairs([g for g in games if g["season"] == s])
            for s in {g["season"] for g in games}
        }

    @property
    def venue_index(self):
        return 1 + 2 * len(self.teams)

    def venue_at(self, season, day=None):
        # Full preceding season is the prior evidence; current pairs must be
        # complete and through the same two-day observation cutoff as ratings.
        past = self.pairs.get(season - 1, [])
        current = [
            p
            for p in self.pairs.get(season, [])
            if day is None or p["day"] <= day - OBSERVATION_LAG_DAYS
        ]
        pairs = past + current
        return (
            float(np.mean([p["beta"] for p in pairs]))
            if pairs
            else self.fallback_venue,
            {"previous_pairs": len(past), "current_pairs": len(current)},
        )

    def prepared(self, season):
        d = super().prepared(season)
        if not d.get("v1_prepared"):
            if self.mode != "paired_only":
                extra = np.array(
                    [
                        sign * (1 - g["neutral"]) * (1 - g["conference"])
                        for g in d["games"]
                        for sign in [1, -1]
                    ]
                )
                d["x"] = hstack([d["x"], csr_matrix(extra[:, None])], format="csr")
            d["v1_prepared"] = True
        return d

    def prior(self, season, cfg):
        size = 1 + 2 * len(self.teams) + len(self.features)
        prior = np.zeros(size)
        prior[0] = np.log(self.baseline)
        if season - 1 in self.pairs:
            prior = self.end_fit(season - 1, cfg).copy()
            prior[1 : self.venue_index] *= cfg.carryover
        penalty = np.full(size, float(cfg.shrinkage))
        penalty[0] = self.baseline_penalty
        penalty[self.venue_index :] = self.context_penalty
        return prior, penalty

    def fit_at(self, season, day, cfg, initial=None):
        if cfg.family != "log":
            raise ValueError("v1 is a log-link experiment")
        d = self.prepared(season)
        prior, penalty = self.prior(season, cfg)
        weights = self.weights(d, cfg, day)
        if self.mode == "interaction_only":
            return solve(
                d["x"], d["y"], d["n"], weights, prior, penalty, "log", initial
            )
        h, _ = self.venue_at(season, day)
        vi = self.venue_index
        free = np.arange(len(prior)) != vi
        offset = d["x"][:, vi].toarray().ravel() * h
        fitted = solve(
            d["x"][:, free],
            d["y"],
            d["n"] * np.exp(offset),
            weights,
            prior[free],
            penalty[free],
            "log",
            initial[free] if initial is not None else None,
        )
        result = np.empty(len(prior))
        result[vi] = h
        result[free] = fitted
        return result

    def end_fit(self, season, cfg):
        key = (season, cfg.family, cfg.lane, cfg.shrinkage, cfg.carryover)
        if key not in self.end_cache:
            # None means complete prior season and flat weights, as in v0.
            self.end_cache[key] = self.fit_at(season, None, cfg)
        return self.end_cache[key]

    def export(self, season, day, cfg):
        coef = self.fit_at(season, day, cfg)
        names = {
            g[s + "_id"]: g[s + "_name"] for g in self.games for s in ["home", "away"]
        }
        n = len(self.teams)
        return {
            "version": "efficiency_bias_v1",
            "mode": self.mode,
            "config": cfg.to_dict(),
            "season": season,
            "as_of_day": int(day),
            "baseline": float(coef[0]),
            "context_coefficients": dict(
                zip(self.features, map(float, coef[self.venue_index :]))
            ),
            "team_effects": {
                t: {
                    "name": names[t],
                    "offense": float(coef[1 + i]),
                    "defense": float(coef[1 + n + i]),
                }
                for i, t in enumerate(self.teams)
            },
            "venue_pair_evidence": self.venue_at(season, day)[1],
            "warning": "Historical pregame regulation mean model. Nonconference venue is a predictive scheduling/shrinkage adjustment, not a causal home-court estimate.",
        }
