# Plan: a pace-based, state-dependent college basketball model

Created December 29, 2026. **Implementation update: the first opponent-adjusted pace regression is in [modeling README](README.md), with chronological comparisons in [the results report](pace_v0_report.md).** The implementation uses frozen v3.2 count labels and subsequently collected player boxes. The source inventory and validation figures below preserve the earlier planning snapshot; consult the implementation manifests for the later pinned inputs. State-dependent efficiency, timing, and player effects remain future work. Scope: men's college basketball, initially the three completed seasons ending 2024–2026. Keep all code, environments, inputs, and outputs inside `college_basketball/`.

## 1. Objective and architecture

Build a joint distribution of final scores, totals, margins, and winners from either a pregame starting state or a partially observed live state. Pace and points per possession (PPP) must eventually vary with opponent, time remaining, score, possession origin, foul/bonus state, and players on court.

Start with a deliberately simple opponent-adjusted pregame benchmark. Preserve it to measure whether each refinement helps. The intended engine is a **state-transition simulator with variable elapsed time** (a semi-Markov model), rather than a permanently fixed PPP and pace for each team.

At each step it models:

```text
current state + pregame team/player strength + information observed so far
    -> elapsed game-clock time, next event, points for either side, next state
    -> repeat until regulation ends; simulate overtime if tied
    -> distribution of final scores, totals, margins, winners
```

Use one state schema and one forecast interface throughout. Early versions leave unsupported fields unknown and use team-level fallback distributions. They must not invent lineups, clock readings, or possession ownership to satisfy the schema.

Research rationale: [R1–R11 and proposed experiments](../research/basketball_modeling_reading_list.md). Model choices and thresholds below are proposals to preregister before implementation, not measured performance claims.

## 2. What we actually have

Inspected the local manifest, DuckDB schemas, selected aggregate coverage, and validation reports on December 29. The [data snapshot](../research/modeling_data_snapshot_20261229.json) records the read-only queries, counts, report versions, and input manifest hash. Raw-data checksums are in the existing manifest; this planning task did not recompute all 2.73 GB of hashes.

| Existing source | Available information | Appropriate use / limit |
| --- | --- | --- |
| `data/bulk/basketball.duckdb`: `ncaa_pbp` | 47,433,355 events across 102,693 games, seasons 2010–2027 | Main event corpus; includes upstream processing, repairs, possession and lineup labels that need independent gates |
| `ncaa_possessions` | 14,302,451 provider possession rows | Comparison/diagnostics; not approved training chronology |
| `espn_pbp` | 30,718,995 events across 89,669 games | Cross-source checks, clocks, actions, players; derived probabilities/labels are not observed truth |
| Both schedules and both team-box datasets | IDs, dates, scores, shooting/rebounds/turnovers; ESPN venue/neutral fields | Game backbone, final-score outcomes, box baseline, and source reconciliation |
| Reconstructed game artifacts | Counts, per-period proofs where present, provenance, quality flags | Approved game/period counts only at their certified granularity |
| NCAA lineup columns and ESPN substitutions | Candidate ten-player names/IDs and IN/OUT events | Raw material for a later stint audit; not an already validated lineup dataset |

There are **126 verified bulk files**, 18 season labels, and seven dataset families. Season labels are ending years: 2024 means 2023–24. The completed ESPN schedule has 6,243 / 6,292 / 6,300 games in 2024 / 2025 / 2026. The NCAA archive has 18,833 distinct games across those seasons. These are different populations; match by identity rather than forcing the totals to agree. The 2027 archive is partial, with the latest completed schedule date in this snapshot December 27, 2026.

### Evidence levels must remain separate

- Frozen [v2 evaluation](../possession/evaluations/v2_0_0/validation_report.md): 606/1,000 games pass game-level pace gates; **zero** pass detailed possession-feature eligibility. This is coverage, not an accuracy rate or an approved all-season training set.
- At inspection, `reconstruct.py` identifies itself as v3. The [v3 contract](../possession/methodology_v3.md) adds count certificates and changes reference gates. The `v3_known_results.json` captured in our snapshot (2026-12-29 18:54:26 UTC report) has 1,341/1,671 accepted known games and zero detailed-feature-eligible games. These are development/known results, not a fresh validation estimate; the snapshot records their timestamp and hash. This file was changing during the planning task, so these figures describe the pinned observation, not a final v3 release.
- A scalar count certificate cannot establish event order, possession start scores, exact durations, foul state, or lineups. Diagnostic possession rows stay excluded even when their game is count-eligible.
- Preserve frozen artifacts. Before bulk extraction, select an explicitly frozen engine/validator bundle with a documented evaluation; never silently rerun the old holdout using changing v3 code.

