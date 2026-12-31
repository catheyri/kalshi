"""Attribute v0 margin bias using only already examined 2024-2026 outcomes."""
import os

os.environ["OPENBLAS_NUM_THREADS"] = "1"
import json, sys
from collections import defaultdict
from datetime import timedelta
from pathlib import Path
import numpy as np
import duckdb

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from data import ROOT, EPOCH, write_json, sha
from model import Config, EfficiencyExperiment, FEATURES


def summary(v):
    a = np.asarray(v)
    return {
        "n": len(a),
        "mean": float(a.mean()) if len(a) else None,
        "se": float(a.std(ddof=1) / np.sqrt(len(a))) if len(a) > 1 else None,
    }


def reciprocal_pairs(games):
    pending = defaultdict(list)
    out = []
    for g in sorted(games, key=lambda g: (g["day"], g["game_id"])):
        if not g["eligible"] or g["tier"] != "strict" or g["neutral"]:
            continue
        key = (g["home_id"], g["away_id"])
        reverse = (key[1], key[0])
        if pending[reverse]:
            old = pending[reverse].pop(0)

            def ratio(x):
                return np.log(x["home_points"] / x["home_possessions"]) - np.log(
                    x["away_points"] / x["away_possessions"]
                )

            if (
                min(
                    old["home_points"],
                    old["away_points"],
                    g["home_points"],
                    g["away_points"],
                )
                <= 0
            ):
                continue
            out.append(
                {
                    "first_id": old["game_id"],
                    "second_id": g["game_id"],
                    "day": g["day"],
                    "beta": float((ratio(old) + ratio(g)) / 4),
                }
            )
        else:
            pending[key].append(g)
    return out


def main():
    data = ROOT / "data/modeling/efficiency_v0"
    allg = json.loads((data / "games.json").read_text())
    games = [g for g in allg if g["in_scope"] and g["day"] is not None]
    exp = EfficiencyExperiment(games)
    cfg = Config("log", "combined", None, 8, 0.5)
    output = {
        "scope": "Development diagnosis only: seasons 2024-2026. No 2027 outcomes examined."
    }
    output["paired_venue_by_season"] = {
        str(s): summary(
            [
                p["beta"]
                for p in reciprocal_pairs([g for g in games if g["season"] == s])
            ]
        )
        for s in [2024, 2025, 2026]
    }
    output["end_of_season_venue_by_penalty"] = {}
    for s in [2024, 2025, 2026]:
        output["end_of_season_venue_by_penalty"][str(s)] = {
            str(lam): float(
                exp.end_fit(s, Config("log", "combined", None, lam, 0.5))[
                    1 + 2 * len(exp.teams)
                ]
            )
            for lam in [0.01, 0.1, 2, 8, 24]
        }
    c = duckdb.connect(str(ROOT / "data/bulk/basketball.duckdb"), read_only=True)
    schedule = {
        str(r[0]): {"venue_home_match": r[1], "neutral": r[2]}
        for r in c.execute(
            "select game_id,venue_id=home_venue_id,neutral_site from espn_schedule where season in (2025,2026)"
        ).fetchall()
    }
    c.close()
    for s, stage in [(2025, "validation"), (2026, "test")]:
        d = exp.prepared(s)
        gs = d["games"]
        z = np.load(data / (stage + "_predictions.npz"))
        pp = z[cfg.key] if cfg.key in z.files else None
        pace_key = json.loads(
            (ROOT / "modeling/results/pace_v0/selection.json").read_text()
        )["selected"]["key"]
        records = json.loads(
            (ROOT / "data/modeling/pace_v0" / f"{stage}_predictions.json").read_text()
        )
        pace = {
            r["game_id"]: r["prediction"] for r in records if r["model"] == pace_key
        }
        n = np.array([pace[g["game_id"]] for g in gs])
        y = np.array([[g[k + "_points"] for k in ["home", "away"]] for g in gs])
        err = n * (pp[:, 0] - pp[:, 1]) - (y[:, 0] - y[:, 1])
        venue = np.empty(len(gs))
        pred = np.empty_like(pp)
        beta = None
        for day in sorted(set(d["days"])):
            beta = exp.fit_at(s, day, cfg, beta)
            ids = np.flatnonzero(d["days"] == day)
            pred.reshape(-1)[ids] = np.exp(d["x"][ids] @ beta)
            venue[ids[::2] // 2] = beta[1 + 2 * len(exp.teams)]
        assert np.allclose(pred, pp, atol=1e-8)
        cn = np.array(
            [[g[k + "_possessions"] or 0 for k in ["home", "away"]] for g in gs]
        )
        valid = np.array([g["eligible"] for g in gs])
        mean_n = cn.mean(axis=1)
        components = {
            "conditional_efficiency": (cn * pp)[:, 0]
            - (cn * pp)[:, 1]
            - (y[:, 0] - y[:, 1]),
            "pace_conversion": (n - mean_n) * (pp[:, 0] - pp[:, 1]),
            "equal_possession_assumption": -0.5
            * (cn[:, 0] - cn[:, 1])
            * pp.sum(axis=1),
        }
        assert np.allclose(sum(components.values())[valid], err[valid])
        nohome = pp * np.exp(
            np.stack(
                [
                    -venue * (1 - np.array([g["neutral"] for g in gs])),
                    venue * (1 - np.array([g["neutral"] for g in gs])),
                ],
                axis=1,
            )
        )
        contribution = n * ((pp[:, 0] - pp[:, 1]) - (nohome[:, 0] - nohome[:, 1]))

        def subset(fn):
            ix = np.array([bool(fn(g)) for g in gs])
            return {
                "games": int(ix.sum()),
                "margin_bias": float(err[ix].mean()),
                "venue_beta": float(venue[ix].mean()),
                "venue_points": float(contribution[ix].mean()),
                "observed_margin": float((y[:, 0] - y[:, 1])[ix].mean()),
                "predicted_team_margin_without_venue": float(
                    (n * (nohome[:, 0] - nohome[:, 1]))[ix].mean()
                ),
            }

        result = {
            "decomposition": {k: float(v[valid].mean()) for k, v in components.items()},
            "slices": {
                name: subset(fn)
                for name, fn in {
                    "all": lambda g: True,
                    "home": lambda g: not g["neutral"],
                    "neutral": lambda g: g["neutral"],
                    "conference_home": lambda g: g["conference"] and not g["neutral"],
                    "nonconference_home": lambda g: not g["conference"]
                    and not g["neutral"],
                    "verified_home_arena": lambda g: not g["neutral"]
                    and schedule[g["game_id"]]["venue_home_match"],
                    "strict": lambda g: g["tier"] == "strict",
                }.items()
            },
            "monthly": {
                m: subset(
                    lambda g, m=m: (EPOCH + timedelta(days=g["day"])).strftime("%m")
                    == m
                )
                for m in ["11", "12", "01", "02", "03", "04"]
            },
        }
        output[str(s)] = result
    write_json(HERE / "results/diagnosis.json", output)
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
