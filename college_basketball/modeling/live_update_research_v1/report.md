# Live update investigation

The full event simulator confirms that the current efficiency update overreacts to early team scoring, particularly cold starts. Disabling it or using a much weaker shared update improves historical total and margin forecasts. However, the larger unresolved issue is ordinary-game foul/free-throw generation: all efficiency variants still substantially underpredict remaining free throws and halftime totals. Defaults and frozen artifacts remain unchanged.

## Scope and validation

Initial simulation compared six fixed efficiency-update variants on 8,490 accepted states: 2,439 development states from 275 of 300 sampled 2025 games, 5,628 evaluation states from 597 of 600 sampled 2026 games, and 423 separate tied-late 2026 states (one per game; possible overlap with the random population). No excluded game was replaced. Usable states were retained locally. Each state/variant used 2,048 draws and a matched deterministic seed. The largest baseline total-mean Monte Carlo standard error was 0.38 points.

The development event engine was trained on 2024; the evaluation engine on 2024–2025. Phase offsets were fitted on 2025 only. Their 2025 results are training diagnostics; 2026 is temporally separated, but this season was previously inspected in other project research and is not an untouched holdout. The later offensive-foul repair was an explicitly exploratory extension, with no 2026 training events or fitted parameters.

Primary metrics weight games equally within each slice and bootstrap by game. Component/personnel regression uncertainty also uses calendar-week blocks. Early states occur after the first usable completed clock group within 45 seconds of the 5/10-minute checkpoint. Halftime states are created only after the first-half score and event box reconcile. Overtime is included in final total/margin and remaining-free-throw labels. No prospective wait period or automation was introduced.

## Efficiency updating in the full simulator

| Halftime variant (596 games) | Total MAE | Total bias | Total CRPS | Margin MAE | Margin CRPS |
| --- | ---: | ---: | ---: | ---: | ---: |
| Current update | 10.968 | -5.825 | 7.902 | 7.933 | 5.588 |
| No efficiency update | 10.585 | -5.172 | 7.637 | 7.535 | 5.334 |
| Weaker update | 10.653 | -5.328 | 7.689 | 7.602 | 5.377 |
| Phase-centered update | 10.718 | -5.097 | 7.703 | 7.936 | 5.600 |
| Weak + phase-centered | 10.577 | -5.138 | 7.638 | 7.592 | 5.368 |
| Weak shared-game update | 10.579 | -5.139 | 7.629 | 7.526 | 5.331 |

No update reduces halftime total CRPS by 0.264 (95% paired interval −0.385 to −0.148) and margin MAE by about 0.40 points. A weak phase-centered/shared update performs similarly; its halftime total CRPS difference versus no update is −0.008 (95% interval −0.040 to +0.024), so its small numerical advantage does not establish a benefit from extra complexity. Phase centering alone improves total bias and CRPS but leaves the overly strong team-specific update and does not improve margin forecasts.

Halftime threshold Brier scores also improve with no update: total 0.2437 → 0.2325 and margin 0.2347 → 0.2213. These use five synthetic half-point thresholds centered on a pregame extrapolation, not historical sportsbook prices. Central 90% interval coverage changes from 87.4% to 88.6% for totals and 89.8% to 90.8% for margins. These metrics do not establish betting profitability.

Cold early-game states benefit most: disabling the update reduces total MAE from 13.245 to 11.789 and mean underprediction from 8.462 to 4.812 points. Hot-start totals are mixed: no update shifts their mean forecast further below the outcome, with a small CRPS deterioration whose interval includes zero. The update is partly compensating for a separate low-scoring baseline in those games. Last-two-minute total CRPS barely changes (2.1672 → 2.1668; paired interval includes zero).

The weaker update uses a 500-possession prior instead of 100. Phase-centered variants subtract the expected cumulative scoring shortfall for that clock before updating; the shared variant pools both teams’ surprises and uses a 1,000-exposure joint prior. Those expected phase offsets were learned only from 2025. No update still conditions on actual score, clock, possession, shot clock, bonus, pending free throws and the engine’s state-dependent behavior. It removes only the raw scoring-based efficiency adjustment.

## Free throws: the larger unresolved problem

| Evaluation stage | Predicted remaining FTA | Actual remaining FTA | Bias |
| --- | ---: | ---: | ---: |
| first_half | 27.86 | 37.12 | -9.26 |
| halftime | 18.39 | 25.94 | -7.56 |
| 1200 | 14.42 | 18.97 | -4.56 |
| 300 | 6.94 | 8.22 | -1.27 |
| late_under2 | 3.12 | 3.14 | -0.02 |

At halftime, the −7.56-attempt bias has a 95% game-bootstrap interval of −8.31 to −6.85. Removing the efficiency update barely changes expected attempts (18.39 → 18.53). The source audit independently matched NCAA full-game FT event counts to the verified team-box FTA totals in all 275 development and all 597 evaluation games. This gap is not a simple final-box versus event-count discrepancy.

