# Shot volume and overtime investigation

The shot-volume imbalance is substantially reduced in a separate V3 candidate. **The complete candidate is not recommended for promotion:** halftime accuracy improves modestly, but late-game and overtime mean absolute error worsen, and distribution-score improvements are uncertain. No defaults, V1 artifacts or V2 artifacts changed. Raw in-game efficiency updating remains off.

The previous claim of general overtime overprediction was based on two flawed evaluation selections. Those evaluations are corrected here. Lowering overtime probabilities to match the earlier samples would have been the wrong response.

![Fresh historical validation](results/validation.png)

## Causes and corrections

**Outcome-dependent game exclusion distorted the previous fresh sample.** Its selection excluded every game appearing in an earlier diagnostic state set, including tied-late and overtime examples. That disproportionately removed games which actually reached overtime. Overtime occurred in 5.64% of all eligible 2026 games and 6.04% of the earlier random halftime sample, but only 1.61% of the previous “fresh” sample. V2 predicted about 4.5% in both samples. The earlier 12% versus 8% already-in-OT comparison had a separate problem described below.

The previous fresh halftime total bias was +1.47 points, but its regulation-only bias was +0.72. The other 0.75 points came from the overtime contribution. For the earlier random sample, the corresponding final/regulation biases were +0.31/+0.53. Thus much of the apparent deterioration came from which outcomes were left in the sample.

**The old overtime-state selector used future game duration.** It chose one event uniformly across every overtime period in a completed game. In its 314-game cohort, 50 games reached a second overtime (15.92%), but the retrospectively chosen states left another overtime ahead in only 25 games (7.96%). Those are different targets; the latter is not a clean online checkpoint calibration test. This experiment uses fixed checkpoints in the first overtime, preserving games that continue to later periods. It does not discard real ties or cap overtime to match an observed rate.

**Tempo normalization changed between event-training bundles.** V1 used the mean pregame pace prior as its reference. The development season used a synthetic 70-possession prior, while the final bundle used 68.913. That silently shifted the event-rate scale. V3 uses observed training regulation pace: 68.320 for development and 68.068 for the final bundle. Both hazard scales are converted by 68.320/70 to preserve development units exactly. This lowers transferred event rates by about 1.2%; it is a normalization correction, not a claim that every team's true pace fell. Reference-only repair reduces fresh halftime regulation FGA bias from +1.04 to +0.72, so it explains only part of the problem.

**Matching points, fouls and FTA alone left opposing component errors.** The previous model generated too many turnovers and too few offensive rebounds. These partly masked excess possession volume when looking only at shot attempts. V3 jointly calibrates turnovers, offensive rebounds, field-goal scoring, free-throw conversion and event rates, separately for each half and overtime. Regulation controls use regulation-only labels. Overtime no longer inherits the entire second-half calibration.

These are statistical component adjustments, not proof of a unique behavioral mechanism for each fitted coefficient. In particular, the overtime speed coefficient is a conditional hazard control and must not be read as a literal percentage increase in game pace.

## Fresh evaluation design

- Selected 800 2026 games absent from both prior random sample selections; 798 supply at least one usable regulation state and 794 supply halftime. These yield 6,380 regulation checkpoints. The 51 games with usable overtime states supply another 229 checkpoints.
- Retained 75 selected games previously seen only in tied-late/OT diagnostics. Removing them would repeat the outcome-selection error. This is a fresh random game sample, **not an untouched season**. Diagnostic forecasts in this investigation excluded these fresh-selected games before calibration locked.
- Corrected for the previous second sample's unequal exclusion probability: games that were eligible for its 500-of-4,736 draw receive inverse-retention weight 1.118036; other games receive weight 1. Reported primary averages use these weights. Unweighted halftime final bias is +1.02 → -0.96, consistent with the main conclusion.
- Separately held out 100 2025 OT games absent from the earlier development set and all new calibration. Ninety supply at least one usable OT checkpoint (393 states). This is a by-game calibration holdout within 2025, using the 2024-trained event engine, not a fully chronological calibration split. The 2026 evaluation uses the 2024–2025-trained event engine.
- Fit only on 2025 development games: 967 first-half states, 1065 halftime states and 177 first-OT states. Calibration locked at `2026-12-31T05:35:32.265177+00:00`; fresh results completed at `2026-12-31T05:39:21.560747+00:00`. No retuning after fresh results.
- Used 2,048 simulation paths per model/state and 1,500 paired game-bootstrap replicates. Repeated states are averaged within a game before aggregation and resampled together. Intervals describe game-sampling uncertainty, not parameter-training uncertainty; numerous slice intervals are descriptive and not multiplicity-adjusted. Maximum per-state total-mean Monte Carlo standard error was 0.372 points.
- Fixed-clock states use only known score/control/shot-clock information. Where an exact live tick is unavailable, use the first eligible completed group within 20 seconds (at most half the target interval for the shortest targets). Ambiguous stretches are omitted locally; usable states from the game remain.
- Games without usable possession labels do not drive this evaluation: the inherited primary eligibility requires strict or estimated regulation possession counts. No score-only expansion was used to inflate coverage.

