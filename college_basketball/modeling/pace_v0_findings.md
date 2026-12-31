# Pace v0 findings and next experiment

This interpretation was written after the locked 2026 test. It does not change the fitted algorithm, selected artifact or reported evaluation. See [the full results](pace_v0_report.md) and [implementation](README.md).

## Decision

Keep the preregistered selection as the first artifact: **flat within-season weights, team shrinkage λ = 5, prior-season carryover = 0.5**, with calendar and lagged-rotation features. Strict labels have unit training weight; estimates retain the existing lower heuristic weights. All headline scores use strict labels only.

This choice follows the declared validation rule, not a claim that flat weights achieved the lowest numerical error. The best 30-day challenger had slightly lower 2025 validation MAE, **3.136 versus 3.153**, but its paired improvement interval included zero. The rule therefore retained flat weights. The test was subsequently evaluated once without changing settings.

On **5,157 games in the season ending 2026**, the selected model's MAE was **3.166 possessions per team**, RMSE **4.028**, and prediction-minus-observation bias **+0.038**. The raw-team-average benchmark had MAE **3.591** and the league benchmark **4.044**. Improvement over the raw-team benchmark was **0.425 possessions**, approximately **11.8%**, with a week-block interval of **0.372 to 0.470** possessions. These are regulation pace forecasts, not point-total forecasts.

The exported artifact is a historical fit as of **2026-04-09**. It has not been recalibrated for the current 2026–27 season.

## What the time-decay comparison says

The concern about apparent pace drift was justified as a modeling hypothesis. Explicit context explains much of the predictive advantage that decay has in a team-only model. It does **not** establish that teams never change pace or that time weighting is useless.

The following comparisons use the combined training lane; each flat or decayed configuration was selected on 2025 before testing:

| Feature bundle | Flat test MAE | Decayed test MAE | Decay advantage |
| --- | ---: | ---: | ---: |
| Team effects only | 3.376 | 3.183 (14 days) | 0.194 |
| Add calendar/conference/venue/mismatch | 3.187 | 3.139 (30 days) | 0.047 |
| Add lagged rotation change/missingness | 3.166 | 3.127 (30 days) | 0.039 |

The final 30-day challenger's test advantage was small but its week-block interval excluded zero: **0.007 to 0.072 possessions**, about **1.25%** lower MAE. We should retain it for the next evaluation. The strict-only rotation comparison was similar but less decisive: an advantage of **0.032**, with an interval spanning zero. Intervals are descriptive uncertainty estimates across calendar weeks; they do not resolve all team dependence or multiple comparisons.

These comparisons also retune shrinkage jointly: flat finalists used λ = 5, while decayed finalists used λ = 1. Therefore they compare complete forecasting procedures, not a causal effect of changing the half-life alone. Decay changes both which observations matter and how strongly the prior pulls relative to the effective sample size.

## Schedule and personnel evidence

Conference games in the strict test cohort averaged **67.218** possessions; nonconference games averaged **69.438**. Selected-model residual means were approximately **+0.010** and **−0.122** possessions respectively, measured as actual minus predicted. Across 1,090 team-seasons with sufficient early and late observations, raw January–April pace averaged **1.783 possessions below** November–December, with a median absolute team change of **2.028**.

Those raw differences combine schedule, opponents, game states, calendar, personnel and label selection. They cannot tell us that conference membership itself slows a game or that an individual team's preferred pace changed. However, the out-of-sample feature comparison is useful: adding the calendar bundle to the flat team model improved MAE by **0.190**, much more than the subsequent **0.020** improvement from the rotation bundle.

The calendar bundle includes conference-game status, season progress, neutral venue and a pregame mismatch proxy based on prior scoring margins. It is not a clean estimate of any one component. The mismatch proxy is not a fully opponent-adjusted team-strength rating.

The rotation feature compares prior player-minute shares over the last three eligible games with earlier-season shares. It measures **how much** the rotation changed, not **which players** make a team faster or slower. Missingness is modeled separately, and can still correlate with season stage. Thus this first test supports investigating personnel, but provides no evidence that a proper on-court player model would be unimportant. No coach-history dataset was available for this experiment.

## Concrete next experiment

1. **Isolate the season and schedule features.** Fit team-only plus each individual addition, then combinations: conference status, season progress, neutral venue and an opponent-adjusted pregame strength mismatch. Replace the single linear season-progress term with a small preregistered piecewise trend, and allow a conference-phase interaction only if it improves chronological validation. Report early-season, conference and tournament performance separately.
2. **Keep both structural and adaptive team estimates.** Compare flat season effects, the existing 30-day challenger, and a slowly evolving team effect with shrinkage toward a season/coach prior. Check whether changes persist after controlling for schedule and calendar. Expand λ below 1 on development data if desired, because the decayed finalists hit the current grid's lower boundary.
3. **Make personnel changes directional.** Use only lagged expected minute shares to estimate regularized player contributions, initially without relying on reconstructed on-court stints. Compare against the existing unsigned rotation-change proxy and a missingness-only ablation. Add coach continuity/change and roster continuity priors only after collecting season-dated, auditable identities.
4. **Reserve a new evaluation period.** Develop those changes using the existing development seasons, declare the selection rule and freeze the next period before scoring it. Reusing 2026 to choose a better model would make it development evidence, not another untouched test. Current-season deployment additionally needs dated input updates, availability checks and an as-of fitting pipeline.

The existing validated counts support this game-level work. Score/time-left-dependent possession duration and on-court player effects still need their own validated event/stint labels. They should not be inferred from a count certificate.

## Verification

- All 18,835 scheduled games retained in the full denominator; 16,573 strict, 1,928 estimated and 334 unavailable labels.
- Full reproduction of the 1,000 frozen reference cases, including all 885 strict-eligible cases and their period count proofs.
- Raw inputs, frozen reconstruction/validator and reference caches hash-verified.
- Fifteen model tests passed, including synthetic schedule adjustment, shrinkage, carryover, batch/online agreement, overnight/same-day/future leakage, player-minute validation and inference symmetry.
- Historical artifact loaded successfully through the prediction CLI. No raw source data or possession engine changes were needed.
