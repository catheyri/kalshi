# Consolidated college basketball modeling status

**Historical handoff:** the later [current status](../CURRENT_STATUS.md) and [default release](defaults/README.md) supersede the promotion decisions and prospective-work requirements below. Preserve this text as the original research handoff, not the current task list.

As of December 30, 2026. This is the handoff into **Create College Basketball Model** from **Research Basketball Betting Models** (thread `01a2c303-52c4-7961-b629-d000f37cf9bb`). All 17 turns' public messages were retrieved, and the saved implementation reports, study findings and confirmation protocols were reviewed. The source conversation was idle with its latest task complete. This review did not rerun experiments, change defaults, archive the source conversation or start a scheduled job.

## Agreed direction

The intended model separates pace from offensive/defensive efficiency, then represents their joint uncertainty. Later refinements should make possession duration and scoring depend on opponent, players, score, time remaining, possession origin and fouls. Game-level averages remain benchmarks for measuring those refinements.

The user's pace hypothesis is a mostly stable team/coaching tendency with modest within-season adjustment. The research therefore compared flat weights, exponential decay, stable season effects plus drift, and richer schedule/personnel controls. A fitted decay half-life should not be interpreted directly as how rapidly coaching strategy changes.

All work remains within `college_basketball/`, independent of golf. Keep usable games and reliable stretches; do not turn local ambiguity into unnecessary whole-game exclusions. Forecasts must use information available before the game, and already-inspected seasons must remain development evidence.

## Implemented models and their status

Season labels below mean the year in which the season ends. Most research uses 2024 history, 2025 selection and an already-inspected 2026 comparison. Numbers from separate experiments are not additive improvements.

| Component | Result | Current disposition |
|---|---|---|
| [Pace v0](README.md) | Opponent-adjusted team effects, calendar and lagged rotation features. Selected flat weights, shrinkage 5 and 50% carryover. On 5,157 strict 2026 games: MAE 3.166 possessions versus 3.591 for the simple team-average baseline. Locked 30-day challenger: 3.127. | Existing pace default remains the validation-selected flat model. Exported release artifact is a historical fit. |
| [Stable season plus drift](drift_v1/findings.md) | MAE 3.131. Selected monthly random-walk SD 1 possession; estimated monthly movements usually about 0.3–0.5. Similar accuracy to the decay challenger. | Separate research candidate; also the fixed pace mean used by the joint-distribution studies. |
| [Richer pace context](research_cycle_v1/02_CONTEXT.md) | Adjusted strength mismatch, rest, calendar hinges and repeat-opponent context reduce drift-model MAE from 3.1314 to 3.1151. Slow drift remains selected. | Leading pace-mean challenger; not promoted. |
| [Efficiency v0](efficiency/README.md) | Regularized log PPP with separate offense and opponent defense, venue/context, shrinkage 8, flat weights and 50% carryover. | Existing efficiency default. Our separate venue-bias investigation and conference-only pilot remain relevant. |
| [Conference-only efficiency correction](efficiency/conference_v2/report.md) | Uses the structural correction for nonneutral same-conference matchups; exact v0 predictions elsewhere. New Dec 28–30 pilot: 14 corrected games, MAE 9.89 to 9.67, bias +1.86 to −2.22. Other 52 forecasts unchanged. | Small, mixed pilot; no default change. Conference membership equality is the routing proxy, not independently verified official league-game status. |
| [Pace uncertainty](research_cycle_v1/05_NOISE.md) | Earlier-error variance conditioned on early history, matchup-strength difference and neutral venue. Early nominal 90% coverage improves from 85.24% to 89.60%. | Research variance challenger; does not by itself supply score probabilities. |
| [Joint score distribution](research_cycle_v1/07_JOINT_SCORES.md) | Shared pace and correlated home/away PPP errors, including covariance corrections to score means and variances. Full dependence modestly improves distribution scores. | Continuous regulation-score research distribution. Uses original drift pace and efficiency v0. |
| [Joint rating uncertainty](joint_uncertainty_v1/README.md) | Subtracts historical pregame rating covariance from historical total error covariance, then adds the upcoming matchup's rating covariance once. Mean forecasts remain fixed. | Completed variance experiment. Selected and fully connected variants are explicit challengers, not defaults. |
| [Combined candidate](combined_v1/report.md) | Richer pace + conference-only efficiency + selected `ctx0_p0_e2` uncertainty, tested as one package. On 5,752 reconciled-score 2026 games: margin MAE 9.568 to 9.447, total MAE 13.203 to 13.146, home-margin bias +1.313 to +0.320. | All eight fixed component combinations evaluated; complete combination has lowest development distribution loss. Defaults unchanged; separate fresh combination test still required. |

## Latest uncertainty result

The validation winner is **`ctx0_p0_e2`**: the original pooled pace variance plus calibrated efficiency-rating uncertainty. The requested fully connected alternative, **`ctx1_p0.5_e2`**, includes context-dependent pace variance and pace-rating uncertainty as well. Both are implemented; validation slightly preferred the simpler winner.

On 2026's 883 score-eligible games where either team had fewer than five available prior games:

| Nominal 90% interval | Original | Selected | Fully connected |
|---|---:|---:|---:|
| Regulation total coverage | 87.09% | 89.92% | 90.94% |
| Regulation margin coverage | 85.96% | 90.60% | 90.60% |

Average total/margin negative log density improves from 4.068518 to 4.064115 for the selected version, or 4.064417 for the fully connected version. These are modest development gains. Some established-team total intervals remain too narrow. Rating curvature is a calibrated uncertainty proxy, not an exact posterior; ordinary game randomness, measurement error and structural misspecification remain mixed in background variance.

