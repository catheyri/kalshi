# Early efficiency persistence

Early realized team efficiency provides very little positive information about its later efficiency beyond archived pregame expectations. The observed pattern is consistent across the first half and the first 5/10 minutes of either half. A small shared-game signal remains. This does not establish a causal hot-hand or compensation effect. No default model changed.

## Design and scope

The primary analysis uses 5,708 training games from season 2025 and 5,713 evaluation games from season 2026, with two team observations per game. All coefficients used for evaluation predictions were fitted on 2025. The 2026 season was previously inspected in other project research, so this is a chronological historical evaluation, not a newly untouched holdout. The 2024 season is not part of the incremental-prediction study because the archived combined pregame forecasts cover 2025–2026.

The baseline calibrates pregame own/opponent PPP, pace, venue and season progress. For second-half 5/10-minute tasks, it also uses the first-half results already known before that half started. Separate models add score-margin, observed pace and foul-count controls. Early and future outcome windows are disjoint; overtime is excluded. Confidence intervals for coefficients cluster both teams within games; paired prediction-loss intervals also use calendar-week resampling.

Halftime denominators are previously reconstructed own-team possession counts. Within-half windows use FGA + 0.44 FTA − OREB + TO; these are approximate exposures, not certified short-window possession counts. Boundary scoring is crosschecked between NCAA and ESPN. The evaluation samples retain 5,666–5,689 games for short windows, 99.2–99.6% of the eligible population. Training windows retain 5,098–5,141 games, about 89–90%, mainly because older source score windows could not all be reconciled.

## Own-team and shared-game signal

Slopes below describe the fraction of an early efficiency surprise that carries into future efficiency after controlling for the baseline. They are descriptive evaluation-season estimates; evaluated forecasting coefficients came only from the training season. Own-team models use only that team’s early surprise; shared-game models aggregate both teams’ points and exposures.

| Observation → prediction | Evaluation games | Own-team carryover (95% CI) | Combined-game carryover (95% CI) |
| --- | ---: | ---: | ---: |
| First half → second half | 5,713 | -4.0% (-5.7 to -2.2%) | 6.5% (4.0 to 9.0%) |
| 1st half: first 5 → remaining 15 min | 5,675 | 0.7% (-0.3 to 1.7%) | 3.6% (2.1 to 5.1%) |
| 1st half: first 10 → remaining 10 min | 5,689 | 0.5% (-1.3 to 2.3%) | 6.3% (3.7 to 8.9%) |
| 2nd half: first 5 → remaining 15 min | 5,666 | -1.1% (-2.1 to -0.1%) | 2.1% (0.6 to 3.6%) |
| 2nd half: first 10 → remaining 10 min | 5,682 | -2.5% (-4.3 to -0.7%) | 4.3% (1.7 to 6.8%) |

For first half → second half, the raw same-team efficiency correlation is 0.103, falling to −0.039 after subtracting the pregame PPP expectations. The negative coefficients are small predictive associations; they do not mean a team is owed makes after misses. Opponent performance, relative score, subsequent strategy, and residual measurement effects can all contribute. The two teams’ shared efficiency surprise carries forward only about 6.5% at halftime: a shared +0.20 PPP surprise corresponds to about +0.013 future PPP, roughly 0.9 combined points over 34 possessions per team.

## Forecast comparison

RMSE changes compare each update with a separately calibrated pregame/context baseline. Negative values below mean improvement. The fixed-100 comparator mimics the positive PPP shrinkage rule with the chosen analysis exposure, while re-estimating its baseline calibration on training data. It is a diagnostic of updating PPP, not an end-to-end ablation of the live engine’s nonlinear shot probabilities, state hazards or overtime.

| Task | Learned own + opponent update | Fixed 100-possession-prior update | Learned update after state controls |
| --- | ---: | ---: | ---: |
| First half → second half | -0.74% | +4.38% | -0.19% |
| 1st half: first 5 → remaining 15 min | -0.06% | +0.73% | -0.06% |
| 1st half: first 10 → remaining 10 min | -0.10% | +0.96% | -0.04% |
| 2nd half: first 5 → remaining 15 min | -0.15% | +1.18% | -0.02% |
| 2nd half: first 10 → remaining 10 min | -0.26% | +1.40% | -0.07% |

The learned two-team update reduced halftime PPP RMSE from 0.19527 to 0.19383 (0.74%), with a negative squared-error change under both game and week bootstrap intervals. The fixed positive update worsened it to 0.20382 (4.38%). After margin/pace/foul controls, the learned update improved halftime RMSE only 0.19%, and short-window improvements were 0.02–0.07%. Adding the team’s own surprise alone improved halftime RMSE just 0.08%; most of the useful two-team relationship is not persistence of that team’s own hot/cold performance.

## The expected efficiency level changes by half

| Season | First-half PPP | Pregame full-game PPP | Second-half PPP |
| --- | ---: | ---: | ---: |
| 2025 | 1.018 | 1.065 | 1.110 |
| 2026 | 1.041 | 1.089 | 1.133 |

In both seasons the first half is about 0.048 PPP below the full-game prior and the second half about 0.044 above it. The current live PPP update compares observed first-half scoring against that full-game prior and shifts its latent PPP inputs downward by about 0.011 on average at halftime. The event engine already has state-dependent behavior, so these aggregate differences should not simply be added to its forecasts. They motivate testing updates centered on the model’s expected scoring for the observed phase, as well as an update-disabled ablation.

## Behavior versus made-shot outcomes

Exploratory component models show more persistence in three-point attempt share, free-throw attempt rate, offensive rebounds per field-goal attempt and turnover rate than in effective field-goal percentage. At halftime, early three-point attempt share reduced later three-point-share RMSE by 8.86%; early eFG% reduced later eFG% RMSE by only 0.06%. However, these models control for pregame PPP, not component-specific team/opponent priors. They do not yet establish how much new in-game information remains after known team styles are included. Predicting a component better also does not guarantee a better total or spread forecast. Adding all components to the state-controlled PPP model improved halftime PPP RMSE by only 0.25%, and did not consistently improve short-window PPP forecasts.

## Checks and interpretation

The weak own-team signal survives restriction to strict-count games, alternate free-throw exposure coefficients (0.40 and 0.475), and removal of the final two minutes from short-window future targets. These checks do not remove every boundary or denominator approximation. No lineup or player-foul information is used in this study; reliable causal lineup changes remain a possible source of conditional persistence. Coefficient intervals are pointwise, without correction for the exploratory component comparisons.

All frozen live-model source/data hashes were verified before and after analysis. Saved analysis rows, protocols, input hashes, regression coefficients, coverage, intervals, and sensitivity results are available alongside this report. Existing priors use archived pregame forecasts; the efficiency archive’s chronology checks exclude same-day/previous-day future outcomes.

## Recommended next experiment

1. Replay the full live simulator with the current efficiency update, no raw efficiency update, and an update centered on expected efficiency for the observed phase. Fit any weight on the earlier season, then compare later-season totals/spreads and distribution scores, including cold/hot starts.
2. Calibrate free-throw trip rates and bonus transitions by game state, distinguishing actual foul/lineup information from noisy made-shot results.
3. Test shared-game updates separately from team-specific updates. Add pregame component priors before interpreting attempt-share or foul-rate persistence as new live information.
4. Keep the tied-late overtime probability audit separate: overtime created the Hampton forecast spike and changes distribution shape even without any efficiency-learning effect.

No default changes, new prospective evaluation window, or automation were introduced.
