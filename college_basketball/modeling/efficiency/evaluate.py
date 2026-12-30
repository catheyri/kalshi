"""Common-population efficiency metrics, chronological baselines and uncertainty."""
from collections import defaultdict
from datetime import timedelta

import numpy as np

from data import EPOCH
from model import OBSERVATION_LAG_DAYS


def mask(games, tier="strict"):
    return np.array(
        [g["eligible"] and (tier == "all" or g["tier"] == tier) for g in games]
    )


def observed(games):
    return np.array(
        [
            [
                g[s + "_points"] / g[s + "_possessions"] if g["eligible"] else np.nan
                for s in ["home", "away"]
            ]
            for g in games
        ]
    )


def metric(y, p):
    y, p = np.asarray(y), np.asarray(p)
    e = p - y
    if not e.size:
        return {"observations": 0, "mae": None, "rmse": None, "bias": None}
    return {
        "observations": int(e.size),
        "mae": float(np.abs(e).mean()),
        "rmse": float(np.sqrt((e**2).mean())),
        "bias": float(e.mean()),
    }


def evaluate(games, p, tier="strict"):
    m = mask(games, tier)
    return {
        "games": int(m.sum()),
        "units": "points per 100 own regulation possessions",
        **metric(100 * observed(games)[m], 100 * p[m]),
    }


def paired_interval(games, a, b, replicates=2000, seed=20261230):
    y = observed(games)
    groups = defaultdict(list)
    for i in np.flatnonzero(mask(games)):
        # Paired team observations stay within game; whole calendar weeks resampled.
        delta = 100 * (np.abs(a[i] - y[i]) - np.abs(b[i] - y[i])).mean()
        groups[(games[i]["day"] + 3) // 7].append(delta)
    if not groups:
        return {"difference": None, "low": None, "high": None, "weeks": 0}
    sums = np.array([sum(v) for v in groups.values()])
    sizes = np.array([len(v) for v in groups.values()])
    draws = np.random.default_rng(seed).integers(0, len(sums), (replicates, len(sums)))
    differences = sums[draws].sum(axis=1) / sizes[draws].sum(axis=1)
    return {
        "difference": float(sums.sum() / sizes.sum()),
        "low": float(np.quantile(differences, 0.025)),
        "high": float(np.quantile(differences, 0.975)),
        "weeks": len(sums),
        "units": "MAE difference in points per 100 possessions (A minus B)",
        "limitation": "Week blocks preserve game/week dependence; not a correction for hyperparameter search or all repeated-team dependence.",
    }


def baselines(games, all_games):
    previous = [
        g
        for g in all_games
        if g["season"] == games[0]["season"] - 1
        and g["eligible"]
        and g["tier"] == "strict"
    ]
    past_points = sum(g[s + "_points"] for g in previous for s in ["home", "away"])
    past_n = sum(g[s + "_possessions"] for g in previous for s in ["home", "away"])
    prior = past_points / past_n if past_n else 1.05
    scores, counts = 0.0, 0.0
    offense = defaultdict(lambda: np.zeros(2))
    defense = defaultdict(lambda: np.zeros(2))
    league, raw = [], []
    available = 0
    for g in games:
        while (
            available < len(games)
            and games[available]["day"] <= g["day"] - OBSERVATION_LAG_DAYS
        ):
            old = games[available]
            if old["eligible"] and old["tier"] == "strict":
                for side, other in [("home", "away"), ("away", "home")]:
                    values = np.array(
                        [old[side + "_points"], old[side + "_possessions"]]
                    )
                    offense[old[side + "_id"]] += values
                    defense[old[other + "_id"]] += values
                    scores += values[0]
                    counts += values[1]
            available += 1
        mu = (scores + 1400 * prior) / (counts + 1400)
        league.append([mu, mu])
        prediction = []
        for side, other in [("home", "away"), ("away", "home")]:
            of, de = offense[g[side + "_id"]], defense[g[other + "_id"]]
            # Raw offensive/defensive PPP with 5-game shrinkage, no schedule adjustment.
            prediction.append(
                (of[0] + 350 * mu) / (of[1] + 350)
                + (de[0] + 350 * mu) / (de[1] + 350)
                - mu
            )
        raw.append(prediction)
    return {"league": np.array(league), "unadjusted_offense_defense": np.array(raw)}


def slices(games, p):
    output = {}
    for name, fn in {
        "month": lambda g: (EPOCH + timedelta(days=g["day"])).strftime("%m"),
        "conference": lambda g: "same_conference"
        if g["conference"]
        else "different_conference",
        "venue": lambda g: "neutral" if g["neutral"] else "home_court",
        "overtime": lambda g: "OT_regulation_only" if g["overtime"] else "no_OT",
        "special_fouls": lambda g: "special" if g["special_foul_game"] else "ordinary",
        "lineup_coverage": lambda g: "some_reliable"
        if g["lineup_has_reliable_stretches"]
        else "none_reliable",
    }.items():
        groups = defaultdict(list)
        for i, g in enumerate(games):
            groups[fn(g)].append(i)
        output[name] = {
            k: evaluate([games[i] for i in ids], p[ids])
            for k, ids in sorted(groups.items())
        }
    return output


def residual_diagnostics(games, p):
    m = mask(games)
    y = observed(games)[m]
    n = np.array(
        [[g[s + "_possessions"] or 1 for s in ["home", "away"]] for g in games]
    )[m]
    point_residual = n * (y - p[m])
    phi = np.mean(point_residual**2 / (n * p[m]))
    return {
        "games": int(m.sum()),
        "predictive_pearson_dispersion": float(phi),
        "home_away_ppp_residual_correlation": float(np.corrcoef((y - p[m]).T)[0, 1]),
        "conditional_score_rmse": float(np.sqrt(np.mean(point_residual**2))),
        "meaning": "Descriptive out-of-sample residuals conditional on observed exposures, not a pregame score forecast, calibrated probability or fitted generative variance.",
    }