### Features with fields present but unfinished validation

Across NCAA event rows, all ten lineup IDs are nonempty in 2,429,742/2,981,151 rows (2024), 2,527,334/3,019,827 (2025), and 2,764,210/3,075,470 (2026). This is only a non-null check, not ten distinct correct players or a percentage of usable possessions. The [ten-game audit](../research/sample_validation.md) found missing lineup information even when provider status was `CLEAN`.

The ESPN PBP view has non-null spread values for **0 / 0 / 4,759 games** in 2024 / 2025 / 2026. Those fields have no verified bookmaker/quote-time/price history in our collected datasets. Treat them as optional retrospective diagnostics after auditing meaning and sign, not closing lines or executable historical prices. `wallclock` is present on many events but is not our observation/arrival timestamp.

No bulk player-box, roster-history, coach-history, timestamped injury/availability, or market-quote dataset is among the seven collected families. A schedule's `player_box` availability flag is not a downloaded player box. The `away_non_div1_team` flag marks only four completed games across these three seasons and is demonstrably insufficient given the sample audit. Build an explicit season-specific team/division crosswalk; retain unknown membership as unknown.

## 3. Data contracts and prediction-time discipline

Create the following **proposed** derived tables under `data/modeling/<dataset_version>/`; these do not yet exist:

| Table | Grain and required contents |
| --- | --- |
| `games` | Canonical game ID, source IDs, start/date confidence, team IDs, season, venue, completed status, periods, scores, rule regime, division-membership status |
| `game_team_observations` | Game/team; observed points and box stats; exact certified counts and period counts when available; box-count approximation separately; source, engine, and quality provenance |
| `team_priors_asof` | Team/prediction cutoff; pace and offense/defense effects, uncertainty, effective sample size, last contributing game/date |
| `state_intervals` | Validated interval boundaries, known start state, clock exposure, next action/score/control changes, censoring and interval uncertainty |
| `lineup_stints` | Game/team/time interval, five identities, substitutions and source evidence, minutes checks, coverage and ambiguity flags |
| `forecast_snapshots` | Prediction cutoff and state, model/input hashes, target horizon, probabilities and simulated-score summaries; optionally stored draws |
| `market_snapshots` | Later: contract/book, threshold, both prices, fees, quote/observation times, liquidity and settlement rules |

Distinguish these capabilities explicitly: `count_eligible`, `state_eligible`, `duration_eligible`, `lineup_eligible`. The first maps to existing pace gates; the others require new validation definitions. A game can support scores but no counts, counts but no timeline, or some trustworthy intervals but not others. Interval admission requires independently validated boundaries and a documented prefix; one clean-looking row is insufficient.

At prediction time, features may use only completed prior games and the already observed prefix of the current game. Compute rolling ratings afresh at each cutoff. If historical tip/end times are uncertain, use prior calendar days only rather than assuming earlier same-day games were completed. Store this conservative policy in the run configuration.

Never use final score, realized future pace, eventual minutes, future substitutions, full-game shooting percentages, end-of-season adjusted ratings, or retrospectively repaired future events as predictors of an earlier state. Derived upstream fields such as `home_win_prob`, `pregame_home_prob`, `is_garbage_time`, `is_clutch`, `is_transition`, `seconds_into_possession`, and `in_penalty` are excluded until their definitions, inputs, and as-of behavior are validated. Prefer rebuilding the necessary state from approved evidence.

Historical cleaned archives support retrospective statistical evaluation. They do not establish real-time observability. Tag results accordingly until an append-only arrival log exists.

## 4. Phase A — Build the evaluation dataset and simple benchmarks

**Work that can begin using existing downloads:**

