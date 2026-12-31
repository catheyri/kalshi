# Combined model: development comparison

**Implemented and tested; defaults unchanged.** The requested combination improves aggregate development accuracy and distribution scoring. It remains an explicit research challenger pending a separately registered fresh comparison.

## Primary comparison

The season ending 2026 contains **5,752 reconciled-score games**: 5,157 with strict exposures, 556 estimated, and 39 with unavailable exposures. Every score game is evaluated for every model. Pace and PPP diagnostics use the same 5,157 strict games. Forecasts and residual calibration obey the two-UTC-date information lag.

| Metric | Released baseline | Combined candidate |
|---|---:|---:|
| Pace MAE, possessions | 3.16614 | 3.11509 |
| PPP MAE per 100 possessions | 11.12237 | 11.07008 |
| Total MAE, points | 13.20338 | 13.14646 |
| Margin MAE, points | 9.56765 | 9.44701 |
| Home-margin bias, points | 1.31292 | 0.31986 |
| Total bias, points | 0.20471 | 0.21563 |
| Average total/margin negative log density | 4.06984 | 4.05834 |
| Average total/margin CRPS, points | 8.06793 | 8.00430 |

Lower MAE, CRPS and negative log density are better; bias is predicted minus observed. The baseline uses the unchanged released flat pace and efficiency v0 means. Because the default has no distribution output, probabilistic scoring attaches the existing pooled earlier-error joint-covariance method to those means. That comparison wrapper is not a newly deployed baseline.

Paired 95% calendar-week bootstrap intervals for candidate minus baseline (5,000 replicates, 23 weeks):

| Difference | Estimate | 95% interval |
|---|---:|---:|
| Average negative log density | -0.01149 | [-0.01835, -0.00591] |
| Average CRPS | -0.06364 | [-0.08903, -0.03843] |
| Total MAE | -0.05692 | [-0.08949, -0.02602] |
| Margin MAE | -0.12063 | [-0.19372, -0.05210] |
| Absolute margin bias | -0.99306 | [-1.38601, -0.46005] |

**These are development intervals, not fresh confirmation or search-adjusted significance.** The components and these seasons had already been examined before this combination was requested. No settings were retuned here. The 2025 secondary comparison is directionally consistent; its full metrics are retained in the result JSON.

## What each component contributes

| Fixed combination | 2025 distribution loss | 2026 distribution loss | 2026 total MAE | 2026 margin MAE |
|---|---:|---:|---:|---:|
| Released baseline + pooled variance | 4.040347 | 4.069836 | 13.2034 | 9.5676 |
| Richer pace only | 4.037843 | 4.067967 | 13.1487 | 9.5597 |
| Conference efficiency only | 4.035602 | 4.064781 | 13.2013 | 9.4543 |
| Selected uncertainty only | 4.037465 | 4.065459 | 13.2034 | 9.5676 |
| Both mean changes | 4.033118 | 4.062897 | 13.1465 | 9.4470 |
| Richer pace + uncertainty | 4.034936 | 4.063630 | 13.1487 | 9.5597 |
| Conference efficiency + uncertainty | 4.032644 | 4.060185 | 13.2013 | 9.4543 |
| All three (requested) | 4.030135 | 4.058342 | 13.1465 | 9.4470 |

The full requested combination has the lowest distribution loss among these eight fixed variants in both seasons. It was designated the primary candidate before evaluation; this is not a new hyperparameter selection. Richer pace supplies most of the total-MAE gain, the conference correction supplies most of the margin-MAE and bias gain, and selected uncertainty improves distribution scoring without moving the means.

The existing research distribution used original drift pace plus efficiency v0 and a small covariance adjustment to score means. Its selected-uncertainty version scores 4.064115 in 2026 versus 4.058342 for the new combination. Candidate-minus-reference loss is −0.00577, interval [−0.00947, −0.00228]. Margin MAE improves by 0.12587 points; total MAE is essentially tied (+0.00048, interval [−0.02670, +0.02520]). Thus the result is not solely an artifact of comparing against the older flat pace model.

## Calibration and regressions

