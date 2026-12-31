# Stronger market anchoring, then final-outcome tail calibration

This is the follow-up to [market_priors_v1](../market_priors_v1/report.md). It tests 50%, 75% and 100% of the existing outcome-blind market PPP adjustment, then calibrates final-outcome marginals under the development-selected anchor. V2 remains the event engine; raw in-game efficiency updating stays off. The empirical joint-sampler experiment and all previous studies remain immutable.

**Completed:** [report](report.md), [full tables](evidence_tables.md). Full total anchoring passes and is promoted; winner and margin retain half weights. No alternative distribution passes. `package_promotion.py` is a post-evaluation export step, separate from the locked experiment; it records the actual promotion and creates portable path fixtures without fitting or changing selections.

## User-directed scope

The user deprioritized very late game forecasts and suggested stopping new live bets around four minutes remaining. Accordingly, primary historical evaluation covers pregame through **at least 4:00 remaining in regulation**. The two-minute checkpoint is diagnostic only; no new OT/late behavior model is fitted. Every earlier forecast still simulates the finish, including late fouls and overtime. There is no hard-coded betting cutoff, automatic order placement or new prospective waiting period.

The near-cutoff checkpoint is the first reliable prefix between **4:20 and 4:00**, recorded internally as `p2_240`, with actual remaining time retained. The original exact-4:00 checkpoint had only 537/1,800 usable observations. A [coverage-only amendment](results/protocol_amendment.json), recorded before any accuracy scoring, replaced that brittle timestamp with the causal pre-cutoff window. Its evaluation coverage is 726/800 games. Other usable stretches remain even when a checkpoint is ambiguous.

## Frozen design

- 1,000 development games before March 2026, 200 March–April 2026 evaluation games, and 600 November–December 2026 replication games. All are outside the preceding 900-game market-prior sample. The historical seasons have been studied previously; these are holdouts from the new fits, not globally pristine data.
- Same recorded-start-minus-five-minute winner VWAP inputs, paired-price coherence, mapped team identity and scoreboard checks. Optional pregame total contracts; missing totals retain the winner-anchor fallback.
- Primary checkpoints: pregame, first-half 10:00, halftime, second-half 10:00, approximately 5:00, and the 4:20–4:00 window. No primary state has fewer than 240 seconds remaining in the second half.
- Winner anchoring chooses 50/75/100% by Brier loss; total and margin choose joint-anchor weights independently by CRPS. Selection uses development only. “Weight” means a fraction of the fitted PPP shift, not a weighted average of output probabilities.
- Tail fitting uses the earlier 695 development games. Family selection uses the later 305, separated at February 7, 2026 with no split calendar day. Final selected algorithms and fixed controls refit on all 1,000 development games before either evaluation period is scored.
- The anchor choice and tail choice are both frozen before opening holdout accuracy. The first-stage result cannot change the second-stage family, fit, bins or thresholds. Both stages share the same pre-reserved holdouts and are reported in order.

The [protocol](results/protocol.json) and amendment are authoritative. `all_choices_locked.json` records coefficients, source hashes and the refitted tail parameters before evaluation.

## Tail comparison

The incumbent is the **event simulator's empirical final-outcome distribution**, not an assumed normal. Comparators are a phase-calibrated normal, Student-t and skew-normal. They use the same fitted underlying continuous mean and variance; the latter two change only shape. This separates ordinary bias/dispersion recalibration from a tail-shape benefit.

Fits use standardized residuals `(observed final outcome − simulated mean) / simulated SD`, separately for total/margin and pregame/H1/halftime/H2. Multiple snapshots within a phase share one game's likelihood weight. Student-t degrees of freedom are bounded 2.2–80; skew-normal shape is bounded −12–12. Neither support limits nor shape bounds are chosen after seeing holdout outcomes.

Final totals have integer support at or above observed points. Final margins have integer support excluding zero. Parametric probabilities integrate over half-point bins, truncate impossible negative remaining totals and remove the zero-margin atom. Quantile checks verify those restrictions. These are marginal probability calibrators; they do not create a newly validated coherent joint score-path distribution.

Primary tail loss is Brier loss at shared selected-anchor-native 1/5/10% lower and upper thresholds, averaged over all games, not only games that eventually landed in a tail. Secondary outputs include 1% tails, binary log loss, calibration counts with game-bootstrap uncertainty, actual total/spread contracts, margin-implied winner probabilities, and approximate CRPS from 512 deterministic quantiles. CRPS approximation is a guardrail, not the tail-selection objective. Game/week bootstrap intervals preserve repeated-state dependence.

## Run order

Use `college_basketball/data/modeling/live_v1/.venv/bin/python` and the following scripts in this folder:

1. `prepare_market.py` — select the disjoint sample and lock the protocol.
2. `prepare_replay.py` — prepare causal prefixes using the adapted frozen replay builder.
3. `run.py anchors --workers 6` — fit per-game anchors from pregame inputs only.
4. `run.py development --workers 6`, then `anchor_scores.py development` — select stronger-anchor weights.
5. `tail_study.py development` — select/refit tail calibration and freeze **all** choices.
6. `run.py evaluation --workers 6`, then `anchor_scores.py evaluation` — evaluate the reserved games.
7. `tail_study.py evaluation` — score the fixed second stage without new fitting or selection.
8. `figures.py` and `evidence.py`, then `audit.py` — export standalone figures and tables, and verify source/input/draw hashes.

The first prepare step refuses to overwrite a locked protocol. Forecast jobs resume by game with hash checks. All raw inputs, draws and detailed per-state scores remain in ignored `data/modeling/market_anchor_tails_v2/`; compact evidence, protocols and code are versioned.

```bash
college_basketball/data/modeling/live_v1/.venv/bin/python -m unittest discover -s college_basketball/modeling/market_anchor_tails_v2 -p 'test_experiment.py' -v
```

Tests cover exact V2 path parity under the weight grid, CDF/quantile agreement, legal discrete support, matched underlying continuous moments, future-label isolation, sample disjointness and cutoff/partition integrity. No market-edge or fill-quality claim follows from comparison to historical execution prices.
