# Foul and bonus generation: isolated candidate

The candidate reduces the earlier sample’s halftime total bias from -5.17 to 0.31 points with the raw efficiency update off. On the separate fresh sample, halftime bias is 1.47, versus -4.00 with only the update disabled. Defaults remain unchanged.

![Historical foul and bonus validation](results/validation.png)

## What changed

The seventh-foul one-and-one, tenth-foul two-shot award, offensive-foul exception, halftime reset and overtime foul carry were already implemented correctly. The problem was upstream event generation and calibration, rather than the bonus thresholds.

The repair recovers 398,976 weighted 2024–2025 transitions. It recognizes a matching offensive-foul/turnover pair as one decision and retains otherwise unambiguous transitions after uncertain shot clocks. Legal alternatives receive fractional weights summing to one; elapsed duration rules out impossible alternatives. Ambiguous actors, terminal actions and invalid scoring periods remain excluded locally. This adds training information without creating fake certainty about court location.

Ordinary-game common-foul and shooting-foul intensities are then calibrated jointly with event speed and shot-making log odds. Four controls per half fit four observed development moments: remaining points, FTA, FGA and counted team fouls. First-half targets stop at halftime; second-half targets include overtime. There is no final-score additive correction. The calibration disables raw scoring-based efficiency updating but preserves observed score, clock, possession, shot clock, team fouls, pending penalties and state-dependent behavior.

The ordinary controls taper between five and two minutes remaining and have no direct effect at two minutes or less. Repaired hazards still apply there; future overtime can also be affected. Overtime uses the existing legal five-minute periods and carried foul counts. No late-game safety claim is based on tapering alone: late states are evaluated separately below.

| Control | First half | Second half / overtime |
| --- | ---: | ---: |
| Common-foul intensity multiplier | 1.4191 | 1.7224 |
| Shooting-foul intensity multiplier | 1.0751 | 1.2123 |
| Event-speed multiplier | 0.8671 | 0.9140 |
| Shot-making logit offset | -0.0093 | 0.0329 |

Multipliers are relative to the repaired hazard model, with the pre-existing event-speed calibration retained underneath them. Their effects combine; they are not percentage changes in realized game-level counts.

## Historical validation

Calibration used only the previously selected 2025 development games, with an event model trained on 2024. All parameters were locked before any 2026 candidate simulation. Evaluation uses event training from 2024–2025. The earlier random sample contains 597 usable games; the new sample retains 497 of 500 selected games and 3,713 usable states. The fresh selection is disjoint from both the earlier random and tied-late samples. No excluded game was replaced. A separate 423-game tied-late supplement is also evaluated.

The 2026 season has been examined in other project research. The new games provide a fresh replay comparison, not a claim that the season is a pristine holdout. Each evaluated state/model uses 2,048 draws and matched seeds; earlier baselines are reused, with exact replay checks where new instrumentation is added. Slices weight games equally, and paired uncertainty resamples games rather than snapshots.

Raw NCAA FTA and FGA counts exactly match verified box totals in all 275 development and 1474 distinct evaluation games, including the tied-late supplement. Future labels subtract causal observed counters. Raw counted foul events supply the foul labels. These labels are stripped before forecasting. Known-possession primary games carry the evaluation; no-count games receive no weight.

### Halftime: earlier sample (596 games)

| Model | Total bias | Total MAE | Total CRPS | Margin MAE | Margin CRPS | Predicted FTA |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Current | -5.82 | 10.97 | 7.90 | 7.93 | 5.59 | 18.39 |
| Update off | -5.17 | 10.58 | 7.64 | 7.54 | 5.33 | 18.53 |
| Foul repair + calibration | 0.31 | 9.97 | 7.01 | 7.52 | 5.33 | 25.15 |

Actual remaining FTA: **25.94**. Candidate-minus-update-off total CRPS: -0.626, 95% paired interval [-0.881, -0.396].

### Halftime: fresh sample (496 games)

