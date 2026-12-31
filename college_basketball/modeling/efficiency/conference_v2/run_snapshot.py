"""Score an immutable pilot or the fixed confirmation period; never change defaults."""
import os

os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["VECLIB_MAXIMUM_THREADS"] = "1"
import argparse
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import sys

import duckdb
import numpy as np

from common import HERE, ROOT, EPOCH, sha, write_json, load_protocol, snapshot_paths
from routing import combine, validate_bundle
from validation import decision

sys.path.insert(0, str(HERE.parent))
from model import Config, EfficiencyExperiment, OBSERVATION_LAG_DAYS
from evaluate import evaluate
from combine_pace import score_metrics

sys.path.insert(0, str(HERE.parent / "bias_v1"))
from model_v1 import DebiasedEfficiency
from evaluate_fresh import paired_blocks

sys.path.insert(0, str(ROOT / "modeling"))
from features_asof import make_features, validated_shares
from pace import Config as PaceConfig, PaceExperiment


def margins(a):
    return a[:, 0] - a[:, 1]


def comparison(games, y, old, new, protocol):
    if not games:
        return None
    r = paired_blocks(
        games,
        y,
        old,
        new,
        seed=protocol["bootstrap"]["seed"],
        replicates=protocol["bootstrap"]["replicates"],
    )
    if r["weeks"] < 2:
        for value in r.values():
            if isinstance(value, dict) and "low" in value:
                value["low"] = value["high"] = None
        r[
            "interval_status"
        ] = "Not estimable: only one calendar-week block. Point differences are descriptive."
    else:
        r[
            "interval_status"
        ] = "Approximate paired calendar-week bootstrap; pilot intervals cannot trigger promotion."
    return r


def player_shares(source, labels):
    path = ROOT / source["path"]
    if sha(path) != source["sha256"]:
        raise ValueError("Player asset changed")
    c = duckdb.connect()
    c.read_parquet(str(path)).create_view("players")
    groups = defaultdict(list)
    for gid, tid, aid, mins, dnp in c.execute(
        "select cast(game_id as varchar),team_id,athlete_id,minutes,did_not_play from players"
    ).fetchall():
        groups[(gid, tid)].append(
            {"athlete_id": aid, "minutes": mins, "did_not_play": dnp}
        )
    c.close()
    shares = {}
    reasons = defaultdict(int)
    for g in labels:
        for side in ["home", "away"]:
            key = (g["game_id"], g[side + "_id"])
            players = groups.get(key, [])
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
    return shares, dict(reasons)


