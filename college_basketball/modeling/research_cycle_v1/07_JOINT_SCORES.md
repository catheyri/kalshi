# 7. Joint pace/PPP and regulation score distributions — completed

Dependence-aware score distributions are a useful challenger, but the development gain is modest. They do not resolve the existing efficiency model's home-margin bias.

## Construction and chronology

We join the frozen pregame drift forecasts to the existing selected efficiency model, `log_combined_hflat_l8_r0.5`, by game, team, date and possession-label identity. No season-end team rating is substituted into historical forecasts. Means initially equal predicted pace times predicted PPP.

Calibration starts in 2025 with a 100-game prior: pace variance 16 and each PPP variance 0.14². Each forecast uses only residuals from games at least two UTC dates earlier. Component calibration uses strict exposure games. Score benchmarks distinguish strict-only and all-reconciled-score calibration. All score-eligible games remain in evaluation: 5,752 in 2026, including 595 without strict usable exposure.

We compare:

- Independent pace/PPP errors, retaining the **same shared pace draw** for both teams.
- Half or full off-diagonal component dependence.
- Direct score residuals with independent teams, joint strict-only calibration, or joint all-score calibration.

For the component models, exact first and second moments of Gaussian pace times Gaussian PPP include the pace–PPP covariance correction to the mean. A bivariate Gaussian matches those moments. This is an explicit approximation to the product distribution, not an exact product-normal likelihood. Residual second moments are shrunk toward the prior; a zero conditional error mean is assumed rather than fitting a new bias correction. Direct score benchmarks avoid the possession denominator altogether.

## Results

Selection minimizes the average of total and margin negative log densities on all reconciled 2025 regulation scores. Lower values are better.

| Candidate | 2025 average NLL | 2026 average NLL | 2026 total CRPS | Margin CRPS | Total 90% coverage | Margin 90% coverage |
|---|---:|---:|---:|---:|---:|---:|
| Independent components | 4.04291 | 4.07247 | 9.2682 | 6.8566 | 89.38% | 92.63% |
| Half component dependence | 4.04034 | 4.06978 | 9.2671 | 6.8440 | 89.59% | 91.67% |
| Full component dependence, selected | **4.03831** | **4.06852** | **9.2661** | **6.8370** | **89.76%** | **90.49%** |
| Independent score errors | 4.05572 | 4.09278 | 9.3139 | 6.9028 | 85.15% | 94.11% |
| Joint score errors, strict calibration | 4.04142 | 4.07197 | 9.2733 | 6.8431 | 89.27% | 90.91% |
| Joint score errors, all-score calibration | 4.04179 | 4.07200 | 9.2733 | 6.8431 | 89.29% | 90.92% |

Selected minus independent-component average NLL is −0.00396, with a week-block 95% interval of **−0.00733 to +0.00018**. Thus the development direction is encouraging but not independently conclusive. Total and margin MAE for the selected model are 13.146 and 9.573 points. Positive home-margin bias remains **+1.360 points**; reasonable unconditional coverage does not repair a biased center or demonstrate calibration at specific betting thresholds.

## Dependence and denominator audit

On 2026 strict games, pace error correlations with home and away PPP errors are −0.013 and −0.106. The two PPP errors correlate +0.193; the two **direct score errors** correlate +0.286. Estimated-label games show corresponding PPP cross-correlation +0.236 and score-error correlation +0.326.

These are empirical associations, not causal basketball mechanisms. Possession count error appears in both pace and PPP denominators. Moreover, the shared pace approximation differs from each team's own count: the mean absolute team-count difference is 0.669 possessions on strict games. The direct score benchmark demonstrates that some useful score dependence exists without relying on a possession denominator, while also capturing count imbalance and omitted mechanisms. It remains a necessary benchmark for future work.

## Disposition and follow-up

Advance full component dependence alongside the direct joint-score benchmark. Keep the existing point models unchanged pending new confirmation. Next test context-dependent score variance, residual home/away bias and calibration across expected margin/total ranges. Coordinate any efficiency changes with that model's separate research stream; do not assume its earlier bias challenger succeeded.

These are continuous **regulation-only** distributions. No overtime model, final-score market settlement mapping, timestamped betting quotes, transaction costs or profitability test was run. Those are separate prerequisites for assessing a tradable edge. The reserved future protocol is described in [PROSPECTIVE_PROTOCOL.md](PROSPECTIVE_PROTOCOL.md).

Runner and moment equations: [study07_joint.py](study07_joint.py). Frozen inputs, selected candidate, full score/strict results, temporal audits and dependence diagnostics: [07_joint artifacts](../results/research_cycle_v1/07_joint/).
