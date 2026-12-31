# CBB research cycle: pace, personnel and score distributions

Requested December 30, 2026. This document records the plan before the new studies are evaluated. Studies will be completed sequentially, with a separate findings document and reproducible artifacts for each. Existing pace, drift, efficiency and reconstruction releases remain immutable.

## Objective

Improve the current stable-season-plus-team-drift pace model, understand what its adjustments represent, and connect it to the independently developed efficiency model. A useful investigation can reject a proposed change. A missing data contract must produce a documented feasibility result and concrete follow-up, rather than silently admit unvalidated targets or claim that a model was tested.

## Evaluation policy

- Use the pinned 2024–2026 game/period/player archive and the original model's conference-identified population. Keep full-denominator and strict/estimated/unavailable labels explicit.
- Reproduce the current drift model and original 30-day benchmark before measuring changes.
- Use 2024 for initial history and 2025 for candidate selection; lock a study's candidates and selection before its 2026 replay. Both years have now been inspected in this project, so these are development comparisons, not fresh confirmations.
- The efficiency-bias study has also inspected the archived November–December 2026 portion of season 2027. Do not relabel that period as a project-wide untouched test.
- Reserve January 1–March 31, 2027 for a future prospective confirmation protocol. Those outcomes are not available at the time of this plan. This cycle will write the protocol, not invent outcomes or schedule unrequested background execution.
- Pregame features use games starting at least two UTC dates earlier. No eventual minutes, later roster observations, current-game scores or full-season player aggregates enter earlier forecasts. Retrospective half/period outcomes can be targets but not pregame inputs.
- Primary pace metrics: MAE, RMSE and bias on common strict labels. Report first-five-game, calendar, conference, rotation and label-quality slices. Use paired calendar-week intervals; acknowledge repeated model search and limited seasons.
- Distribution studies add proper probability scores and coverage. Score studies use reconciled regulation scores and preserve score-eligible games independently of possession-label availability. All models remain regulation-only unless overtime is separately modeled and validated.
- Do not automatically promote a variant because of a small development gain. Record tradeoffs, missing evidence and the next test.

## Investigation 1 — Coach, roster and early-season priors

**Question:** Can dated coaching history and roster continuity improve the uniform 50% team carryover, especially in the first five games?

**Work:** Locate and audit public coach/team/season sources; distinguish full-season retrospective assignments from coaches known at a prediction date. Use native player IDs and strictly lagged boxes to measure observed returning-player continuity. Test stronger/weaker carryover and prior uncertainty where justified, and coach-history transfer priors where dated mappings support them. A full-season roster inferred from later appearances is not a valid preseason feature.

**Deliverable:** Source/identity/availability audit, an executable prior comparison for the supported population, early-season metrics, coverage and a documented path to true preseason roster priors.

## Investigation 2 — Calendar, schedule and opponent quality

**Question:** Which parts of the current context bundle explain apparent within-season change?

**Work:** Separate conference status, linear/piecewise season progress, neutral venues, rest and repeat-opponent familiarity. Compare the current raw-margin mismatch proxy with an opponent-adjusted pregame strength estimate. Test individual removals/additions before bundles and preserve the team-drift specification.

**Deliverable:** Feature ablations, signed residual patterns, drift implications, a selected context challenger and remaining confounding.

## Investigation 3 — Fast/slow matchup interactions

**Question:** Does adding both team effects adequately describe fast–fast, slow–slow and fast–slow meetings?

**Work:** Use strictly pregame team ratings to construct symmetric rating-gap/product/nonlinear terms. Compare a small regularized interaction set against the additive baseline. Avoid separate unrestricted coefficients for individual team pairs.

**Deliverable:** Matchup-stratum residuals, interaction comparison, symmetry/leakage checks and whether a nonlinear matchup rule earns further study.

## Investigation 4 — Directional personnel and conditional drift

**Question:** Can known rotation changes explain the direction of pace adjustments, and should uncertain/changing rotations permit more team drift?

**Work:** Build projected minute shares only from earlier games. Test regularized directional player-share changes alongside the existing unsigned rotation proxy. Compare fixed drift with rotation-dependent drift and a stable/mean-reverting alternative if supported by the same data. Respect native identity conflicts and missing-box flags.

**Deliverable:** Predictive player/rotation experiments, identification limits, subgroup results and requirements for availability-aware or possession-aligned player effects.

## Investigation 5 — Observation noise, outliers and pace distributions

**Question:** Is the filter reacting to noisy games as if teams changed strategy, and are its predictive intervals calibrated?

**Work:** Compare robust updates and pregame-context-dependent observation noise; separately audit strict/estimated residual differences on matched covariates. Fit forecast-error distributions using only previous observations/development data. Distinguish measurement uncertainty from true game variability and latent-team uncertainty.

**Deliverable:** Mean forecast and probability-score comparisons, coverage/calibration, outlier influence diagnostics and a label-quality follow-up list. Do not interpret heuristic reliability weights as calibrated probabilities.

## Investigation 6 — Half-specific pace and offensive/defensive timing

**Question:** Where within a game does pace error arise, and can offense and defense be separated by possession duration?

**Work:** Audit current duration/state eligibility and available ordering proofs. Use validated first-/second-half counts for predictive and descriptive experiments now. Assess a separate timing-label certificate and sample audit before admitting possession duration. A lineup exposure certificate does not validate event order, possession ownership or elapsed possession time.

**Deliverable:** Half-level comparison, a timing feasibility audit with explicit pass/fail criteria, and either a certified duration pilot or documented reasons it cannot yet be responsibly fitted. Halftime-conditioned experiments must be labeled as retrospective halftime forecasts, never pregame forecasts.

## Investigation 7 — Joint pace/PPP and score distributions

**Question:** Does modeling dependence and uncertainty improve regulation total/margin distributions beyond multiplying two mean forecasts?

**Work:** Reuse the existing frozen efficiency and pace forecasts and prior efficiency-bias investigation. Measure dependence while accounting for the shared possession denominator. Compare independent versus joint residual models using previous-only calibration; assess total/margin probability scores and coverage as well as point error. Include a direct score-residual benchmark to avoid mistaking denominator-induced correlation for basketball mechanism.

**Deliverable:** Reproducible joint forecasting comparison, betting-relevant calibration limits, and a prospective model-selection protocol. No market edge or profitability claim without timestamped quotes and an independent backtest.

## Completion and record keeping

Each study gets: the question; exact input/configuration/code hashes; candidate selection record; chronological results; interpretation; limitations; and follow-up work. The cycle finishes when all seven investigations have a documented disposition, their feasible experiments have run, and all unsupported subquestions have an explicit data/validation plan. It does not require every proposed feature to win or certify evidence unavailable today.

The final synthesis will identify the changes worth carrying forward, rejected ideas, data investments, and the reserved confirmation period. Progress is recorded in [STATUS.json](STATUS.json).

## Completion record

Completed December 30, 2026. All seven initial investigations have findings and follow-up records in the [cycle report](README.md). Supported experiments ran; the duration model remains explicitly gated by missing target certification, and true preseason roster/league-wide coach priors require additional dated data. Original releases were preserved. The [prospective protocol](PROSPECTIVE_PROTOCOL.md) is saved for future outcomes, not claimed as completed validation.