## Fresh regulation shot volume

Counts below are **both teams combined, from halftime through the end of regulation**, not full-game counts. Bias is prediction minus actual. Component labels are usable in 792 halftime games; official score metrics retain all 794.

| Quantity | Actual mean | V2 bias | Reference-only bias | V3 bias |
|---|---:|---:|---:|---:|
| Field-goal attempts | 56.77 | +1.04 | +0.72 | +0.06 |
| Free-throw attempts | 24.83 | -0.29 | -0.58 | -0.90 |
| Turnovers | 11.14 | +1.02 | +1.00 | +0.26 |
| Offensive rebounds | 10.86 | -1.62 | -1.67 | -0.04 |
| Made free throws | 18.19 | -0.52 | -0.74 | -0.85 |
| Field-goal points | 59.35 | +2.07 | +1.72 | +0.30 |
| Box exposure proxy | 67.98 | +3.56 | +3.14 | -0.03 |

The box exposure proxy is `FGA + 0.44 × FTA − OREB + turnovers`; it is a diagnostic count identity, **not exact reconstructed possessions**. V3 removes most of its excess. However, free throws remain underpredicted and worsen here: FTA bias -0.29 → -0.90, made-FT bias -0.52 → -0.85. Field-goal point bias falls from +2.07 to +0.30. Remaining score underprediction is largely in free throws and overtime contribution, rather than excess field-goal attempts.

## Forecast accuracy and uncertainty

All totals include future overtime. Positive bias means overprediction. MAE is the absolute error of the **forecast mean**, so it is sensitive to the skewed overtime tail; CRPS evaluates the full distribution. Lower MAE and CRPS are better.

| State set | Games | Total bias V2 → V3 | Total MAE V2 → V3 | Total CRPS V2 → V3 |
|---|---:|---:|---:|---:|
| H1, 10 minutes left | 744 | +1.96 → -0.83 | 12.25 → 11.98 | 8.601 → 8.538 |
| Halftime | 794 | +1.12 → -0.86 | 10.08 → 9.93 | 7.130 → 7.115 |
| H2, 10 minutes left | 722 | +0.08 → -0.52 | 7.54 → 7.49 | 5.458 → 5.447 |
| Last 2 minutes, all margins | 784 | -0.65 → -0.54 | 3.73 → 3.75 | 2.660 → 2.657 |
| Last 2 minutes, margin ≤8 | 441 | -1.06 → -0.88 | 5.08 → 5.11 | 3.672 → 3.666 |
| Fresh 2025 OT, all checkpoints | 90 | -0.95 → -0.39 | 6.29 → 6.45 | 4.415 → 4.402 |
| Fresh 2026 OT, all checkpoints | 51 | -1.55 → -0.97 | 7.50 → 7.61 | 5.334 → 5.312 |

| State set | Paired MAE change [95% interval] | Paired CRPS change [95% interval] |
|---|---:|---:|
| H1, 10 minutes left | -0.278 [-0.473, -0.086] | -0.063 [-0.179, +0.056] |
| Halftime | -0.147 [-0.283, -0.015] | -0.015 [-0.098, +0.065] |
| H2, 10 minutes left | -0.048 [-0.095, -0.000] | -0.011 [-0.039, +0.019] |
| Last 2 minutes, all margins | +0.023 [+0.009, +0.037] | -0.002 [-0.011, +0.005] |
| Last 2 minutes, margin ≤8 | +0.038 [+0.014, +0.063] | -0.006 [-0.020, +0.008] |
| Fresh 2025 OT, all checkpoints | +0.166 [+0.055, +0.274] | -0.013 [-0.076, +0.049] |
| Fresh 2026 OT, all checkpoints | +0.103 [-0.060, +0.256] | -0.021 [-0.108, +0.059] |