| Model | Total bias | Total MAE | Total CRPS | Margin MAE | Margin CRPS | Predicted FTA |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Current | -4.79 | 9.91 | 7.09 | 7.46 | 5.22 | 18.41 |
| Update off | -4.00 | 9.61 | 6.88 | 6.98 | 4.93 | 18.57 |
| Foul repair + calibration | 1.47 | 9.15 | 6.51 | 6.98 | 4.93 | 25.19 |

Actual remaining FTA: **25.96**. Candidate-minus-update-off total CRPS: -0.367, 95% paired interval [-0.625, -0.112].

### Structural check at halftime

| Sample / quantity | Update-off prediction | Candidate prediction | Actual |
| --- | ---: | ---: | ---: |
| Earlier: FTA | 18.53 | 25.15 | 25.94 |
| Earlier: FGA | 58.78 | 58.62 | 57.87 |
| Earlier: FOULS | 15.47 | 20.66 | 20.75 |
| Fresh: FTA | 18.57 | 25.19 | 25.96 |
| Fresh: FGA | 58.77 | 58.62 | 56.98 |
| Fresh: FOULS | 15.50 | 20.69 | 20.78 |

The fresh sample retains a +1.47-point halftime bias (95% interval [+0.46, +2.47]). Its predicted field-goal attempts exceed the actual average by 1.64, while foul counts are close and FTA remain slightly low. This points toward residual shot-volume calibration as a follow-up; it is not a causal decomposition of the remaining scoring error. No parameters were adjusted after seeing these validation results.

### Bonus mechanism

FTA types below use retrospective labels from a unique same-clock foul. Compound or unlinked awards stay unknown. Bonus-entry counts independently track whether each defense reaches its seventh and tenth counted fouls after halftime.

| Sample / quantity | Update-off prediction | Candidate prediction | Classified actual |
| --- | ---: | ---: | ---: |
| Earlier: bonus_fta | 4.50 | 9.15 | 8.04 |
| Earlier: shooting_fta | 12.30 | 14.22 | 13.54 |
| Earlier: and_one_fta | 1.74 | 1.78 | 2.02 |
| Earlier: seventh_foul_entries | 1.33 | 1.79 | 1.81 |
| Earlier: tenth_foul_entries | 0.50 | 1.17 | 1.20 |
| Fresh: bonus_fta | 4.52 | 9.19 | 8.16 |
| Fresh: shooting_fta | 12.30 | 14.22 | 13.76 |
| Fresh: and_one_fta | 1.75 | 1.78 | 1.94 |
| Fresh: seventh_foul_entries | 1.33 | 1.80 | 1.83 |
| Fresh: tenth_foul_entries | 0.50 | 1.17 | 1.23 |

Earlier actual special-penalty FTA average 0.42; unclassified FTA average 1.92. These attempts are included in the overall verified FTA total but excluded from the classified mechanism comparison.

Fresh actual special-penalty FTA average 0.33; unclassified FTA average 1.77. These attempts are included in the overall verified FTA total but excluded from the classified mechanism comparison.

### Late-game and distribution checks

| Sample / slice | Games | Total CRPS: update off → candidate | Margin CRPS: update off → candidate | Total bias: candidate | FTA bias: candidate |
| --- | ---: | ---: | ---: | ---: | ---: |
| Earlier: 1200 | 597 | 6.007 → 5.696 | 4.120 → 4.115 | -0.04 | -0.51 |
| Earlier: 300 | 594 | 3.691 → 3.624 | 2.421 → 2.419 | -0.78 | -0.77 |
| Earlier: late_under2 | 593 | 2.167 → 2.165 | 1.158 → 1.159 | -0.06 | 0.11 |
| Earlier: late_close | 294 | 3.199 → 3.190 | 1.450 → 1.449 | -0.32 | 0.05 |
| Earlier: bonus | 584 | 2.531 → 2.508 | 1.469 → 1.468 | -0.26 | -0.06 |
| Fresh: 1200 | 491 | 5.096 → 4.930 | 4.008 → 4.007 | 1.23 | -0.64 |
| Fresh: 300 | 484 | 3.567 → 3.494 | 2.236 → 2.230 | -0.49 | -1.16 |
| Fresh: late_under2 | 484 | 1.842 → 1.841 | 1.058 → 1.060 | 0.18 | -0.03 |
| Fresh: late_close | 254 | 2.401 → 2.392 | 1.189 → 1.188 | 0.20 | -0.10 |
| Fresh: bonus | 476 | 2.196 → 2.182 | 1.301 → 1.302 | 0.09 | -0.18 |