1. Freeze input file hashes, canonical joins, rules metadata, and reconstruction version. Materialize the complete schedule denominator, including missing/rejected games and unresolved team identities.
2. Run the selected count validator over seasons 2024–2026. Existing validation samples are not the full training corpus. Cache per-game outputs and reasons; do not change the engine to improve model-test coverage after inspecting outcomes.
3. Extract certified counts for regulation periods where the artifact proves those counts. Sum approved period scoring for regulation targets only when scoring/period attribution is validated. If unavailable, leave that target missing. Preserve overtime counts/scores separately. `pace_per_40` over an overtime game is a normalized diagnostic, not observed regulation pace.
4. Create a separate approximate box lane using `FGA - OREB + TO + 0.475*FTA`, with verified turnover/rebound field semantics. Average team estimates for game pace. Never relabel this as an exact count or overwrite missing certified counts. Where exact counts exist, examine approximation error by season, FT rate, overtime, and game type.
5. Publish coverage by team, season, month, margin, overtime, special fouls, source completeness, and division status. Compare accepted and rejected games on box features. Sparse-team forecasts shrink to broad priors and expose uncertainty.

Primary scope is D-I vs D-I where membership is established. Keep non-D-I and uncertain-opponent games in separate strata. Prior performance against those opponents can enter only through an explicit, strongly pooled opponent model; do not silently give an unknown opponent an average D-I rating.

Benchmarks to retain:

- **B0:** trailing league-average possession count and PPP, with season/context intercepts.
- **B1:** prior-game weighted team pace averages and offense/defense PPP averages, shrunk to league priors.
- **B2:** regularized opponent-adjusted model below.
- **B-box:** an explicitly approximate box-derived version on the broader schedule, to reveal coverage sensitivity.

### B2: concrete pregame model

For a regulation game between A and B, fit a regularized continuous count-scale regression for the average of their certified counts (which may be a half-integer):

```text
E[N_reg | pregame] = league_season + pace_A(asof) + pace_B(asof)
                    + neutral/rest terms supported by data
```

Use zero-sum team effects or an equivalent identified parameterization. Fit recency decay and prior-season shrinkage on training/validation only. Evaluate Gaussian/empirical residuals and heteroskedastic scale before considering more elaborate count families; ordinary Poisson likelihood is inappropriate for a fractional averaged count. Pool unseen teams to the prior.

**Aggregate game counts cannot identify separate offensive and defensive duration effects.** Keep a single team pace effect here; split it only in Phase C when validated timing permits it. Coaching priors are deferred until a coach-history table exists.

For each team's scoring intensity, begin with a regularized log-link mean model with actual certified possessions as exposure during fitting:

```text
log E[points_A | N_A] = log(N_A) + league_efficiency
                       + offense_A(asof) + defense_B(asof) + venue_A
```

Positive `defense_B` means B allows more scoring. Fit both teams' observations jointly with separate offense and defense effects. Possessions are the training exposure, not a pregame-known feature: prediction integrates over forecast possessions. A Poisson/quasi-likelihood is a first mean estimator only; fit/calibrate predictive dispersion rather than assuming Poisson score variance. Include uncertainty from inferred counts in the approximate lane; do not treat errors in its shared pace/PPP denominator as independent.

At first, fit regulation forecasts on rows with validated regulation labels and report that cohort. Do not silently exclude overtime from claims about all-game outcomes. A separate empirical joint final-score benchmark can use all completed score labels for whole-game comparison, explicitly distinct from the regulation pace model.

**Deliverable:** versioned dataset/coverage report, as-of B0/B1/B2 predictions, pace/score errors, uncertainty intervals, and residual slices. This phase can proceed without certified lineups.

## 5. Phase B — Joint pregame score distribution

Convert the mean benchmark into correlated score draws. Begin with held-out-style rolling residuals generated inside training, preserving correlations between possession count and both teams' scoring. Use shared game effects or a smoothed joint residual model; compare against an independence baseline. Do not independently sample a total, margin, and winner that can contradict one another.

The familiar relations `total ≈ N*(PPP_A+PPP_B)` and `margin ≈ N*(PPP_A-PPP_B)` are sanity checks. When pace and efficiency covary, `E[N*PPP]` need not equal `E[N]*E[PPP]`. Sample valid integer team scores with a documented distribution and test the mass near ties and common margins; arbitrary rounding of continuous draws needs calibration.