At halftime, V3 final-total bias has a 95% interval of [-1.70, +0.03] points. Regulation score bias is +1.54 → -0.54. The reference-only variant's final-total bias/MAE/CRPS is +0.56/10.01/7.108; the full candidate is not uniformly better than that smaller repair either.

Spread performance is nearly unchanged, with small regressions: halftime margin MAE 6.929 → 6.948 and CRPS 4.921 → 4.926. Close-game last-two-minute margin MAE is 2.235 → 2.243.

The average across all primary regulation checkpoints has final-total bias +0.02 → -0.73. V2's nearly zero overall mean hides positive early and negative late errors. Neither this aggregate nor V3's improvements at halftime establish calibration everywhere. Nominal 90% halftime interval coverage is 91.1% → 91.9%; it is somewhat conservative, not newly proven calibrated. Synthetic half-point thresholds support the saved Brier checks; these are not historical market odds or a profitability test.

## Overtime: the revised conclusion

At four minutes remaining in the **first** overtime:

| Cohort | Games | Second-OT probability V2 → V3 | Observed | Final-total bias V2 → V3 | Remaining first-OT points bias V2 → V3 |
|---|---:|---:|---:|---:|---:|
| Fresh 2025 | 79 | 13.89% → 13.41% | 20.25% | -1.01 → +0.11 | +0.22 → +1.19 |
| Fresh 2026 | 49 | 13.91% → 13.95% | 22.55% | -0.96 → +0.16 | +0.41 → +1.26 |
| Previously seen 2026 diagnostics | 236 | 14.19% → 14.12% | 15.25% | -0.76 → +0.34 | -0.65 → +0.21 |

The old general overprediction conclusion does not survive the corrected sampling. Fresh cohorts actually have more repeat overtime than either model predicts, with substantial sampling uncertainty. V3's predicted-minus-observed second-OT rate has 95% intervals of [-15.6, +2.1] percentage points (2025) and [-21.3, +1.9] (2026). Both include zero. The previously seen diagnostic cohort is supporting evidence only, not fresh validation.

**V3's near-zero four-minute final-total bias is partly cancellation.** On the fresh 2025 holdout, it overpredicts remaining first-OT scoring by 1.19 points while underpredicting the extra-period contribution. The same pattern appears in the small fresh 2026 OT cohort. Across all fresh 2025 OT checkpoints, total MAE rises by 0.166 points, with a positive paired interval. CRPS is essentially unchanged within uncertainty. A smaller signed error does not establish a better distribution, and these results do not justify promoting the OT recalibration.

## Implementation and calibration

The candidate is isolated in `simulator_v3.py` and `transition_kernel.py`. The original V2 kernel is separately instrumented to measure regulation, current-period and full-game attempts, points, free throws, turnovers and rebounds. Identity controls reproduce V2 draws exactly. Legal possession, shot-clock, bonus and overtime transitions are inherited unchanged.

V3 has separate first-half, second-half and OT controls. The first four controls retain V2's late-clock taper (full effect at five minutes, identity by two minutes; first-half controls remain active). Turnover, rebound and FT-conversion controls operate throughout their phase. Known pending player FT probabilities and observed penalty queues are preserved; conversion calibration applies only to future generated awards. Raw efficiency updating is off throughout.

| Phase | Common foul | Shooting foul | Event speed | FG logit | Turnover | OREB logit | FT logit |
|---|---:|---:|---:|---:|---:|---:|---:|
| first_half | 1.50833 | 1.04652 | 0.86896 | -0.05738 | 0.91869 | 0.11993 | -0.04795 |
| second_half | 1.71606 | 1.25462 | 0.86235 | 0.00672 | 0.91907 | 0.23725 | 0.02414 |
| overtime | 1.83446 | 1.29116 | 1.31303 | 0.03288 | 0.84378 | 0.23389 | 0.16289 |

An initial seven-control OT fit was poorly identified because common and shooting fouls often both lead to two bonus FTs. Before fresh evaluation, OT was constrained to a shared foul multiplier, a fixed V2 field-goal logit, and five fitted moments (FTA, FGA, TO, OREB, FTM). Points and foul counts remain checks. This reduced the local sensitivity-matrix condition number from roughly 1,000–1,400 to about 4.3–4.6. The superseded unconstrained calibration is archived, never selected using fresh results.

Development component residuals, for transparency rather than evidence of generalization:

| Phase | Games | Points | FTA | FGA | Fouls | Turnovers | OREB | FTM |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| first_half | 967 | +0.012 | +0.004 | +0.025 | +0.001 | -0.014 | +0.023 | +0.001 |
| second_half | 1065 | -0.065 | -0.028 | -0.043 | -0.013 | +0.062 | +0.022 | -0.019 |
| overtime | 177 | -0.021 | -0.038 | +0.011 | -0.003 | -0.006 | +0.006 | -0.031 |

## Data quality, coverage and checks

Raw FGA and FTA matched independently verified team box totals for all 1,464 selected 2025 source games and all 2,112 selected 2026 source games inspected. A handful of primitive scoring labels were incomplete (11 prepared states); official scoreboard totals remain scoring truth. Invalid period-component labels are omitted locally, without discarding official score forecasts. Complete per-game selection and state provenance remain in the saved artifacts.

| Sample | Checkpoint | Usable games | Final component labels | Maximum seconds after target |
|---|---|---:|---:|---:|
| 2026 primary | h1_10min | 744 | 744 | 20 |
| 2026 primary | halftime | 794 | 794 | 0 |
| 2026 primary | ot1_120 | 44 | 44 | 20 |
| 2026 primary | ot1_15 | 38 | 38 | 7 |
| 2026 primary | ot1_240 | 49 | 49 | 20 |
| 2026 primary | ot1_30 | 49 | 49 | 15 |
| 2026 primary | ot1_60 | 49 | 49 | 20 |
| 2026 primary | p2_120 | 724 | 724 | 20 |
| 2026 primary | p2_15 | 499 | 499 | 7 |
| 2026 primary | p2_30 | 714 | 714 | 15 |
| 2026 primary | p2_300 | 725 | 725 | 20 |
| 2026 primary | p2_60 | 725 | 725 | 20 |
| 2026 primary | p2_600 | 722 | 722 | 20 |
| 2026 primary | p2_900 | 733 | 733 | 20 |
| 2025 OT holdout | ot1_120 | 81 | 81 | 20 |
| 2025 OT holdout | ot1_15 | 68 | 68 | 7 |
| 2025 OT holdout | ot1_240 | 79 | 79 | 20 |
| 2025 OT holdout | ot1_30 | 81 | 81 | 15 |
| 2025 OT holdout | ot1_60 | 84 | 84 | 20 |

Coverage at the last 15 seconds is lower than at halftime; uncertain control/bonus and absent eligible states still limit those conclusions. The selected 2025 OT holdout has 90/100 games usable somewhere and 79/100 at the four-minute checkpoint. We keep the reliable stretches and do not claim uniform coverage of every game state.

Verification passed: 30 existing legal-engine tests; nine instrumentation/reference/sample checks; six candidate identity/isolation checks; and 27 final fitted-state checks spanning 13,824 simulation paths. Checks cover score-component conservation, attempts versus makes, legal completed scores, raw-efficiency-off behavior, public API metadata, exact identity replay, and preservation of known pending shooter probabilities. All pre-evaluation parameter/code/data hashes and frozen V1/V2 artifact hashes still match.

## Decision and remaining work

Keep defaults unchanged. Retain the corrected evaluator, observed-pace reference and component instrumentation for subsequent research. V3 is an opt-in experiment, not a promoted model.

The next useful development work is conditional free-throw generation/conversion and the repeat-OT tail, evaluated at fixed causal checkpoints. A future candidate should separate late intentional fouls and shooter selection from ordinary FT conversion and test current-period scoring separately from extra-period probability. It should be developed using the training data and tested on another new holdout; the fresh games reported here are now evaluation history, not reusable untouched validation.

Future technical/flagrant generation is still not modeled, although known pending special penalties are supported. Aggregate FT conversion controls are not player-specific future shooter selection. Those limitations, late-state coverage and small OT samples remain material for live totals. No prospective evaluation or automation was created.

## Artifacts

- [Protocol](protocol.json), [selection and weights](results/selection.json), [coverage](results/coverage.json)
- [Cause audit](results/cause_audit.json), [locked calibration](results/calibration.json), [fresh evaluation](results/evaluation.json)
- [Final verification](results/final_verification.json), [artifact manifest](results/artifact_manifest.json)
- [PNG plot](results/validation.png), [PDF plot](results/validation.pdf)
- State and prediction caches: `college_basketball/data/modeling/live_volume_ot_v3/`

The comparison baseline in this report is the previous **V2 candidate**. V1 remains the unchanged existing default.
