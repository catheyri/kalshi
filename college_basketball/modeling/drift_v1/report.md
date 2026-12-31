# Stable team pace plus gradual drift

**Evaluation status:** 2026 was inspected in the first experiment and helped motivate this proposal. These are follow-up chronological comparisons, not a fresh untouched holdout. Settings were selected on 2025 and locked before this new 2026 replay.

Selected configuration: `combined_rotation_s1_l5_r0.5`. Monthly team-drift innovation standard deviation **1 possessions**, shrinkage **5**, prior-season carryover **0.5**; `rotation` features and `combined` training. Validation MAE **3.128**; 2026 comparison MAE **3.131**, RMSE **3.991**, on **5,157 strict-label games**.

## What changed

Each team has a season-level effect and an additional deviation that starts at zero and follows a random walk. Only those team deviations receive process variance. The league baseline and calendar/rotation coefficients are constant latent season parameters, learned jointly from all eligible past observations with no recency discount. Their estimates can still change as information accumulates.

The drift setting is a prior standard deviation for an unobserved 30-day change in one team's contribution. It does not force a change, specify an evidence half-life, or measure a causal coaching effect. Both teams contribute to matchup pace. Zero drift exactly reproduces the original flat ridge model.

## Chronological comparison

| Model | Validation MAE | 2026 MAE | 2026 RMSE | 2026 bias |
| --- | ---: | ---: | ---: | ---: |
| v0_flat | 3.153 | 3.166 | 4.028 | 0.038 |
| v0_decay30 | 3.136 | 3.127 | 3.985 | 0.116 |
| selected drift experiment | 3.128 | 3.131 | 3.991 | 0.033 |

The original flat and 30-day forecasts reproduce their saved v0 MAE, RMSE and bias to numerical precision. All comparisons share the same population, labels, quality weights, feature values, prior construction and two-UTC-date availability lag.

Selected-model MAE minus each reference; negative favors the new selection:

- v0_flat: **-0.035 [-0.049, -0.022]**.
- v0_decay30: **0.005 [-0.023, 0.033]**.

Intervals resample calendar-week blocks. They do not account for hyperparameter search, all cross-week dependence, or the fact that 2026 has already been examined.

## Is drift useful after preserving the stable effects?

| Training / features | Zero-drift λ / carryover | Drift SD / λ / carryover | Zero val MAE | Drift val MAE | Zero 2026 MAE | Drift 2026 MAE | Drift minus zero [95% interval] |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| strict/calendar | 5 / 0.5 | 1 / 5 / 0.5 | 3.167 | 3.142 | 3.196 | 3.161 | -0.034 [-0.049, -0.021] |
| strict/rotation | 5 / 0.5 | 1 / 5 / 0.5 | 3.158 | 3.134 | 3.173 | 3.141 | -0.032 [-0.046, -0.019] |
| combined/calendar | 5 / 0.5 | 1 / 5 / 0.5 | 3.162 | 3.137 | 3.187 | 3.150 | -0.036 [-0.051, -0.024] |
| combined/rotation | 5 / 0.5 | 1 / 5 / 0.5 | 3.153 | 3.128 | 3.166 | 3.131 | -0.035 [-0.049, -0.022] |

## Validation profile for the selected feature/training family

Shrinkage and carryover are independently tuned within each drift setting. These are 2025 scores only.

| Monthly drift SD | Best shrinkage | Carryover | MAE |
| ---: | ---: | ---: | ---: |
| 0 | 5 | 0.5 | 3.153 |
| 0.25 | 5 | 0.5 | 3.148 |
| 0.5 | 5 | 0.5 | 3.138 |
| 1 | 5 | 0.5 | 3.128 |
| 2 | 5 | 0.5 | 3.163 |

## Estimated movement

The following describes the best positive-drift candidate selected on 2025, including when the parsimony rule retains zero drift. Teams need at least ten strict games in the comparison season. Each row uses the final saved forecast state in that calendar month; April includes the final export state.

Candidate: `combined_rotation_s1_l5_r0.5`. Changes in these posterior means combine learning about teams with the model's allocation to drift. They are not direct measurements of actual strategy changes.

| Month | Teams | RMS deviation | Median absolute deviation | 90th percentile | Median absolute change since previous checkpoint |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2025-11 | 365 | 0.243 | 0.163 | 0.394 | — |
| 2025-12 | 365 | 0.463 | 0.315 | 0.758 | 0.284 |
| 2026-01 | 365 | 0.788 | 0.528 | 1.296 | 0.478 |
| 2026-02 | 365 | 1.021 | 0.671 | 1.728 | 0.509 |
| 2026-03 | 365 | 1.121 | 0.800 | 1.888 | 0.410 |
| 2026-04 | 365 | 1.123 | 0.788 | 1.887 | 0.008 |

Mean absolute combined-team drift contribution on strict games: **0.677** possessions; 90th percentile **1.655**.

## Selected-model slices

| Slice | Games | MAE | Bias |
| --- | ---: | ---: | ---: |
| conference: conference | 3283 | 2.990 | -0.009 |
| conference: nonconference | 1874 | 3.379 | 0.106 |
| month: 01 | 1375 | 2.996 | 0.270 |
| month: 02 | 1211 | 2.943 | -0.083 |
| month: 03 | 587 | 2.973 | -0.423 |
| month: 04 | 13 | 3.383 | -2.534 |
| month: 11 | 1113 | 3.588 | 0.372 |
| month: 12 | 858 | 3.126 | -0.272 |
| experience: 0-4 | 779 | 3.716 | 0.358 |
| experience: 15+ | 2891 | 2.976 | -0.011 |
| experience: 5-14 | 1487 | 3.127 | -0.052 |
| rotation: high (>=.20) | 499 | 2.889 | -0.021 |
| rotation: low (<.20) | 3692 | 3.033 | -0.073 |
| rotation: unavailable | 966 | 3.632 | 0.464 |

## Limits and next decision

- The static and dynamic components are jointly regularized latent quantities. Their split depends on priors, observation noise and the drift setting; it is not a uniquely observed decomposition into coaching, learning and personnel.
- Drift can still compensate for omitted or misspecified calendar and player features. Keeping process variance out of the calendar coefficients helps isolate the comparison but does not make it causal.
- Observation standard deviation is fixed at 4 possessions, a rounded scale close to the original development-season residual RMSE. Estimated-label weights remain heuristic. Conditional state uncertainty has not been calibrated as a full predictive distribution.
- A random walk permits persistent changes and increasing uncertainty through inactive periods; it does not revert toward zero. The deviation resets each new season. Previous-season priors retain the original flat-fit construction to keep the comparison controlled.
- The finite grid includes zero and monthly innovation SDs .25/.5/1/2. A boundary optimum calls for a separately declared development experiment, not silently expanding the grid after this comparison.
- Preserve the original v0 artifact. Any deployment or claim of superiority needs a newly reserved evaluation period and current-season input calibration.

## Reproduce and inspect

See [implementation and commands](README.md), [configuration](config.json), [selection](../results/pace_drift_v1/selection.json), [validation grid](../results/pace_drift_v1/validation_grid.json), [comparison](../results/pace_drift_v1/comparison.json), [manifest](../results/pace_drift_v1/run_manifest.json), and [historical model](../results/pace_drift_v1/model.json). Per-game predictions and team-state traces are under ignored `data/modeling/pace_drift_v1/`.
