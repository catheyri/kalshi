from joint_support import *


def main():
    if (HERE / "protocol.json").exists():
        raise RuntimeError("Already locked")
    paths = [
        HERE.parent / "game_state_v1/simulator.py",
        HERE.parent / "game_state_v1/results/distribution_shape.json",
        HERE.parent / "tail_distribution_v1/results/artifact_manifest.json",
        ROOT / "data/modeling/combined_v1/predictions.npz",
        ROOT / "data/modeling/combined_v1/panel.json",
        HERE.parent / "defaults/weights/pregame.npz",
    ]
    write(
        HERE / "protocol.json",
        dict(
            created_at_utc=now(),
            seed=SEED,
            training="All 5708 eligible 2025 archived as-of standardized two-team residual rows. Cholesky-whiten with each game covariance, then subtract donor-bank coordinate means exactly as the existing empirical simulator.",
            evaluation="All eligible 2026 archived combined p1e1u1 forecasts. Previously inspected season and hybrid marginal preference informed by prior 2026 results; no pristine holdout or promotion claim.",
            models=NAMES,
            copula="Existing parametric alternatives are marginals only. Couple them with the forecast-specific Gaussian total/margin copula, including a hybrid skew-normal total / Student-t margin. This is NOT a multivariate Student-t copula test.",
            empirical="Enumerate every paired donor once (no Monte Carlo error), recolor by each forecast Cholesky, preserve paired home/away errors. Raw empirical candidate exactly matches the existing sampler distribution.",
            regularization="Also test a fixed 95% empirical / 5% current-normal mixture to avoid zero-probability events outside a finite donor bank. Fixed now, never tuned on test scores.",
            controls="Fitted normal separates location/scale from shape. empirical_gaussian and empirical_independent have exactly the same mixed empirical marginals, isolating dependence from marginal calibration.",
            tails=ALPHAS,
            primary=[
                "Average four-cell joint log loss over the nine total/spread line pairs",
                "Nine-cell joint log loss at the 5% marginal thresholds",
                "Marginal tail log loss at 5% and 1%",
            ],
            tail_partitions="For each alpha, normal-model lower/upper marginal thresholds define low/central/high total x low/central/high margin (9 cells). Score all games; report four corner events, both extreme, and either extreme.",
            joint_lines="Half-point lines at forecast total + {-15,0,15} points crossed with forecast home margin + {-10,0,10} points. Four outcomes per pair, all scored. Synthetic lines, not historical market odds.",
            scores="Multicategory log loss and Brier, binary tail log loss and Brier, observed vs expected event counts; paired 2500 calendar-week bootstrap. Raw zero-probability observed outcomes have infinite exact log loss; separately report 1e-12-floored diagnostic scores and zero counts for numerical summaries.",
            slices="Conference/nonconference, neutral, estimated, and absolute expected-margin bins <=5, 5-15, >15; diagnostics only.",
            default_policy="Do not change defaults; evaluate coherent joint outcomes first. No tuning on 2026 outcomes or empirical mixture weight search.",
            scope="Continuous pregame REGULATION scores, not live states, final-score OT settlement, or betting returns.",
            files={str(p.relative_to(ROOT)): sha(p) for p in paths},
        ),
    )
    print("Locked joint sampler comparison", flush=True)


if __name__ == "__main__":
    main()