| 2026 population | Games | Baseline total / margin 90% coverage | Combined coverage | Baseline margin MAE / bias | Combined margin MAE / bias |
|---|---:|---:|---:|---:|---:|
| All scores | 5752 | 89.62% / 90.56% | 89.34% / 90.16% | 9.568 / +1.313 | 9.447 / +0.320 |
| Conference home | 3390 | 90.44% / 92.21% | 89.12% / 90.44% | 9.003 / +2.022 | 8.810 / +0.330 |
| Nonconference home | 1662 | 88.09% / 86.94% | 89.59% / 89.47% | 10.876 / +0.489 | 10.852 / +0.498 |
| Neutral | 700 | 89.29% / 91.14% | 89.86% / 90.43% | 9.196 / -0.162 | 9.195 / -0.153 |
| Either team before fifth prior game | 883 | 87.32% / 85.84% | 89.47% / 90.26% | 11.249 / +0.652 | 11.215 / +0.625 |
| Both teams at least 15 prior games | 3215 | 90.48% / 92.29% | 89.21% / 90.08% | 8.944 / +1.514 | 8.833 / +0.298 |
| Estimated exposures | 556 | 87.59% / 91.73% | 87.05% / 90.29% | 9.760 / +1.695 | 9.619 / +0.672 |
| Unavailable exposures | 39 | 97.44% / 94.87% | 92.31% / 97.44% | 9.511 / +2.412 | 10.077 / +1.373 |

- Conference-home margin MAE falls from 9.003 to 8.810 and bias from +2.022 to +0.330. Conference-home total coverage falls to 89.12%, so better margins do not imply perfect total calibration.
- First-five-game coverage improves substantially, but early total bias worsens from −0.740 to −1.041 points. The early subgroup contains only five week blocks; its distribution-loss interval crosses zero.
- Established-team total coverage is 89.21%, below the nominal 90%. Estimated-exposure total coverage is lower still, 87.05%. Preserve these diagnostics instead of judging calibration from the aggregate alone.
- The 39 unavailable-exposure games remain included. Margin MAE worsens from 9.511 to 10.077, while total MAE improves. Their distribution-loss difference is +0.00628 with a wide interval [−0.01270, +0.03316]. This sparse subgroup is unresolved, not evidence to discard those games.
- Neutral-site distribution-loss improvement is uncertain: its paired interval crosses zero. All calendar-month and label-quality slices remain in the complete comparison.

## Implementation and verification

Each of the four mean combinations has an independent, chronologically built residual history. The selected variance model subtracts historical pregame rating covariance and adds upcoming covariance once. Routed efficiency covariance is recomputed from the corrected model’s free-parameter Hessian with the fixed venue coefficient represented as an exposure offset. Off-route efficiency PPP and covariance remain exactly v0; score means can change everywhere because pace changes, and predictive covariance can change through calibration history.

Twelve new tests passed: conditional curvature versus an independent dense calculation, routing of means and covariance, future outcome/pair/residual exclusion, unchanged point means under variance changes, no double-counting, retained predictions without counts, positive covariance, simulation moments and single-week interval handling. The separate verifier reproduces all eight combinations, independently checks sampled past-only residual statistics, and checks unchanged original archives and protocols.

The inherited curvature scale is a calibrated proxy. Pair-based venue estimates and previous-season prior means are conditioned on; their uncertainty is not separately propagated. Continuous Gaussian regulation scores still omit integer scores, ties, overtime, projected-lineup scenarios and market settlement. No betting-price or profitability conclusion is supported.

## Disposition

**Retain the complete combination as an explicit challenger; keep current defaults.** It passes the intended development comparison, with modest error gains and a meaningful reduction in historical home-margin bias. It has not passed a fresh combined-model confirmation.

Preserve the existing conference-only Dec 28–Feb 7 and research-cycle Jan–March protocols. Neither automatically covers this new combination. A separately registered prospective comparison and timestamped forecast archive are required before promotion. No automation was created.

See [implementation and commands](README.md), [frozen protocol](protocol.json), [complete results](results/comparison.json), [decision](results/decision.json), and [verification](results/verification.json).