The `1200` slice covers second-half states with 5–20 minutes remaining; `300` covers 2–5 minutes. Late-close means at most two minutes and a margin no larger than eight points. Bonus means at least one team has seven counted fouls.

Earlier halftime central 90% coverage: totals 88.6% → 93.0%; margins 90.8% → 91.4%. Total threshold Brier: 0.2325 → 0.2083; margin threshold Brier: 0.2213 → 0.2208.

Fresh halftime central 90% coverage: totals 91.5% → 93.5%; margins 92.7% → 93.1%. Total threshold Brier: 0.2302 → 0.2103; margin threshold Brier: 0.2146 → 0.2145.

Tied-late overtime frequency is 57.45%. Forecast probability is 58.37% with updating off and 56.81% in the candidate. Overtime Brier is 0.2197 → 0.2184. This is an aggregate calibration check, not evidence that every tied state is calibrated.

A separate already-in-overtime check retains 314 of 320 games, including 152 states with more than two minutes remaining. Candidate total CRPS changes by +0.010 versus update-off, with 95% interval [-0.025, +0.045]; margin CRPS is essentially unchanged. Total bias increases from +0.61 to +1.06 points. Additional-overtime probability remains too high on this sample: 12.0% predicted versus 8.0% observed (baseline 12.3%). This is a remaining calibration issue, not evidence to remove the overtime tail. These supplemental results were not used to retune the candidate.

## Limits and reproducibility

The candidate improves total CRPS on both halftime samples, but calibration is incomplete: fresh halftime forecasts remain high, nominal 90% intervals cover roughly 93–94% of halftime outcomes, and additional overtime remains overpredicted. Spread distributions show no clear incremental gain from the foul repair beyond disabling the efficiency update. Defaults remain unchanged.

Synthetic total/spread thresholds are used for Brier scoring; no historical market odds or profitability test is implied. Calibration targets aggregate counts and points, not all team-specific foul tendencies or latent game-to-game variance. Future rare technical/flagrant penalties are not separately generated; known pending special penalties remain supported, and the aggregate ordinary-foul fit can absorb some of their small contribution. Unknown court location remains a weighted approximation.

Thirty existing legal-engine tests and ten candidate verification groups pass. Candidate checks cover exact unmodified-model replay under identity controls, disabled efficiency inputs, bonus/free-throw transitions, halftime and overtime rules, extraction weight conservation, ambiguity rejection, training-season separation and fresh-sample disjointness. The candidate and results remain isolated in `live_fouls_v2`; original frozen source/data hashes and defaults are unchanged.

Calibration uses 261 games with usable first-half calibration checkpoints and 268 halftime games. A validation-label fix excludes first-half buzzer fouls from second-half future-foul counts; scoring and FTA labels were unaffected. The initial 2025 fit is preserved in `calibration_before_boundary_label_fix.json`, and its parameters were rechecked against corrected targets before any 2026 candidate evaluation.

Reproduce in a new experiment copy with the dedicated `data/modeling/live_v1/.venv/bin/python`: run `extract.py`, `prepare.py`, `verify.py`, `calibrate.py`, `bonus_audit.py`, `evaluate_candidate.py`, `summarize_bonus.py`, then `write_report.py`. Calibration refuses to change after evaluation. `build_kernel.py` regenerates the derivative from immutable `live_v1` source and formats it with Black. The complete calibration history, source manifest, simulation rows and slice intervals are saved alongside this report or in the matching data folder.