Regulation ties trigger a separately fitted, pooled overtime model. Overtime is a conditional regime, not an average five-minute bonus added to every game. Use known period counts/scores where available, retain rare multiple overtimes, and expose uncertainty from the smaller OT sample. Final-score outputs include OT only when required by the target's settlement convention.

Expose `P(A wins)`, total/margin CDFs, quantiles, and push/tie mass where applicable. For Kalshi, map each contract's actual threshold and settlement rules to the same score draws; no assumed equivalence between different market definitions.

**Deliverable:** calibrated pregame distributions and an explicit comparison of independent versus joint simulations. No betting-edge claim without timestamped quotes.

## 6. Phase C — Opponent- and game-state-dependent pace/PPP

### C0: certify the state and timing data first

Create a separately selected audit of event boundaries, start-of-interval score/control, and game-clock exposure. Use existing NCAA/ESPN streams first; school gamebooks/video are escalation evidence for unresolved cases. Preserve raw and corrected timestamps, uncertainty intervals, and their supporting events.

Do not relax the count gate to gain timeline coverage. A representative path or scalar ledger certificate is not a duration label. If exact order is unknown but a feature is invariant across every feasible path, certify that feature specifically; otherwise use bounds/censoring or withhold it. Validate count-certified regulation totals separately from possession timing.

A documented manual audit should span normal play, same-clock actions, offensive rebounds, bonus/FT trips, special penalties, substitutions, period ends, and overtime. Preselect at least 100 held-out games for boundary audits, stratified and with all failures retained. Report event/interval errors and confidence bounds, not just acceptance. Any unresolved scoring/control contradiction disqualifies the affected interval. No claim of duration readiness until this gate has passed.

### C1: conditional duration and scoring model

The state schema contains:

```text
period; regulation/overtime; seconds remaining in period/game;
score differential from offense's perspective; offense/defense IDs;
possession owner and control phase; observed start type;
possession age and shot-clock state when separately known;
team fouls/bonus and FT administration state when certified;
lineup IDs/player fouls when certified; pregame strength priors;
information accumulated in the observed game prefix; quality flags.
```

Start with team-level state interactions: flexible clock effects, score-by-clock interactions, opponent offense/defense effects, and start type (made basket, rebound, live/dead turnover, period start). Add foul/bonus features only after sequential foul accounting is verified. Fit a shrinkage GAM or regularized discrete-time competing-event hazard model before a high-capacity challenger.

Learn offensive and defensive **timing** effects separately here, plus conditional scoring probabilities. Compare a coarse possession-end model to event-level transitions. A duration/points joint model must retain their dependence through shared state and game effects; it must not draw one duration and one PPP independently at game start and freeze them.

Game-clock exposure is not wall-clock elapsed time. Free throws and other dead-ball administrations can have zero game-clock duration. Model these as distinct state transitions, not artificial one-second possessions. Possessions can outlast a shot-clock cycle after an offensive rebound; do not equate possession age to shot-clock time. Right-censor unfinished exposures at the horn, or explicitly model the period-end event; do not turn every horn into an observed shot/turnover.

### C2: event transitions and strategy

Model action categories such as shot attempt, turnover, shooting/nonshooting foul, timeout/substitution, and period end, followed by outcome and control changes. Offensive rebounds continue control; fouls can create FT administration or retained possession. Store points for both teams because technical or special awards can score during the other team's control.

Recompute the conditional rates after each event. Score/clock interactions allow a leader to slow down, a trailing team to accelerate or foul, and blowout rotations to change scoring. Endgame strategy must affect both pace and PPP. Keep explicit rule-state transitions for bonus, resets, period starts and overtime, verified against the applicable rules edition before implementation.

Intervening substitutions/timeouts split exposure intervals or update the state before the next event. Separate basketball-clock duration from real-time interruption length. Prevent infinite zero-clock event loops through valid finite administration states and simulator invariants, not by inventing elapsed clock time.

### C3: updating from observed play