def pace_predictions(protocol, manifest, dest):
    historical = json.loads(
        (ROOT / protocol["history"]["pace_2024_2026_features"]).read_text()
    )
    old_labels = json.loads(
        (ROOT / protocol["history"]["pace_2027_labels"]).read_text()
    )
    new_labels = json.loads((dest / "pace_labels.json").read_text())
    old_ids = {g["game_id"] for g in old_labels}
    if old_ids & {g["game_id"] for g in new_labels}:
        raise ValueError("Fresh games overlap history")
    past_shares, past_errors = player_shares(
        protocol["historical_player_source"], old_labels
    )
    player = next(s for s in manifest["sources"] if s["dataset"] == "player_boxes")
    new_shares, new_errors = player_shares(player, new_labels)
    if past_shares.keys() & new_shares.keys():
        raise ValueError("Historical player shares would be overwritten")
    features = make_features(old_labels + new_labels, {**past_shares, **new_shares})
    spec = json.loads((ROOT / "modeling/configs/pace_v0.json").read_text())
    selected = json.loads(
        (ROOT / "modeling/results/pace_v0/selection.json").read_text()
    )["selected"]["config"]
    exp = PaceExperiment(
        [g for g in historical + features if g["in_scope"]],
        spec["baseline_prior"],
        spec["baseline_penalty"],
        spec["context_penalty"],
    )
    cfg = PaceConfig(**selected)
    pred, _ = exp.replay(2027, cfg)
    games = exp.prepared(2027, cfg.variant, cfg.lane)["games"]
    result = {
        g["game_id"]: {
            "day": g["day"],
            "home_id": str(g["home_id"]),
            "away_id": str(g["away_id"]),
            "prediction": float(v),
            "target": g["target"],
        }
        for g, v in zip(games, pred)
    }
    return result, {
        "config": cfg.to_dict(),
        "historical_player_errors": past_errors,
        "new_player_errors": new_errors,
        "new_valid_player_team_games": len(new_shares),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--name", required=True)
    a = ap.parse_args()
    p = load_protocol()
    dest, out = snapshot_paths(a.name)
    if (out / "comparison.json").exists() or (out / "run_manifest.json").exists():
        raise ValueError(
            "Snapshot replay already started or finished; refusing overwrite"
        )
    manifest = json.loads((out / "snapshot_manifest.json").read_text())
    audit = json.loads((out / "data_audit.json").read_text())
    if manifest["protocol_sha256"] != sha(HERE / "protocol.json") or audit[
        "snapshot_manifest_sha256"
    ] != sha(out / "snapshot_manifest.json"):
        raise ValueError("Snapshot contract changed")
    if audit["processing_errors"]:
        raise ValueError("Unresolved data processing errors")
    for name, key in [
        ("games.json", "games_sha256"),
        ("pace_labels.json", "pace_labels_sha256"),
    ]:
        if sha(dest / name) != audit[key]:
            raise ValueError("Fresh input changed")
    for s in manifest["sources"]:
        if sha(ROOT / s["path"]) != s["sha256"]:
            raise ValueError("Snapshot asset changed")
    write_json(
        out / "run_manifest.json",
        {
            "started_at_utc": datetime.now(timezone.utc).isoformat(),
            "protocol_sha256": sha(HERE / "protocol.json"),
            "evaluator_sha256": sha(__file__),
            "common_sha256": sha(HERE / "common.py"),
            "data_audit_sha256": sha(out / "data_audit.json"),
        },
    )
    old = json.loads((ROOT / p["history"]["efficiency_v0_games"]).read_text())
    historical = json.loads((ROOT / p["history"]["efficiency_2027_games"]).read_text())
    new = json.loads((dest / "games.json").read_text())
    old_ids = {g["game_id"] for g in old + historical}
    new_ids = {g["game_id"] for g in new}
    if old_ids & new_ids:
        raise ValueError("Previously inspected games entered test")
    all_games = [
        g
        for g in old + historical + new
        if g["in_scope"]
        and g["day"] is not None
        and "invalid_start_time" not in g["reasons"]
    ]
    if len({g["game_id"] for g in all_games}) != len(all_games):
        raise ValueError("Duplicate model game identity")
    cfg = Config(**p["baseline_config"])
    base = EfficiencyExperiment(all_games)
    fixed = DebiasedEfficiency(all_games, p["corrected_mode"])
    b, _ = base.replay(2027, cfg)
    c, _ = fixed.replay(2027, cfg)
    gs = base.prepared(2027)["games"]
    ix = np.array([g["game_id"] in new_ids for g in gs])
    games = [g for g, ok in zip(gs, ix) if ok]
    baseline_ppp, corrected_ppp = b[ix], c[ix]
    hybrid_ppp, route = combine(games, baseline_ppp, corrected_ppp)
    pace, pace_audit = pace_predictions(p, manifest, dest)
    n = []
    for g in games:
        q = pace[g["game_id"]]
        if any(g[k] != q[k] for k in ["day", "home_id", "away_id"]):
            raise ValueError("Pace identity/date mismatch")
        if (
            g["eligible"]
            and abs((g["home_possessions"] + g["away_possessions"]) / 2 - q["target"])
            > 1e-9
        ):
            raise ValueError("Pace denominator mismatch")
        n.append(q["prediction"])
    n = np.array(n)
    baseline = baseline_ppp * n[:, None]
    hybrid = hybrid_ppp * n[:, None]
    if not np.array_equal(baseline[~route], hybrid[~route]):
        raise AssertionError("Unrouted score changed")
    truth = np.array(
        [
            [
                g[s + "_points"] if g[s + "_points"] is not None else np.nan
                for s in ["home", "away"]
            ]
            for g in games
        ]
    )
    valid = np.isfinite(truth).all(axis=1)
    output = {
        "evaluated_at_utc": datetime.now(timezone.utc).isoformat(),
        "through_utc": manifest["through_utc"],
        "protocol_sha256": sha(HERE / "protocol.json"),
        "coverage": audit,
        "pace": pace_audit,
        "games": len(games),
        "score_games": int(valid.sum()),
        "routed_games": int((route & valid).sum()),
        "unchanged_games": int((~route & valid).sum()),
        "unrouted_predictions_exactly_equal": True,
        "history_overlap": 0,
        "baseline": {
            "scores": score_metrics(truth[valid], baseline[valid]),
            "strict_efficiency": evaluate(games, baseline_ppp),
        },
        "hybrid": {
            "scores": score_metrics(truth[valid], hybrid[valid]),
            "strict_efficiency": evaluate(games, hybrid_ppp),
        },
        "all_margin_comparison": comparison(
            [g for g, ok in zip(games, valid) if ok],
            margins(truth[valid]),
            margins(baseline[valid]),
            margins(hybrid[valid]),
            p,
        ),
        "slices": {},
    }
    for key, selected in {
        "corrected": route,
        "unchanged": ~route,
        "neutral": np.array([bool(g["neutral"]) for g in games]),
        "different_conference_home": np.array(
            [not g["conference"] and not g["neutral"] for g in games]
        ),
        "missing_exposure": np.array([not g["eligible"] for g in games]),
    }.items():
        keep = valid & selected
        subset = [g for g, ok in zip(games, keep) if ok]
        output["slices"][key] = {
            "games": len(subset),
            "baseline": score_metrics(truth[keep], baseline[keep]),
            "hybrid": score_metrics(truth[keep], hybrid[keep]),
            "margin_comparison": comparison(
                subset,
                margins(truth[keep]),
                margins(baseline[keep]),
                margins(hybrid[keep]),
                p,
            ),
        }
    routed = output["slices"]["corrected"]
    ci = routed["margin_comparison"]
    observed_dates = [
        date.fromisoformat(s["upstream_updated_at"][:10]) - timedelta(days=1)
        for s in manifest["sources"]
    ]
    complete_through = min(
        [date.fromisoformat(manifest["through_utc"]), *observed_dates]
    ).isoformat()
    rb = routed["baseline"]["regulation_home_margin"]
    rh = routed["hybrid"]["regulation_home_margin"]
    if not routed["games"]:
        # Empty slices have no measured error; do not feed null metrics into a comparison.
        rb = rh = {"bias": 0.0, "mae": 0.0}
    promotion_ci = ci if ci and ci["mae_change"]["high"] is not None else None
    report = decision(
        p,
        complete_through,
        [g for g, ok in zip(games, valid) if ok],
        route[valid],
        rb,
        rh,
        promotion_ci,
    )
    report["source_complete_through_utc"] = complete_through
    report["aggregate_mae_not_increased"] = (
        output["hybrid"]["scores"]["regulation_home_margin"]["mae"]
        <= output["baseline"]["scores"]["regulation_home_margin"]["mae"]
    )
    report["uncompleted_in_scope"] = len(audit["uncompleted_in_scope"])
    if not report["aggregate_mae_not_increased"] or audit["uncompleted_in_scope"]:
        report["eligible_for_promotion"] = False
    output["decision"] = report
    np.savez_compressed(
        dest / "predictions.npz",
        game_ids=np.array([g["game_id"] for g in games]),
        baseline_ppp=baseline_ppp,
        corrected_ppp=corrected_ppp,
        hybrid_ppp=hybrid_ppp,
        route=route,
        pace=n,
        baseline_scores=baseline,
        hybrid_scores=hybrid,
        truth=truth,
    )
    output["predictions_sha256"] = sha(dest / "predictions.npz")
    cut = max(g["day"] for g in gs) + OBSERVATION_LAG_DAYS
    bundle = {
        "version": "efficiency_conference_v2",
        "protocol_sha256": sha(HERE / "protocol.json"),
        "baseline": base.export(2027, cut, cfg),
        "corrected": fixed.export(2027, cut, cfg),
        "promotion_status": report["status"],
        "default_changed": False,
    }
    validate_bundle(bundle)
    write_json(out / "candidate_bundle.json", bundle)
    load_protocol()
    write_json(out / "comparison.json", output)
    print(
        json.dumps(
            {
                k: output[k]
                for k in [
                    "games",
                    "score_games",
                    "routed_games",
                    "unchanged_games",
                    "baseline",
                    "hybrid",
                    "decision",
                ]
            },
            indent=2,
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
