"""Package already-evaluated defaults; never fit, tune, or rewrite an experiment."""
from pathlib import Path
import hashlib
import json
from datetime import datetime, timezone
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def read(path):
    return json.loads(path.read_text())


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main():
    if (HERE / "registry.json").exists():
        raise RuntimeError("Release already exists; create a new version instead")
    assets = HERE / "weights"
    assets.mkdir(parents=True, exist_ok=True)
    sources = {}

    def source(relative):
        path = ROOT / relative
        sources[relative] = sha(path)
        return path

    # These files are derived weights/forecasts, not raw data or credentials.
    bundle = read(source("data/modeling/live_v1/frozen.json"))
    bundle["in_game_efficiency_prior_possessions"] = 0
    (assets / "live.json").write_text(json.dumps(bundle, indent=2) + "\n")
    with np.load(source("data/modeling/live_v1/frozen.npz")) as original:
        arrays = {
            k: original[k]
            for k in ["hazards", "make_probability", "and_one", "pppbase"]
        }
    with np.load(source("data/modeling/live_fouls_v2/frozen.npz")) as repaired:
        arrays["hazards"] = repaired["hazards"]
    np.savez_compressed(assets / "live.npz", **arrays)
    calibration = read(source("modeling/live_fouls_v2/results/calibration.json"))

    rows = read(source("data/modeling/combined_v1/panel.json"))
    comparison = read(source("modeling/combined_v1/results/comparison.json"))
    predpath = source("data/modeling/combined_v1/predictions.npz")
    assert sha(predpath) == comparison["prediction_sha256"]
    with np.load(predpath) as z, np.load(
        source("data/modeling/combined_v1/inputs.npz")
    ) as inputs:
        np.testing.assert_array_equal(z["game_ids"], [g["game_id"] for g in rows])
        np.testing.assert_array_equal(z["game_ids"], inputs["game_ids"])
        np.savez_compressed(
            assets / "pregame.npz",
            game_ids=z["game_ids"],
            mean=z["p1e1u1_mean"],
            cov=z["p1e1u1_cov"],
            pace=inputs["pace_richer"],
            ppp=inputs["ppp_hybrid"],
            route=inputs["route"],
        )
    # Explicit whitelist: no actual scores, future possessions, or box labels.
    metadata = [
        {
            k: g[k]
            for k in [
                "game_id",
                "date",
                "day",
                "season",
                "home_id",
                "away_id",
                "home_name",
                "away_name",
            ]
        }
        for g in rows
    ]
    (assets / "pregame.json").write_text(
        json.dumps(metadata, separators=(",", ":")) + "\n"
    )
    for p in [
        "modeling/live_volume_ot_v3/results/evaluation.json",
        "modeling/live_volume_ot_v3/results/cause_audit.json",
        "modeling/live_fouls_v2/results/evaluation.json",
    ]:
        source(p)
    registry = dict(
        schema_version=1,
        release_id="cbb-defaults-2026-12-30",
        created_at_utc=datetime.now(timezone.utc).isoformat(),
        authority="User requested merging meaningful work into main and making demonstrated meaningful improvements default.",
        promotion_basis="Existing historical evidence; no new prospective confirmation claimed. Earlier prospective promotion requirements are superseded by the user's cancellation and explicit promotion request.",
        pregame=dict(
            model="combined_v1",
            variant="p1e1u1",
            pace="full_context with stable season effects and slow drift",
            efficiency="conference-only correction; v0 elsewhere",
            uncertainty="ctx0_p0_e2",
            scope="Archived historical pregame forecasts, continuous regulation scores; no current-game ingestion or final-market settlement.",
            evidence="modeling/combined_v1/report.md",
            games=len(rows),
        ),
        live=dict(
            model="live_fouls_v2",
            tag="frozen",
            calibration=calibration["parameters"],
            raw_efficiency_update=False,
            scope="Supplied as-of live states or observed prefixes; integer scores, legal bonus/free throws and repeated overtime.",
            evidence="modeling/live_fouls_v2/report.md",
            evaluation_correction="modeling/live_volume_ot_v3/report.md",
        ),
        experimental=[
            dict(
                model="live_volume_ot_v3",
                reason="Much better shot-volume components, but late/OT MAE regresses, free throws remain low, and CRPS gains are uncertain.",
            ),
            dict(
                model="observed_tempo_reference_only",
                reason="Smaller promising repair evaluated at halftime only; not validated as a whole-game replacement.",
            ),
            dict(
                model="ctx1_p0.5_e2",
                reason="Fully connected pace uncertainty did not beat selected ctx0_p0_e2 in validation.",
            ),
            dict(
                model="player_quality_foul_trouble_and_live_behavior_features",
                reason="Coarse foul-trouble and behavior features show tiny or inconsistent PPP gains; player-quality-weighted effects have not been tested.",
            ),
            dict(
                model="skew_normal_student_t_and_empirical_pregame_distributions",
                reason="Parametric marginal fit gains are small; the empirical joint alternative has no comparable promotion evaluation.",
            ),
        ],
        rejected=[
            dict(
                model="weak_or_phase_centered_live_efficiency_updates",
                reason="Removed from active candidates at the user's request: weak, shared and phase-centered variants showed no consistent meaningful advantage over update-off. Retain frozen historical evidence only.",
            ),
        ],
        superseded=[
            "flat pace v0 as the main pregame choice",
            "unconditional efficiency v0 routing",
            "live_v1 with raw scoring-based efficiency updating",
        ],
        data_policy="Retain usable games and stretches; strict/estimated possession games drive model evidence. Missing-count slice does not drive this promotion.",
        sources=sources,
        assets={str(p.relative_to(HERE)): sha(p) for p in sorted(assets.iterdir())},
        prior_experiments_immutable=True,
    )
    (HERE / "registry.json").write_text(json.dumps(registry, indent=2) + "\n")
    print(
        "Packaged",
        len(rows),
        "historical forecasts and portable live V2 weights; no fitting",
    )


if __name__ == "__main__":
    main()
