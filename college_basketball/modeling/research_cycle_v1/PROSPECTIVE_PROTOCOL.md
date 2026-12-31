# Reserved confirmation protocol — January 1 to March 31, 2027

Written December 30, 2026. This protocol is saved but **not executed or scheduled**. Outcomes in the reserved period are not yet available. November–December 2026 (season ending 2027) has already been inspected elsewhere in this project and is development history, not an untouched confirmation sample.

## Freeze before the first forecast

Preserve this research cycle's input/code/artifact hashes and register the exact production ingestion and prediction versions before January 1. If that cannot happen in time, choose a later start prospectively; do not backfill unrecorded forecasts and call them prospective. No feature choice, hyperparameter, source repair policy or eligibility rule may be selected using outcomes in the reserved interval.

Use three paired comparisons, each with a single primary metric:

1. **Pace mean:** original stable-season-plus-drift model versus the 2025-selected combined context model. Primary: strict-label regulation-pace MAE. Both use monthly drift SD 1, prior precision 5, team carryover 0.5, observation SD 4, baseline/context precision 20 and combined training with the existing reliability weights. The context challenger uses `conference`, `season_progress`, `neutral`, `rotation_change`, `rotation_missing`, `adjusted_mismatch`, `jan_hinge`, `march_hinge`, `short_rest`, `rest_sum`, `repeat_opponent`. Strength-proxy settings remain fixed in `prepare.py`.
2. **Pace uncertainty:** fixed Gaussian SD 4 versus the selected previous-error context Gaussian, with the same original pace mean on both sides. Primary: strict-label negative log density. Keep the three binary context factors and 100-game variance shrinkage fixed. Report 50/80/90/95% coverage and widths.
3. **Score dependence:** independent versus fully joint component errors, sharing pace across teams in both cases, using the frozen original drift mean and efficiency v0 means on both sides. Primary: average regulation-total and regulation-margin negative log densities on all reconciled score outcomes. Retain the direct joint-score benchmark as descriptive. Component moment equations, prior and shrinkage stay fixed in `study07_joint.py`.

These isolated comparisons avoid crediting a distribution change for a different mean forecast. Do not silently replace efficiency v0 with a concurrent model revision. Any additional combined model, roster correction, interaction or efficiency version is exploratory and needs its own declared comparison.

## Required data and forecast archive

- First integrate and certify season-2027 count/period/player data under the existing contracts. The current consolidated dataset ends in season 2026; the separate efficiency-bias archive is not automatically a complete interchangeable pace feature panel.
- Initialize each season-2027 model from the corresponding previous-season fit. Assimilate only information genuinely available before prediction. For retrospective feature builders, retain the conservative two-UTC-date lag until source availability timestamps justify a different rule.
- Archive scheduled tipoff, prediction timestamp, team identities, source versions, label-tier policy, pregame context, pace/PPP means, distribution parameters and code/input hashes. Record cancellation/postponement handling explicitly. Keep every scheduled forecast, including later-excluded labels.
- Use only pregame fixtures and projected minutes known at the time. Log late roster/coach updates without overwriting earlier snapshots. Do not use eventual minutes or repaired final timelines as live-known features.
- Freeze outcome reconstruction policy independently of prediction errors. Preserve raw, corrected, uncertain and unavailable outcomes with reasons; evaluate candidate and baseline on the same retained population.

## Analysis and promotion rule

Do not inspect candidate-versus-baseline performance for retuning during the window. Operational data-quality monitoring can continue without selecting by forecast errors. Publish failures and missing-forecast coverage.

After March 31 and the ordinary source/label finalization delay, compute paired differences and resample whole UTC calendar weeks (20,000 replicates, seed 20261230). Report two-sided 95% intervals descriptively. For the three primary upgrade claims, require the Bonferroni one-sided **98.33% upper bound below zero**. These limited-week bootstrap intervals remain approximate; include calendar-month and source-quality sensitivity checks.

Require a practical improvement as well: at least 0.01 possession in pace MAE or 0.002 in the applicable negative-log-density score. Report RMSE, signed bias, first-five-game performance, conference status, neutral venue and high-rotation slices; do not hide a materially worse subgroup behind the aggregate result. Sparse subgroups are inconclusive rather than proof of safety. Pace and score coverage near the desired rate must be assessed alongside interval width and bias. Promotion remains a reviewed decision, not an automatic response to one p-value.

If the window has fewer than ten usable weeks or 1,500 common scored games, call it insufficient and predeclare an additional period before observing that period's comparative results. Do not keep extending until significance appears. A miss stays a miss; revise the model only in a new development cycle.

## Work deliberately outside this protocol

Possession-duration, live-state and on-court player models await the timing/lineup certificates in [06_TIMING.md](06_TIMING.md). Coach-specific preseason priors await a complete dated tenure/roster history. A betting backtest needs timestamped quotes, settlement and overtime rules, executable prices, fees, limits and independent evaluation. This protocol establishes forecast evidence, not profitability.
