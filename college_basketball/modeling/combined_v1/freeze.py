"""Freeze the requested combination and evaluation before computing its results."""
from dependencies import *


def main():
    new(HERE / "protocol.json")
    files = [
        ROOT / "data/modeling/research_cycle_v1/games.json",
        ROOT / "data/modeling/research_cycle_v1/02_context.npz",
        ROOT / "data/modeling/efficiency_v0/games.json",
        ROOT / "data/modeling/joint_uncertainty_v1/features.npz",
        ROOT / "data/modeling/joint_uncertainty_v1/panel.json",
        ROOT / "data/modeling/joint_uncertainty_v1/comparison.npz",
        MODEL / "results/pace_v0/selection.json",
        EFF / "results/v0/selection.json",
        EFF / "results/v0/model.json",
        EFF / "conference_v2/protocol.json",
        EFF / "conference_v2/routing.py",
        EFF / "bias_v1/model_v1.py",
        EFF / "bias_v1/predict_v1.py",
        EFF / "model.py",
        EFF / "predict.py",
        CYCLE / "PROSPECTIVE_PROTOCOL.md",
        MODEL / "results/joint_uncertainty_v1/selection.json",
        MODEL / "results/research_cycle_v1/02_context/selection.json",
    ]
    for stage, season in [("validation", 2025), ("test", 2026)]:
        files += [
            ROOT / f"data/modeling/pace_v0/{stage}_predictions.json",
            ROOT
            / f"data/modeling/efficiency_v0/bias_development_paired_plus_nonconference_{season}.npz",
        ]
    indexes = [CYCLE / "ARTIFACT_INDEX.json", JOINT / "ARTIFACT_INDEX.json"]
    files += indexes
    files += [
        HERE / name
        for name in [
            "dependencies.py",
            "uncertainty.py",
            "core.py",
            "prepare.py",
            "run.py",
            "combined_statistics.py",
        ]
    ]
    protocol = {
        "version": "combined_v1",
        "locked_at_utc": now(),
        "evaluation": "Fixed-component chronological development comparison. Both seasons were previously inspected. No new tuning, fresh-holdout claim, or default promotion.",
        "history_season": 2024,
        "secondary_season": 2025,
        "primary_season": 2026,
        "pace_candidate": "2025-selected full_context; monthly drift SD 1, shrinkage 5, carryover .5, combined lane",
        "efficiency_candidate": "Original paired_plus_nonconference correction only for nonneutral same-conference games; exact v0 PPP and conditional covariance elsewhere",
        "uncertainty_candidate": "Selected ctx0_p0_e2: pooled residual covariance, no pace-rating/context term, efficiency curvature scale .02 times multiplier 2",
        "baseline": "Released flat pace v0 plus efficiency v0, with exact unchanged plug-in score means. For distribution scoring only, attach earlier-error pooled joint covariance without added rating terms. No released distribution default exists.",
        "research_references": [
            "archived original drift + efficiency v0 joint distribution",
            "archived selected uncertainty distribution on those original means",
        ],
        "score_center": "pace * PPP for all eight new combinations; no added covariance mean correction, fitted bias calibration, rounding or overtime. Variance method retains its fixed-center policy.",
        "factorial": "All eight fixed combinations of {released,richer} pace, {v0,conference-only} efficiency, and {pooled,selected} uncertainty. Requested all-three model is primary regardless of ranking.",
        "calibration": "Each mean model gets its own past pregame residuals and its own routed pregame covariance; 100-game prior, joint calibration begins in 2025, strict exposure only, same two-UTC-date lag.",
        "population": "All reconciled-score in-scope games, including estimated and unavailable possession labels; common score population for every model. Strict exposure population for pace and PPP diagnostics.",
        "primary_metric": "Average regulation total/margin Gaussian negative log density",
        "secondary_metrics": [
            "CRPS",
            "total and margin MAE/RMSE/bias",
            "50/80/90/95 coverage and widths",
            "strict pace MAE",
            "strict PPP MAE per 100 possessions",
        ],
        "subgroups": [
            "conference home",
            "nonconference home",
            "neutral",
            "first five either team",
            "both fifteen-plus",
            "strict",
            "estimated",
            "unavailable exposure",
            "calendar month",
        ],
        "bootstrap": {
            "replicates": 5000,
            "seed": 20261230,
            "blocks": "paired UTC calendar weeks",
            "interval": "descriptive 95%; no correction for previous model search",
        },
        "uncertainty_limit": "Corrected Hessian includes its nonconference parameter and venue exposure offset, excluding the fixed venue coefficient. Pair-based venue and season-start priors are conditioned on; uncertainty in those estimates is not separately propagated.",
        "default_changed": False,
        "promotion": "Not permitted from reused development evidence; preserve prior protocols and register a separate prospective combination test if warranted.",
        "artifact_indexes": [str(p.relative_to(ROOT)) for p in indexes],
        "files": {str(p.relative_to(ROOT)): sha(p) for p in files},
    }
    write(HERE / "protocol.json", protocol)
    check_protocol()
    print(
        "Locked combined-model development protocol",
        sha(HERE / "protocol.json"),
        flush=True,
    )


if __name__ == "__main__":
    main()
