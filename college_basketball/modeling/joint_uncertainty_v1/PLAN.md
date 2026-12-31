# Joint context and rating uncertainty: implementation and evaluation plan

Recorded before fitting/evaluating this challenger, December 30, 2026.

## Scope

Connect the existing context-dependent pace variance to the joint regulation-score distribution. Add a calibrated measure of uncertainty in pace and efficiency ratings without adding it twice. Preserve all existing release sources, artifacts and prediction defaults. Keep score means fixed at the original joint-component forecasts so variance changes cannot receive credit for changing the point forecast or its bias.

## Uncertainty construction

- Pace rating uncertainty: use the original Gaussian drift filter's pregame latent variance, including its lag-gap process variance.
- Efficiency rating uncertainty: replay the frozen log-link efficiency model, reproduce its archived means, and project the inverse penalized Hessian through both teams' PPP prediction gradients. Retain cross-team parameter covariance. The curvature is a relative information measure, **not a calibrated Poisson predictive variance**. Start at scale 0.02 and select a multiplier by chronological validation.
- Form a block-diagonal rating covariance U for pace and the two PPPs. Cross pace/efficiency parameter dependence is not identified by these separate fits; residual game dependence remains estimated. This is an explicit approximation, not a complete joint Bayesian posterior.
- Historical forecast errors already contain rating uncertainty. Estimate background error covariance from lagged residual second moments **minus their own pregame rating covariances**, then add the upcoming game's U once. Use shrinkage and standardized positive-semidefinite projection, auditing every correction.
- Treat the 100-game startup covariance as a prior on **total** errors: pair its pseudo-observations with the upcoming U before subtraction. This prevents adding rating uncertainty on top of an unchanged total-variance prior. With constant historical and current U, the global decomposition must reproduce the original total covariance unless a numerical floor is needed.
- Replace background pace variance with the context estimate after the same subtraction. Retain the existing early-history / mismatch / neutral cells and their 100-game shrinkage. Use 2024 pace history exactly as the existing context estimator does. With zero rating multipliers, this must exactly reproduce the archived context pace variance.
- Project component covariance into score covariance with the existing exact product moments; use a Gaussian score approximation centered on the same frozen means for every candidate. Ordinary game variability, source noise and model misspecification remain mixed in the background residual covariance; do not call the decomposition causally identified.

## Chronology and candidates

2024 warms up rating models and pace-variance history. Fit/score all candidates sequentially on season ending 2025, using only games starting at least two UTC dates earlier. Lock choices and source/input hashes before replaying 2026. Both years have been inspected by this project; report development comparisons, not a fresh holdout. Do not use the future January–March 2027 period.

Grid: context pace variance off/on × pace rating multiplier {0, 0.5, 1, 2} × efficiency rating multiplier {0, 0.5, 1, 2}, 32 candidates. The all-zero/no-context case is the exact frozen joint-distribution baseline. Freeze the overall winner and the best of these diagnostic families: context-only; context+pace uncertainty; context+efficiency uncertainty; context+both uncertainties; rating uncertainty without context. Include the unchanged baseline in the comparison. Do not choose a new variant from 2026 results.

Primary criterion: average negative log density of regulation total and home margin on all reconciled score games in 2025. Secondary: total/margin CRPS, 50/80/90/95% coverage, widths, standardized residual second moments and signed bias. Also evaluate bivariate score log density and calibration by available team history, predicted pace, label tier and parameter uncertainty. Use paired calendar-week bootstrap intervals for differences, with multiplicity/reused-season caveats.

## Checks and deliverables

Meaningful tests must verify: original mean and covariance reproduction; absence of current/previous-date and future-season leakage; inverse-curvature calculations against an independent dense solve; covariance symmetry/positive definiteness; team-swap symmetry; constant-uncertainty cancellation; new-team versus well-observed uncertainty behavior; empirical context variance parity; decomposition of propagated score variance; and simulation moments.

Deliver a reusable covariance/simulation module, reproducible preparation/tune/compare commands with overwrite protection, pinned artifacts and temporal audits, a report with all validation candidates and locked comparison results, and a clear disposition. Any revised prospective protocol is a new proposal and cannot silently modify the already frozen research-cycle protocol. No automatic model promotion, overtime modeling, or market-edge claim.
