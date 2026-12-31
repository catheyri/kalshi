# Context and rating uncertainty: chronological calibration results

## Outcome

The requested connection is implemented, including a fully connected model and ablations. Efficiency-rating uncertainty provides most of the measurable improvement. Better pace uncertainty alone helps less, and adding all components is not the best validation choice.

Both the selected model and the fully connected model improve average proper scoring on the 2026 development comparison. Early-game margin coverage improves substantially. Some mature-game totals remain too narrowly distributed, and the existing home-margin bias remains because every candidate uses identical point forecasts.

## Information and evaluation policy

The frozen original drift mean and selected efficiency v0 mean are retained. Season ending 2024 supplies rating priors and pace-variance history; 2025 selects variance settings; 2026 evaluates locked finalists. Daily fitting and residual calibration use games starting at least two UTC dates earlier. The 2025 joint-error covariance starts with the same 100-game prior as the previous joint study. Its context pace estimate additionally uses 2024, exactly reproducing that earlier pace experiment when rating multipliers are zero.

The preparation step reproduced 11,516 archived efficiency forecasts, checked the previous joint covariance, and matched the existing context pace variance. All game/team/date identities are checked. Calibration includes strictly eligible exposures; all reconciled regulation scores remain in evaluation: 5,764 games in 2025 and 5,752 in 2026. Early coverage uses 883 score-eligible 2026 games, rather than the smaller strict-only pace cohort.

These years were already examined by the project. The comparison is chronological and its new settings were locked before replay, but it is **development evidence, not a fresh project-wide test**. Thirty-two correlated candidates were considered. Reported week-block intervals do not correct for that entire search.

## Rating covariance and subtraction

The pace filter already supplies a pregame latent variance, including static coefficients, the team random walks and the unobserved lag gap. We use that archived quantity.

For efficiency, let H be the penalized Hessian of the frozen log-mean objective, X the two pregame design rows and D the diagonal matrix of predicted PPPs. The base uncertainty proxy is:

```text
U_efficiency = 0.02 × D × X × inverse(H) × transpose(X) × D
```

This includes uncertainty in team offense/defense and shared league/context coefficients, with the covariance between the two PPP predictions. The original objective estimates means; its curvature is not automatically calibrated as a posterior covariance. Multipliers {0, 0.5, 1, 2} are therefore evaluated. The previous-season prior mean is held fixed; current-season prior precision represents uncertainty under the original empirical-Bayes convention. Uncertainty in the prior's own estimation is not separately propagated.

Combine the pace term and two-PPP block into U. Cross pace/efficiency **parameter** covariance is set to zero because the separately fitted models do not identify it. Dependence remaining in historical errors is retained in the background covariance; this does not prove that all such dependence is intrinsic game randomness.

For a game g, let r_i be historical pregame component forecast errors, U_i their original pregame rating covariances, C0 the existing total-error prior, and k=100:

```text
S_g       = (sum_i r_i r_i' + k C0) / (n + k)
Ubar_g    = (sum_i U_i      + k U_g) / (n + k)
B_g       = positive_covariance(S_g - Ubar_g)
C_g       = B_g + U_g
```

When no positive-covariance correction is needed, this equals:

```text
C_g = S_g + n/(n+k) × (U_g - average_observed_U)
```

Thus an equally uncertain matchup receives no additional global variance; a less-established matchup gains variance relative to the historical mix, and a better-established matchup can lose it. The total-error startup prior cancels consistently rather than receiving an extra rating term.

The context variant applies the same subtraction to the original early-history / strength-mismatch / neutral pace cells, retaining their 100-game shrinkage. It rescales the background pace row/column consistently, then adds U. The full component covariance is propagated through the exact Gaussian-product second moments, including quadratic terms. The resulting Gaussian score approximation is centered on the **same frozen score means** for all candidates; changing covariance does not move the forecast center in this experiment.

If the estimated background is not positive definite, it is projected in standardized component units with a small positive eigenvalue floor. The selected and fully connected variants each needed this for 2 of 5,764 validation games, and **zero** comparison games. Across all 32 validation configurations there were 940 candidate-game projections, concentrated in more aggressive settings; these are not 940 distinct games. There were no context-variance floor activations. Floors are audited rather than hidden and limit an exact cancellation claim in those exceptional cases.

## Candidate selection and aggregate results

Settings were fixed in [config.json](config.json): context off/on × four pace multipliers × four efficiency multipliers. Selection minimizes average total/margin negative log density on all reconciled 2025 scores. The original distribution and five distinct family winners were locked before the comparison.

