"""One-time chronological 2027 comparison of the locked structural fix and v0."""
import os

os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["VECLIB_MAXIMUM_THREADS"] = "1"
from collections import defaultdict
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import sys

import duckdb
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from data import ROOT, EPOCH, sha, write_json
from model import Config, EfficiencyExperiment, OBSERVATION_LAG_DAYS
from evaluate import evaluate, mask, observed
from combine_pace import score_metrics
from model_v1 import DebiasedEfficiency

sys.path.insert(0, str(ROOT / "modeling"))
from pace import Config as PaceConfig, PaceExperiment
from features_asof import make_features, validated_shares

DEST = ROOT / "data/modeling/efficiency_bias_v1"


def paired_blocks(games, truth, old, new, seed=20261230, replicates=5000):
    weeks = defaultdict(list)
    for i, g in enumerate(games):
        weeks[(g["day"] + 3) // 7].append(i)
    groups = list(weeks.values())
    error_old = old - truth
    error_new = new - truth
    measures = {
        "old_bias": error_old,
        "new_bias": error_new,
        "bias_change": error_new - error_old,
        "mae_change": np.abs(error_new) - np.abs(error_old),
        "mse_change": error_new**2 - error_old**2,
    }
    draw = np.random.default_rng(seed).integers(
        0, len(groups), (replicates, len(groups))
    )
    sizes = np.array([len(ix) for ix in groups])
    result = {
        "weeks": len(groups),
        "games": len(games),
        "unit": "paired UTC calendar-week blocks",
    }
    for name, values in measures.items():
        sums = np.array([values[ix].sum() for ix in groups])
        estimates = sums[draw].sum(axis=1) / sizes[draw].sum(axis=1)
        result[name] = {
            "estimate": float(values.mean()),
            "low": float(np.quantile(estimates, 0.025)),
            "high": float(np.quantile(estimates, 0.975)),
        }
    # Absolute signed-bias improvement differs from mean absolute prediction error.
    old_sums = np.array([error_old[ix].sum() for ix in groups])
    new_sums = np.array([error_new[ix].sum() for ix in groups])
    delta = np.abs(new_sums[draw].sum(axis=1) / sizes[draw].sum(axis=1)) - np.abs(
        old_sums[draw].sum(axis=1) / sizes[draw].sum(axis=1)
    )
    result["absolute_bias_change"] = {
        "estimate": float(abs(error_new.mean()) - abs(error_old.mean())),
        "low": float(np.quantile(delta, 0.025)),
        "high": float(np.quantile(delta, 0.975)),
    }
    return result


def build_pace(protocol):
    old = json.loads((ROOT / "data/modeling/pace_v0/features.json").read_text())
    labels = json.loads((DEST / "pace_labels.json").read_text())
    player = protocol["player_source"]
    path = ROOT / player["path"]
    if sha(path) != player["sha256"]:
        raise ValueError("Player source changed")
    c = duckdb.connect()
    c.read_parquet(str(path)).create_view("p")
    q = c.execute(
        "select cast(game_id as varchar),team_id,athlete_id,minutes,did_not_play from p"
    )
    grouped = defaultdict(list)
    for gid, tid, aid, minutes, dnp in q.fetchall():
        grouped[(gid, tid)].append(
            {"athlete_id": aid, "minutes": minutes, "did_not_play": dnp}
        )
    c.close()
    shares = {}
    reasons = defaultdict(int)
    for g in labels:
        for side in ["home", "away"]:
            key = (g["game_id"], g[side + "_id"])
            players = grouped.get(key, [])
            if not players:
                reasons["missing_player_box"] += 1
                continue
            value, reason = validated_shares(
                players, 40 + 5 * max(0, int(g["status_period"]) - 2)
            )
            if reason:
                reasons[reason] += 1
            else:
                shares[key] = value
    new = make_features(labels, shares)
    spec = json.loads((ROOT / "modeling/configs/pace_v0.json").read_text())
    selected = json.loads(
        (ROOT / "modeling/results/pace_v0/selection.json").read_text()
    )["selected"]
    exp = PaceExperiment(
        [g for g in old + new if g["in_scope"]],
        spec["baseline_prior"],
        spec["baseline_penalty"],
        spec["context_penalty"],
    )
    cfg = PaceConfig(**selected["config"])
    pred, _ = exp.replay(2027, cfg)
    gs = exp.prepared(2027, cfg.variant, cfg.lane)["games"]
    records = [
        {
            "game_id": g["game_id"],
            "home_id": str(g["home_id"]),
            "away_id": str(g["away_id"]),
            "day": g["day"],
            "prediction": float(p),
            "target": g["target"],
        }
        for g, p in zip(gs, pred)
    ]
    write_json(DEST / "fresh_pace_predictions.json", records)
    return {g["game_id"]: g for g in records}, {
        "config": cfg.to_dict(),
        "valid_player_team_games": len(shares),
        "invalid_player_box_reasons": dict(reasons),
    }


def main():
    out = HERE / "results/fresh_comparison.json"
    if out.exists():
        raise ValueError(
            "Fresh period already evaluated; do not overwrite or tune on it"
        )
    protocol_path = HERE / "results/protocol.json"
    p = json.loads(protocol_path.read_text())
    for path, digest in p["source_hashes"].items():
        if sha(ROOT / path) != digest:
            raise ValueError("Locked code changed: " + path)
    if (
        sha(ROOT / "data/modeling/efficiency_v0/games.json")
        != p["historical_games_sha256"]
    ):
        raise ValueError("Historical efficiency inputs changed")
    if (
        sha(ROOT / "data/modeling/pace_v0/features.json")
        != p["historical_pace_features_sha256"]
    ):
        raise ValueError("Historical pace inputs changed")
    audit = json.loads((HERE / "results/fresh_data_audit.json").read_text())
    if (
        audit["processing_errors"]
        or sha(DEST / "games.json") != audit["games_sha256"]
        or sha(DEST / "pace_labels.json") != audit["pace_labels_sha256"]
    ):
        raise ValueError("Invalid fresh build")
    manifest = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "protocol_sha256": sha(protocol_path),
        "evaluator_sha256": sha(__file__),
        "fresh_games_sha256": audit["games_sha256"],
        "data_audit_sha256": sha(HERE / "results/fresh_data_audit.json"),
    }
    mp = HERE / "results/fresh_run_manifest.json"
    if mp.exists():
        raise ValueError(
            "Fresh replay has already started; inspect existing run before proceeding"
        )
    write_json(mp, manifest)
    old = json.loads((ROOT / "data/modeling/efficiency_v0/games.json").read_text())
    new = json.loads((DEST / "games.json").read_text())
    all_games = [
        g
        for g in old + new
        if g["in_scope"]
        and g["day"] is not None
        and "invalid_start_time" not in g["reasons"]
    ]
    cfg = Config(**p["efficiency_config"])
    base = EfficiencyExperiment(all_games)
    fixed = DebiasedEfficiency(all_games, p["mode"])
    old_ppp, _ = base.replay(2027, cfg)
    new_ppp, _ = fixed.replay(2027, cfg)
    games = base.prepared(2027)["games"]
    pace, pace_audit = build_pace(p)
    n = []
    for g in games:
        r = pace[g["game_id"]]
        if any(g[k] != r[k] for k in ["home_id", "away_id", "day"]):
            raise ValueError("Pace identity/date mismatch")
        if (
            g["eligible"]
            and abs((g["home_possessions"] + g["away_possessions"]) / 2 - r["target"])
            > 1e-9
        ):
            raise ValueError("Exposure mismatch")
        n.append(r["prediction"])
    n = np.array(n)
    old_score = old_ppp * n[:, None]
    new_score = new_ppp * n[:, None]
    truth = np.array(
        [
            [
                g[s + "_points"] if g[s + "_points"] is not None else np.nan
                for s in ["home", "away"]
            ]
            for g in games
        ]
    )
    scoremask = np.isfinite(truth).all(axis=1)
    gs = [g for g, ok in zip(games, scoremask) if ok]

    def margin(a):
        return a[:, 0] - a[:, 1]

    output = {
        "evaluated_at_utc": datetime.now(timezone.utc).isoformat(),
        "protocol_sha256": sha(protocol_path),
        "coverage": audit,
        "pace": pace_audit,
        "model_scope_games": len(games),
        "score_games": int(scoremask.sum()),
        "score_games_without_usable_exposure": sum(not g["eligible"] for g in gs),
        "baseline": {
            "efficiency_strict": evaluate(games, old_ppp),
            "efficiency_estimated": evaluate(games, old_ppp, "estimated"),
            "scores": score_metrics(truth[scoremask], old_score[scoremask]),
        },
        "fixed": {
            "efficiency_strict": evaluate(games, new_ppp),
            "efficiency_estimated": evaluate(games, new_ppp, "estimated"),
            "scores": score_metrics(truth[scoremask], new_score[scoremask]),
        },
        "margin_comparison": paired_blocks(
            gs,
            margin(truth[scoremask]),
            margin(old_score[scoremask]),
            margin(new_score[scoremask]),
            replicates=p["bootstrap"]["replicates"],
            seed=p["bootstrap"]["seed"],
        ),
        "slices": {},
    }
    filters = {
        "neutral": lambda g: bool(g["neutral"]),
        "conference_home": lambda g: g["conference"] and not g["neutral"],
        "nonconference_home": lambda g: not g["conference"] and not g["neutral"],
        "strict": lambda g: g["tier"] == "strict",
        "estimated": lambda g: g["tier"] == "estimated",
        "unavailable": lambda g: g["tier"] == "unavailable",
        "November": lambda g: (EPOCH + timedelta(days=g["day"])).month == 11,
        "December": lambda g: (EPOCH + timedelta(days=g["day"])).month == 12,
    }
    for name, fn in filters.items():
        ix = scoremask & np.array([bool(fn(g)) for g in games])
        subset = [g for g, ok in zip(games, ix) if ok]
        output["slices"][name] = {
            "baseline": score_metrics(truth[ix], old_score[ix]),
            "fixed": score_metrics(truth[ix], new_score[ix]),
        }
        if len(subset):
            output["slices"][name]["margin_comparison"] = paired_blocks(
                subset,
                margin(truth[ix]),
                margin(old_score[ix]),
                margin(new_score[ix]),
                replicates=p["bootstrap"]["replicates"],
                seed=p["bootstrap"]["seed"],
            )
    b = output["baseline"]["scores"]["regulation_home_margin"]
    f = output["fixed"]["scores"]["regulation_home_margin"]
    output["decision"] = {
        "absolute_bias_reduced": abs(f["bias"]) < abs(b["bias"]),
        "margin_mae_not_increased": f["mae"] <= b["mae"],
        "mae_improvement_interval_below_zero": output["margin_comparison"][
            "mae_change"
        ]["high"]
        < 0,
        "warning": "Early-season follow-up; few conference games and few independent calendar-week blocks. No post-test calibration or model selection.",
    }
    np.savez_compressed(
        DEST / "fresh_predictions.npz",
        game_ids=np.array([g["game_id"] for g in games]),
        old_ppp=old_ppp,
        new_ppp=new_ppp,
        pace=n,
        old_score=old_score,
        new_score=new_score,
        truth=truth,
    )
    output["prediction_sha256"] = sha(DEST / "fresh_predictions.npz")
    day = max(g["day"] for g in games) + OBSERVATION_LAG_DAYS
    artifact = fixed.export(2027, day, cfg)
    artifact["protocol_sha256"] = sha(protocol_path)
    write_json(HERE / "results/candidate_model.json", artifact)
    write_json(out, output)
    for path, digest in p["source_hashes"].items():
        if sha(ROOT / path) != digest:
            raise ValueError("Code changed during fresh replay")
    print(
        json.dumps(
            {
                k: output[k]
                for k in [
                    "model_scope_games",
                    "score_games",
                    "baseline",
                    "fixed",
                    "margin_comparison",
                    "decision",
                ]
            },
            indent=2,
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