Maintain a posterior over team/game pace and efficiency effects, initialized by the pregame model. Update from the observed prefix with shrinkage: early fast possessions can inform pace, while a handful of made threes should not fully reset shooting ability. Learn the relative update strengths from chronological training data. Unknown current possession/shot-clock states should be marginalized over or trigger a coarser forecast, not guessed with false certainty.

For an in-progress possession, condition on survival to its current age; do not restart a fresh-duration draw. Use this same conditional engine for pregame paths and live forecasts, so the two forecasts are consistent.

**Deliverable:** retrospective forecasts at predefined clock checkpoints (for example halftime, 10:00, 5:00, 2:00, 1:00), plus possession-start forecasts on eligible intervals. Compare conditional vs constant-rate models on identical games and states.

## 7. Phase D — Players on court and rotations

First build trustworthy stints from names/IDs, substitutions, and starters when supported. Require five distinct players per team, stable team/season identities, compatible IN/OUT changes, and no impossible overlap. Explicitly handle same-clock substitutions and uncertain ordering. Reconcile minutes to independently sourced player boxes when collected; derived minutes alone are not independent verification. Null/ambiguous identities retain unknown-player effects and a team fallback.

Begin with regularized additive player offense, defense, and pace effects over team/state baselines. Use team-season baselines plus identifiable, centered player deviations so player and team intercepts do not duplicate one another. Pool sparse players strongly; avoid a parameter for every five-man lineup. Add selected pair/role interactions only after incremental validation. Separate transfer identity continuity from team-season context.

Realized future lineups and minutes are unavailable pregame. Forecast rotations/minutes from prior games and known availability, and propagate uncertainty. A live forecast conditions on the currently observed lineup but still samples future substitutions, foul trouble, disqualifications, and rotation changes. Initially, uncertain availability can be represented as explicit scenarios with weights; do not infer historical pregame injury knowledge from a player's eventual absence.

Add historical roster/player-box/availability data when needed. Coach history can then supply pace/rotation priors. Player models are predictive associations; substitution selection and opponent quality confound naive on/off differences, so do not interpret coefficients as causal player value.

**Deliverable:** player/state model vs team/state model on the same validated stints, plus performance and fallback coverage across the full game population.

## 8. Validation, promotion, and market evaluation

### Chronological model experiment

- Start with 2024 for fitting and rolling internal tuning, 2025 for model selection/calibration, and 2026 as the locked predictive test season. Freeze features, hyperparameters, eligibility rules, and report format before opening model-test results.
- Update team latent ratings during 2026 only through the preregistered online update using prior completed games; do not retune hyperparameters or calibrators on that season. Use only prior dates where timing is uncertain.
- Reconstruction developers have already inspected some games in every season. Therefore 2026 is a prospective **model-selection holdout**, not untouched raw-data research. Record inspected games and report sensitivity excluding them. It becomes a reusable benchmark after first model inspection, not a repeatedly fresh test.
- Partial 2027 provides an additional forward replay; genuine prospective evaluation requires forecasts saved before outcomes occur. Earlier seasons are a later extension after rules-era and source-quality audits, not automatically pooled with 2024–2026.
- Never split possessions from the same game across train/test. Weight checkpoint evaluation so games with many events do not dominate; cluster uncertainty intervals by game/date blocks.

### Metrics and comparisons

| Component | Required measurements |
| --- | --- |
| Pace | MAE/RMSE, bias, interval coverage; team/month/tempo/OT/quality slices |
| Efficiency | Points/PPP residuals, shot/FT/rebound/turnover predictions as available; offense vs defense effects |
| Joint scores | Total and margin error, proper distribution scores (log score or CRPS), covariance and tail calibration |
| Winner/threshold probabilities | Log loss, Brier score, reliability curves; report sample sizes and uncertainty |
| State transitions | Event likelihood, conditional duration survival/calibration, late-game/foul/possession-origin slices |
| Players | Incremental forecast improvement at equal eligibility, minutes/rotation calibration, sparse/new-player fallback |
| Coverage | All scheduled games, eligible games, failed games and reasons; feature availability at prediction time |

Primary statistical promotion criterion: improvement in preregistered validation distribution score over the preceding benchmark with acceptable probability/interval calibration. Use paired game/date-block bootstrap intervals; if the difference is inconclusive, keep the simpler version as default. Report pace MAE improvements separately: a more accurate pace component does not guarantee a better winner forecast. Freeze the chosen model before the final test; report an unsuccessful test without tuning it away.

