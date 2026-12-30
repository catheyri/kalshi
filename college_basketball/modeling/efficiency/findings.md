# Efficiency v0 findings

Implemented from the additive-versus-log-link discussion in **Research Basketball Betting Models**. The other thread's ongoing pace work is unchanged; integration uses its already locked pace-v0 replay forecasts.

**Selected: log model, combined training, flat weighting, shrinkage 8, 50% prior-season team carryover.** Selected using 2025 MAE across 72 configurations before replaying 2026.

## Efficiency forecasting

Errors below are **points per 100 own regulation possessions**, averaged equally over the two team observations in each strict-label game. Possessions are the target's denominator and training exposure, not known pregame inputs.

| Model | 2025 validation MAE | 2026 MAE | 2026 RMSE | 2026 bias |
|---|---:|---:|---:|---:|
| league | 12.479 | 12.755 | 15.994 | -1.032 |
| unadjusted offense defense | 11.383 | 11.573 | 14.507 | -1.000 |
| additive_strict_hflat_l8_r0.5 | 10.966 | 11.141 | 13.924 | +0.153 |
| additive_combined_h60_l2_r0.5 | 10.939 | 11.117 | 13.896 | +0.013 |
| log_strict_h120_l8_r0.5 | 10.961 | 11.146 | 13.924 | +0.099 |
| log_combined_hflat_l8_r0.5 **(selected)** | 10.937 | 11.122 | 13.892 | +0.130 |

The 2026 strict evaluation contains **5,157 games / 10,314 team observations**. The selected model improves MAE over the raw offense/defense baseline by **0.450 (3.9%)**, with a paired week-block 95% interval of [0.218, 0.797] for the improvement. This compares the whole model bundle: opponent adjustment, context, shrinkage, recency and preseason priors.

Estimated-label games are reported separately: 556 games, MAE 11.291. Their denominator uncertainty makes this an approximate-label diagnostic. The additive finalists activated their positivity guard 0 times.

The combined additive challenger is essentially tied with the selected log-link model. It is slightly better on 2026 MAE, but the paired comparison interval includes zero; the default remains the model chosen on 2025.

## Joining the pace forecast

Frozen pace model: `combined_rotation_hflat_l5_r0.5`. All rows below use exactly that same pregame pace forecast. Actual game possessions are never substituted into a score prediction.

| Efficiency component | Regulation team-points MAE | Regulation-total MAE | Regulation-margin MAE | Games |
|---|---:|---:|---:|---:|
| Selected efficiency | 8.197 | 13.203 | 9.568 | 5,752 |
| league | 9.256 | 13.600 | 12.178 | 5,752 |
| unadjusted offense defense | 8.508 | 13.321 | 10.333 | 5,752 |

This retains **39 games without usable possession labels** for score evaluation because their regulation scores still reconcile. Overtime games remain included through their regulation scores; these are not final-score forecasts for games requiring overtime.

Calibration still needs work: predicted home margins average **+1.31 points** above actual margins, while predicted totals average +0.20 points above actual totals. No correction was fitted using these comparison outcomes. Venue and side calibration belong in the next chronologically locked experiment.

The product of mean pace and mean PPP is a first approximation, not a joint score distribution. The observed correlation between pace error and combined PPP error is -0.075. Some dependence can arise from shared possession denominators; this cannot be interpreted as a causal pace effect.

Conditional on observed exposure, the predictive Pearson dispersion is 1.209 and the two teams' PPP residual correlation is 0.193. These are residual diagnostics, not an estimated Poisson variance or a calibrated probability model. No win probabilities or market profitability claims are produced.

## Coverage, reproducibility and limits

The frozen dataset provides 16,986 usable conference-affiliated games across 2024–2026 (98.52%), including 1,567 with no reliable joint lineup stretches. Team-level efficiency eligibility is independent of lineup quality. One additional game beyond the pace exclusions—401604426, Delaware State–Maryland-Eastern Shore—has period scores that do not reconcile and is retained without efficiency targets.

Twelve core tests and two integration tests cover opponent adjustment on an uneven schedule, exposure scaling, shrinkage, same-day/previous-day/future leakage, season carryover, training lanes, overtime/own-team denominators, identity checks, neutral symmetry and joining forecast rather than realized pace. All pass. Source tables, experiment code, configuration, locked selection and forecast files are hashed. Full chronological forecasts remain in the ignored data directory.

**2026 was already observed during pace and dataset work.** Efficiency settings were fixed using 2025 before this comparison; the season is not a project-wide untouched test. Confidence intervals do not eliminate hyperparameter-search uncertainty. Conference affiliation is inferred Division I membership. The exported model is a historical end-of-season fit, not a current-season model.

## Next steps

1. Evaluate upgrades on a newly locked future period; do not retune against this 2026 comparison.
2. Add directional personnel and projected-rotation effects from historically available information, then consider stable team strength plus modest within-season drift.
3. Calibrate the joint pace/efficiency score distribution, including overtime and shared residual dependence, before forecasting moneylines or total probabilities.
4. Add possession-state efficiency only after possession-aligned state labels pass their own validation. Certified counts and partial reliable lineups do not by themselves certify those labels.

See [README](README.md), [locked selection](results/v0/selection.json), [efficiency results](results/v0/test_results.json), and [pace integration](results/v0/pace_integration.json).
