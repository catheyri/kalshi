"""Join locked historical pace and efficiency forecasts, without refitting either.

The product is a plug-in regulation score mean, not a calibrated distribution.
Never use the season-end model artifacts to predict games earlier that season.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

import numpy as np

from data import HERE, ROOT, sha, write_json
from evaluate import metric


def score_metrics(points, predicted):
    return {
        "games": len(points),
        "team_points": metric(points, predicted),
        "regulation_total": metric(points.sum(axis=1), predicted.sum(axis=1)),
        "regulation_home_margin": metric(
            points[:, 0] - points[:, 1], predicted[:, 0] - predicted[:, 1]
        ),
    }


def combine(games, pace_rows, ppp, expected_key):
    selected = [p for p in pace_rows if p["model"] == expected_key]
    pace = {p["game_id"]: p for p in selected}
    if len(pace) != len(selected):
        raise ValueError("Duplicate pace forecast identity")
    if set(pace) != {g["game_id"] for g in games}:
        raise ValueError("Pace and efficiency prediction populations differ")
    if ppp.shape != (len(games), 2) or not np.isfinite(ppp).all() or np.any(ppp <= 0):
        raise ValueError("Invalid efficiency forecasts")
    n = []
    for g in games:
        p = pace[g["game_id"]]
        if (
            str(p["home_id"]) != g["home_id"]
            or str(p["away_id"]) != g["away_id"]
            or p["season"] != g["season"]
            or p["day"] != g["day"]
        ):
            raise ValueError("Pace/efficiency identity or date mismatch")
        if not np.isfinite(p["prediction"]) or p["prediction"] <= 0:
            raise ValueError("Invalid pace forecast")
        if (
            g["eligible"]
            and abs((g["home_possessions"] + g["away_possessions"]) / 2 - p["target"])
            > 1e-9
        ):
            raise ValueError("Pace and efficiency exposure labels disagree")
        n.append(p["prediction"])
    return ppp * np.array(n)[:, None]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--efficiency", type=Path, default=HERE / "results/v0")
    ap.add_argument("--pace", type=Path, default=HERE.parent / "results/pace_v0")
    ap.add_argument(
        "--pace-predictions",
        type=Path,
        default=ROOT / "data/modeling/pace_v0/test_predictions.json",
    )
    a = ap.parse_args()
    destination = a.efficiency / "pace_integration.json"
    if destination.exists():
        raise ValueError("Integration already exists; refusing to overwrite")
    ec = json.loads((a.efficiency / "test_completed.json").read_text())
    pp_path, games_path = ROOT / ec["predictions_path"], ROOT / ec["games_path"]
    if (
        sha(pp_path) != ec["predictions_sha256"]
        or sha(games_path) != ec["games_sha256"]
    ):
        raise ValueError("Efficiency predictions or data changed")
    es = json.loads((a.efficiency / "selection.json").read_text())
    er = json.loads((a.efficiency / "test_results.json").read_text())
    ps = json.loads((a.pace / "selection.json").read_text())
    pr = json.loads((a.pace / "test_results.json").read_text())
    if er["selection_sha256"] != sha(a.efficiency / "selection.json") or pr[
        "selection_sha256"
    ] != sha(a.pace / "selection.json"):
        raise ValueError("A locked selection changed")
    efficiency_key, pace_key = es["selected"]["key"], ps["selected"]["key"]
    if er["selected_key"] != efficiency_key or pr["selected_key"] != pace_key:
        raise ValueError("Selected model identities disagree")
    inputs = {
        "pace_predictions": sha(a.pace_predictions),
        "pace_selection": sha(a.pace / "selection.json"),
        "efficiency_predictions": sha(pp_path),
        "efficiency_selection": sha(a.efficiency / "selection.json"),
        "integration_source": sha(__file__),
    }
    pace_rows = json.loads(a.pace_predictions.read_text())
    records = json.loads(games_path.read_text())
    games_by_id = {g["game_id"]: g for g in records}
    z = np.load(pp_path, allow_pickle=False)
    games = [games_by_id[gid] for gid in z["game_ids"].tolist()]
    y = np.array(
        [
            [
                g[s + "_points"] if g[s + "_points"] is not None else np.nan
                for s in ["home", "away"]
            ]
            for g in games
        ]
    )
    usable_scores = np.isfinite(y).all(axis=1)
    strict = usable_scores & np.array(
        [g["eligible"] and g["tier"] == "strict" for g in games]
    )
    outputs = {}
    for key in [efficiency_key, "league", "unadjusted_offense_defense"]:
        pred = combine(games, pace_rows, z[key], pace_key)
        outputs[key] = {
            "all_reconciled_regulation_scores": score_metrics(
                y[usable_scores], pred[usable_scores]
            ),
            "strict_exposure_games": score_metrics(y[strict], pred[strict]),
        }
    selected_ppp = z[efficiency_key]
    pace_by_id = {p["game_id"]: p for p in pace_rows if p["model"] == pace_key}
    actual_n = np.array(
        [
            ((g["home_possessions"] or 0) + (g["away_possessions"] or 0)) / 2
            for g in games
        ]
    )
    predicted_n = np.array([pace_by_id[g["game_id"]]["prediction"] for g in games])
    actual_ppp = np.array(
        [
            [
                g[s + "_points"] / g[s + "_possessions"] if g["eligible"] else np.nan
                for s in ["home", "away"]
            ]
            for g in games
        ]
    )
    correlation = float(
        np.corrcoef(
            (actual_n - predicted_n)[strict],
            (actual_ppp - selected_ppp).sum(axis=1)[strict],
        )[0, 1]
    )
    if inputs["pace_predictions"] != sha(a.pace_predictions):
        raise ValueError("Pace forecasts changed during integration")
    write_json(
        destination,
        {
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "input_hashes": inputs,
            "pace_model": pace_key,
            "efficiency_model": efficiency_key,
            "evaluation_status": er["evaluation_status"],
            "models": outputs,
            "pace_error_vs_combined_ppp_error_correlation_strict": correlation,
            "score_label_games_without_usable_exposure": int(
                (usable_scores & ~np.array([g["eligible"] for g in games])).sum()
            ),
            "scope": "Historical pregame regulation score means. OT games contribute regulation scores; overtime scoring is not forecast.",
            "limitation": "Uses E[N] times E[PPP], omitting their covariance; no moneyline, total probabilities or market profitability claim. Estimated counts share denominator error with efficiency.",
        },
    )
    print(json.dumps(outputs[efficiency_key], indent=2))


if __name__ == "__main__":
    main()