The same problem is present in the earlier development season (17.91 predicted versus 24.39 observed at halftime). By the final two minutes, aggregate FTA calibration is close (3.12 versus 3.14), so a uniform foul-rate increase across the entire game would be poorly targeted. Missing FT attempts cannot be translated one-for-one into missing points: changing foul rates also changes shots, turnovers, possession duration, and bonus progression.

## A concrete extraction gap and its isolated repair

The frozen archive contains zero offensive-foul terminal actions. A common same-clock offensive foul plus turnover pair is rejected by the one-terminal-event extractor. A narrow repair recognizes exactly one offensive foul and one turnover with the same team/player as one action, while preserving the existing known-control and duration filters. It recovers 8,627 training episodes from 2024 and 7,950 from 2025.

| Halftime comparison | Predicted FTA | Total MAE | Total bias | Total CRPS |
| --- | ---: | ---: | ---: | ---: |
| current100 | 18.39 | 10.968 | -5.825 | 7.902 |
| offensive_repair_current100 | 18.68 | 11.104 | -6.268 | 8.018 |
| none | 18.53 | 10.585 | -5.172 | 7.637 |
| offensive_repair_none | 18.84 | 10.716 | -5.624 | 7.752 |

This repair is a real structural correction, but it explains only a small portion of the FTA shortfall: expected halftime attempts rise about 0.29, while total forecast quality worsens without recalibration. The generator now produces additional turnover-ending possessions and different transition rates. This result rules out treating the repair as a standalone accuracy fix. It remains an isolated research candidate. The remaining work is to examine selection among uncertain-clock transitions and recalibrate ordinary foul, turnover, shot and bonus behavior jointly.

The primary repair preserves the original 30-second assumption after an offensive-foul possession change. In 100 sampled halftime states, changing that reset to 20 seconds moved mean total forecasts by about 0.32 points and expected FT attempts by about 0.05; it does not explain the main deficit. Court location remains unobserved. The legal reset depends on resumption location; see the [NCAA table-crew reference](https://ncaaorg.s3.amazonaws.com/championships/sports/basketball/rules/men/2023-24PRMBB_TableCrewReferenceSheet.pdf).

## Behavior and personnel after controlling for team tendencies

Pregame component priors use only verified historical boxes available at least two days earlier. They combine a team’s offensive tendency with its opponent’s defensive tendency, using pooled shrinkage and previous-season carryover. Current-game boxes are never used as pregame inputs.

| Observation window | Later three-point-share RMSE improvement | Later PPP improvement from early behavior | PPP improvement from player foul trouble |
| --- | ---: | ---: | ---: |
| first_half_to_second_half | +3.63% | +0.07% | -0.08% |
| half1_first10_to_rest | +1.33% | -0.03% | -0.03% |
| half1_first5_to_rest | +0.91% | -0.07% | -0.04% |
| half2_first10_to_rest | +1.03% | +0.02% | -0.04% |
| half2_first5_to_rest | +0.64% | -0.06% | +0.00% |

Early shot selection remains informative after team/opponent style priors, but the improvement in scoring forecasts is tiny and inconsistent. Earlier apparent persistence in FT rate mostly disappears after those priors and score/foul controls. No tested live behavior-feature set establishes a material PPP gain. Made-shot outcomes also add very little. These are exploratory, pointwise comparisons, not a multiple-testing-adjusted claim that any small positive result is deployable.

Every pre-existing lineup stint is marked as using future evidence, so none was used as a feature. A separate forward-only tracker uses observed actions, substitutions and personal-foul counts, forgetting ambiguous control locally. It identifies five players at 90.8% of 114,210 team checkpoints. Where reliable retrospective labels and identity mappings are available, agreement is 99.74% (83,522/83,738). Validation labels never filter or repair the feature stream. Halftime endpoint agreement is weaker than within-half agreement, and an ending first-half lineup is not assumed to be the second-half starting lineup.

Coarse player-foul counts, active-player foul burden and substitution/lineup-change features do not improve later PPP after the existing controls; several combinations slightly worsen it. This does not test a player-quality-weighted injury/foul-out model, and does not establish that particular players are unimportant. The causal tracker is groundwork for that separate test. Technical/special fouls are excluded from these coarse individual personal-foul counters.

## Overtime and distribution shape

Across 423 tied-late games, the current model predicted overtime 58.4% of the time and it occurred 57.4% of the time. The probability-bias interval is approximately −3.4 to +5.1 percentage points. This is encouraging aggregate calibration, not proof that every tied state is calibrated. It supports treating Hampton’s late spike as a plausible regulation/overtime mixture rather than removing the overtime tail.

## Recommended direction

Carry forward no raw efficiency update as the simplest candidate, with the weak shared/phase-centered update as a challenger. Prioritize recalibrating ordinary-game foul/bonus generation and auditing transition exclusion before relying on early-game/halftime totals. Retain state-conditioned late fouling and explicit overtime; their aggregate calibration is much closer. Defer player-quality and richer behavior integration until they demonstrate meaningful incremental forecast improvement.

All results are research artifacts. No model defaults, frozen source/data, schedulers, or prospective evaluation requirements changed. See `verification.json`, `repair_verification.json`, the protocols, full summaries and the artifact manifest for reproducibility.