| Candidate | Pace multiplier | Efficiency multiplier | 2025 NLL | 2026 NLL | 2026 average CRPS |
|---|---:|---:|---:|---:|---:|
| Original joint distribution | 0 | 0 | 4.038311 | 4.068518 | 8.051533 |
| Context pace only | 0 | 0 | 4.038203 | 4.068126 | 8.050919 |
| Context + pace ratings | 2 | 0 | 4.038122 | 4.067839 | 8.050482 |
| **Selected: efficiency ratings, no pace context** | 0 | 2 | **4.035321** | **4.064115** | **8.044341** |
| Context + efficiency ratings | 0 | 2 | 4.035663 | 4.064406 | 8.045173 |
| Fully connected: context + both rating types | 0.5 | 2 | 4.035703 | 4.064417 | 8.045232 |

Lower is better. CRPS is averaged over total and margin, in points. For the selected model, average NLL improves by 0.004403, with paired calendar-week 95% interval **−0.010925 to −0.000459** over 23 weeks. Average CRPS improves by 0.007193, interval **−0.018392 to −0.000405**. Its bivariate score NLL also improves, from 7.44212 to 7.43289.

The fully connected model improves average NLL by 0.004102, interval **−0.010731 to −0.000079**. Its CRPS improvement is less certain: interval −0.017653 to +0.000664. Its slightly worse result is retained; we did not replace the validation winner after inspecting 2026.

The winning efficiency multiplier is at the upper edge of the declared grid. This establishes a useful challenger within that grid, not a global optimum or a precisely estimated posterior scale.

## Calibration by available history

“Early” means either team has fewer than five available previous games. “Established” means both have at least fifteen. These flags determine evaluation slices; the parameter covariance itself depends on the fitted information matrix, including opponents and weighted exposures, rather than just counting games.

| 2026 slice | Games | Original total / margin 90% coverage | Selected coverage | Fully connected coverage |
|---|---:|---:|---:|---:|
| All reconciled scores | 5,752 | 89.76% / 90.49% | 89.48% / 90.14% | 89.41% / 90.14% |
| Early, 0–4 | 883 | 87.09% / 85.96% | **89.92% / 90.60%** | 90.94% / 90.60% |
| Intermediate, 5–14 | 1,654 | 89.24% / 89.60% | 89.54% / 89.66% | 89.36% / 89.66% |
| Established, 15+ | 3,215 | 90.76% / 92.19% | 89.33% / 90.26% | 89.02% / 90.26% |

Aggregate coverage alone hid early undercoverage and established-team margin overcoverage. The new model reallocates uncertainty between those groups.

| Average predictive SD, total / margin | Original | Selected | Fully connected |
|---|---:|---:|---:|
| Early games | 16.36 / 12.82 | **17.72 / 14.51** | 18.31 / 14.53 |
| Established games | 16.02 / 12.07 | **15.40 / 11.26** | 15.26 / 11.26 |

For early games, the mean squared standardized error changes from 1.186 to 1.007 for totals and from 1.277 to 0.976 for margins in the selected model; a calibrated zero-bias distribution targets one. On established games, selected total errors remain somewhat larger than their predicted variance (1.066), and the fully connected value is 1.086. The new model is not perfectly calibrated in every subgroup.

All 50/80/90/95% coverage, widths, PIT summaries, proper scores, strict/estimated/unavailable exposure slices, pace strata and parameter-uncertainty slices are preserved in [comparison.json](../results/joint_uncertainty_v1/comparison.json). The high-uncertainty threshold was fixed from the 2025 feature distribution, not selected against 2026 errors.

## Point forecasts and limits

Score means remain exactly equal across models. Total bias is +0.119 points and home-margin bias is **+1.360 points**. No variance method can remove that shifted center. The efficiency model's separate venue-bias work remains relevant.

These are continuous regulation-score distributions. No overtime, integer-score/tie handling, lineup scenarios, current-season ingestion or betting-price/settlement backtest was added. All uncertainty components are model based; noise, count error and structural misspecification cannot be perfectly separated from this archive alone.

## Verification and follow-up

All **16 new tests passed**, without skips after preparation. They cover exact baseline/context parity, no-double-counting identities, cold-start versus better-informed covariance, independent Hessian calculations, positive definiteness, team exchange, current/previous-date and future-season exclusion, decomposition of score covariance and simulation moments. The CLI was exercised with 20,000 draws. The read-only verification reproduced all six finalists and confirmed that original models, data and the prior research-cycle archive are unchanged. See [verification.json](../results/joint_uncertainty_v1/verification.json).

Keep `ctx0_p0_e2` as the leading variance challenger and `ctx1_p0.5_e2` as the requested fully connected alternative. Register any new prospective comparison separately; preserve the existing research-cycle protocol. Useful later studies are a wider predeclared efficiency-scale grid, uncertainty in season-start priors, bootstrap/sandwich sensitivity to the curvature approximation, cross-model parameter dependence, and context-specific PPP game variance. These require new evidence rather than continued selection on 2026.