The saved report records 16 passing tests, reproduction of 11,516 archived efficiency forecasts and a 20,000-draw simulation check. The historical inspection/simulation CLI exists; a unified current-game pricing interface does not. See the [detailed report](joint_uncertainty_v1/report.md) and [verification record](results/joint_uncertainty_v1/verification.json).

The earlier discussion distinguished variation in predicted matchup means from uncertainty within a matchup. On a common 5,157-game sample, total means had SD about 9.05 points, while predictive uncertainty averaged about 16.10 and historical outcomes had SD about 18.42. The 9-point figure was not the full outcome uncertainty. Aggregate variance agreement alone does not establish conditional calibration.

## Completed studies that do not justify an upgrade

- [Roster/coaching priors](research_cycle_v1/01_PRIORS.md): most apparent roster gain was explained by history availability, with only 0.00070 possessions of additional MAE improvement from the selected share feature. The coaching sample is small and incomplete. Keep baseline priors; eventual observed players cannot stand in for a true preseason roster.
- [Fast/slow interactions](research_cycle_v1/03_MATCHUPS.md): the validation-selected nonlinear model did not improve overall 2026 accuracy. Keep the additive two-team rule.
- [Personnel and adaptive drift](research_cycle_v1/04_PERSONNEL.md): directional player-share changes had a tiny, inconclusive gain. Strong rotation-triggered drift and faster mean reversion did not help. These are not possession-aligned player effects or causal player rankings.
- [Observation weighting](research_cycle_v1/05_NOISE.md): robust updates and aggressive context-dependent learning weights did not win selection. Estimated-label games have a matched residual discrepancy of about 0.92 possessions versus strict games. This is an audit lead, not proof of count bias or permission to shift labels.
- [Half-specific pace](research_cycle_v1/06_TIMING.md): separate-half fitting did not beat the whole-game pregame model. A retrospective halftime correction helped second-half predictions, but archived final reconstructions do not establish live availability.

The seven-study cycle records 37 passing tests, including original pace and drift tests. These are historical verification records, not a new test run performed for this handoff.

## Integration constraints

1. The original joint uncertainty experiment uses **original drift pace + efficiency v0**. The later [combined experiment](combined_v1/README.md) now tests richer pace and conference-only efficiency together, with separate residual calibration for each mean model and a corrected free-parameter efficiency Hessian. Both original archives remain intact. The combination retains exact released `pace × PPP` score centers and the selected fixed-center uncertainty method. A home-court estimation uncertainty term is not separately propagated.
2. The uncertainty experiment holds score means fixed; its roughly +1.36-point home-margin bias remains. This differs slightly from the previously discussed +1.31 because the pace model/population differ. Wider intervals do not fix that bias.
3. The existing score distributions are continuous and regulation-only. Integer scores, ties, overtime and final-market settlement still require explicit treatment. Historical simulation is implemented; current-season operational pricing and a timestamped executable-market backtest are separate work.
4. Reliable lineup stretches exist, but duration/state targets and live-available lineup attachment are not certified. The timing audit found no admitted duration/state games. Preserve count-valid observations while adding target-specific certificates and ambiguity bounds.
5. Historical features use a conservative two-UTC-date information lag. Current-season deployment needs source-versioned as-of ingestion, scheduled forecasts recorded before tipoff, and explicit cancellation/postponement handling.

## Fresh validation: preserve separate protocols

| Experiment | Existing commitment | Outstanding work |
|---|---|---|
| [Conference-only efficiency](efficiency/conference_v2/protocol.json) | Dec 28, 2026–Feb 7, 2027; at least 300 corrected score games across six UTC weeks. No retuning or early promotion from the pilot. | Complete fixed-period source coverage and run the frozen comparison when outcomes exist. |
| [Original research-cycle confirmation](research_cycle_v1/PROSPECTIVE_PROTOCOL.md) | Jan 1–Mar 31, 2027; three isolated comparisons for pace mean, pace uncertainty and score dependence, with pregame archives and multiplicity-adjusted acceptance rules. Saved, not scheduled or executed. | Certify current-season ingestion and lock operational versions before the first forecast. If that cannot be done before Jan 1, choose a later start prospectively. No retrospective backfill described as prospective. |
| [Latest rating-uncertainty variants](joint_uncertainty_v1/PLAN.md) | Development comparison completed; earlier research-cycle protocol explicitly preserved. | Register a separate prospective comparison. These variants are not silently covered by the older protocol. |
| [Combined model](combined_v1/protocol.json) | Fixed eight-way development comparison completed on already-inspected 2025/2026. Requested complete candidate remains primary, with no new tuning. | Register a separate prospective combination test and archive forecasts; do not silently add it to either older protocol. |

## Consolidated next work

The combined historical forecast and simulation interface is implemented and verified (12 new tests, eight combinations reproduced, 136 independent past-residual checks). The next step is current-season as-of ingestion and a pregame forecast archive for a separately registered combined-model confirmation. Preserve the already-frozen conference-only and research-cycle comparisons. Development regressions remain visible: the 39-game unavailable-exposure slice has worse margin MAE, and some total intervals are too narrow. See the [combined report](combined_v1/report.md).

The main data investments remain independent count adjudication, duration/ownership and lineup-as-of certification, dated coaching tenures, and pregame injuries/projected minutes. Overtime/settlement and market validation follow before claiming final-result prices or a betting edge. A separate market-data conversation exists, but its work was not reviewed in this handoff.

This conversation is the intended continuation point. The other conversation's completed code and results remain in the shared repository, with their original experiment records preserved.