Run ablations for opponent adjustment, state dependence, shared game effects, online updating, players, and the approximate-data lane. Use common evaluation cohorts to separate model improvement from easier data selection. Audit selection bias; neither inverse-probability weights nor filling every rejected game with a box estimate automatically solves missing-not-at-random data. Weighting is a sensitivity analysis only where overlap is defensible.

Simulator checks should verify scoring conservation, control transitions, legal clock progression, FT/retained-ball handling, regulation/OT endings, probability normalization, and convergence as simulation count increases. Choose Monte Carlo precision against the intended decision tolerance (initially at most 0.25 percentage points standard error for reported win/threshold probabilities), and distinguish that numerical error from model uncertainty.

### Betting evaluation is a separate milestone

Once timestamped sportsbook/Kalshi quotes exist, compare forecasts with de-vigged probabilities and actually available contract prices at fixed decision times. Track book/contract, quote age, market spread, fees, limits/depth, execution assumptions, and settlement. Measure calibration, closing-line comparison where provenance supports it, realized returns, and capacity. Exclude unreproducible fills; do not use a later corrected price as an earlier quote.

Keep the first statistical baseline market-independent. Any later market-informed prior is a separately labeled model, evaluated without circularly treating its own market input as evidence of independent forecasting skill. Existing spread columns cannot establish ROI or closing-line value. Live trading evaluation additionally requires feed-arrival timestamps, correction history, latency, and event ordering as actually observed.

## 9. Concrete implementation backlog

All paths below are **planned**, not existing executables. The default first implementation milestone is items 1–4; later milestones depend on their own data gates.

| Order | Planned work/output | Acceptance condition |
| --- | --- | --- |
| 1 | `modeling/configs/pace_v0.json`: manifest/engine pins, scope, split dates, feature allowlist, target definitions, metrics | Reproducible immutable configuration; separate count/timing/lineup capabilities |
| 2 | `modeling/build_game_dataset.py` and `data/modeling/<version>/coverage.json` | Full schedule denominator, audited joins, period targets, exact/approximate lanes; rejected games preserved |
| 3 | `modeling/features_asof.py` and `modeling/baselines.py` | B0/B1/B2, prior-date features, cold-start shrinkage; leakage and exposure checks pass |
| 4 | `modeling/evaluate.py` and `modeling/reports/pace_v0.md` | Rolling validation, common-cohort errors/calibration, missingness and OT analysis; no market profitability claims |
| 5 | `modeling/score_distribution.py` | Joint pregame scores, ties/OT, calibrated threshold probabilities and uncertainty |
| 6 | New boundary/state audit plus `modeling/build_state_intervals.py` | Independently validated states/exposures with censoring; diagnostic paths excluded |
| 7 | `modeling/state_model.py`, `modeling/simulate.py` | State-dependent timing/scoring and online updates outperform the constant-rate comparator on validation |
| 8 | `modeling/build_stints.py`, `modeling/player_effects.py`, rotation model | Valid identities/minutes, player effects improve equal-cohort forecasts, future lineups simulated |
| 9 | CBB-only arrival/market collector and execution evaluation | Timestamped replay demonstrates what was observable and executable |

Do not block the first benchmark on player data. Do not promote the benchmark into a live possession model merely because it produces a plausible number. The immediate useful artifact is a reproducible opponent-adjusted pace/efficiency baseline with honest coverage and uncertainty, behind an interface that can later condition on the entire game state.

## 10. Decisions to revisit when refinement starts

- Which frozen reconstruction version supplies count targets, and what additional audit certifies timeline features?
- How much of excluded-game coverage can be recovered without selecting a convenient event path?
- Do direct game-level distributions or the state simulator provide better calibrated prices on the same games?
- How much do possession origin, score-by-clock effects, and player effects each add?
- Is additional historical depth more valuable than stronger recent-season timing/lineup validation?
- At which market decision times does the remaining forecast improvement survive fees, quote age, and execution?

Update this plan and record each model experiment's inputs and results rather than replacing prior evidence. Preserve SportsDataverse attribution and the original NCAA/ESPN source identities in derived datasets.
