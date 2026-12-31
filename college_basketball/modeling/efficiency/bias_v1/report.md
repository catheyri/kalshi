# Home-margin bias: diagnosis and fresh-period test

**The main identified cause is model confounding: shrunken team ratings let nonconference scheduling inflate the home-court coefficient.** The structural candidate improves same-conference home forecasts on fresh data, but does not improve the aggregate result enough to meet its locked promotion rule. **The original model remains the default.**

## Where the original +1.31 points came from

On the 5,713 previously evaluated 2026 games with usable possessions, the exact decomposition is:

| Component | Mean margin error, predicted minus actual |
|---|---:|
| Efficiency error using each team’s actual exposure | +1.418 points |
| Predicted pace versus actual mean pace | -0.012 points |
| Assigning equal predicted possessions to both teams | -0.100 points |
| Sum on the exposure-usable population | +1.305 points |

The original +1.313-point figure includes all 5,752 score-reconciled games, including 39 without usable exposures. The conversion from pace to scores does not explain the error. Same-conference home games had +2.022 points of bias; different-conference home games +0.489; neutral-site games −0.162. January was particularly affected at +2.801.

The fitted home adjustment averaged **8.498 points in different-conference home games**. Strong teams disproportionately host weaker opponents in those games. Shrinking the team effects leaves some of that ability gap unexplained, so the common venue coefficient absorbs it. Later, in more balanced same-conference schedules, that inflated coefficient persists: the mean home contribution was 4.468 points, while observed home margin was 2.548 and predicted team-strength margin without venue was only 0.101.

The mechanism is reproducible on fixed outcomes. In the 2026 end fit, reducing the team penalty from 8 to 0.01 lowers the venue log coefficient from 0.02381 to 0.01750. The independent reciprocal-fixture estimate is 0.01578 from 1,022 pairs. This does not establish a causal crowd/travel effect, but it is strong evidence of a regularization/scheduling problem in the fitted venue term.

## Data checks

There were **zero schedule-versus-ESPN-box score or side mismatches** in the checked 2026 completed games. The home-margin bias remains +1.532 points in the 4,979 in-scope games played at the listed home arena; ambiguous arena labels do not drive it. There are 73 nonneutral games at neither listed primary arena and six neutral-designated games at a listed team arena; these flags were retained, not automatically recoded.

Ten NCAA provider aggregate team boxes undercounted by two points. Every one corresponds to a wrong-basket event. The stored reconstruction correctly credits those points, and all affected reconstructed scores match their ESPN boxes and schedules. Our efficiency targets use reconciled schedule period scores rather than the defective aggregate column. The discrepancies therefore do not cause this bias.

## Fix tested

Estimate venue from strict reciprocal home-and-away fixtures, where stable offense/defense differences cancel in paired log-PPP ratios. Pool previous-season pairs with current pairs only after both games clear the existing two-day observation cutoff. Hold that coefficient fixed while refitting the regularized team effects, and give different-conference home/away scheduling a separate signed term. The other selected model settings and the pace model stay unchanged.

Venue correction alone underpredicted different-conference home margins by more than four points in development. The separate scheduling term is therefore necessary for this candidate. Selection used the smallest absolute 2025 margin bias with a lower margin MAE than v0; 2026 was already examined and is reported as development evidence.

| Development season | Old margin bias | Candidate margin bias | Candidate margin MAE |
|---|---:|---:|---:|
| 2025 | +0.978 | -0.051 | 9.403 |
| 2026 | +1.313 | +0.422 | 9.485 |

The model and protocol were locked at **2026-12-30T18:37:53.882434+00:00**, before any 2027 model outcomes were inspected. No model changes or substitutions followed the fresh comparison.

## Fresh period: November 1–December 27, 2026

This is the early part of the season ending in 2027. The unchanged possession reconstruction processed 2,761 completed schedule games with no processing errors. The model scope contains **2,234 conference-affiliated games**: 1,896 strict, 261 estimated and 77 with unavailable possession labels. All 2,234 have reconciled regulation scores and remain in score evaluation; the 77 missing-exposure games are not discarded. Both models receive identical chronological pace forecasts and validated prior-game player-minute shares.

| Population | Games | Old margin bias | Candidate bias | Old margin MAE | Candidate MAE |
|---|---:|---:|---:|---:|---:|
| All | 2,234 | +0.473 | +0.440 | 10.923 | 10.954 |
| Same-conference home | 161 | +4.923 | +0.261 | 9.760 | 8.893 |
| Different-conference home | 1,709 | +0.141 | +0.541 | 11.374 | 11.490 |
| Neutral | 364 | +0.062 | +0.045 | 9.323 | 9.346 |

For same-conference home games, MAE improves by **0.866 points**, with a paired week-block 95% interval of [0.074, 1.322] for the improvement. The bias falls from **+4.923 to +0.261**. That independently supports the identified conference-bias mechanism. However, only 161 such games are available.

Across all games, candidate-minus-v0 margin MAE is **+0.030 points**, 95% interval [-0.087, 0.135]. The aggregate difference is inconclusive and its point estimate is worse. Different-conference home MAE also worsens; the conference gain does not justify replacing v0 everywhere. There are only nine calendar-week blocks, and repeated-team dependence is not fully captured by those intervals.

Strict-label PPP MAE is 11.687 versus 11.693 points per 100 possessions; regulation-total MAE is 13.145 versus 13.143. The change is targeted to margin/venue calibration, with almost no aggregate change to efficiency or total accuracy.

## Decision and follow-up

**Not promoted.** The candidate failed the locked requirement that aggregate margin MAE not increase. The v0 artifact and default prediction interface remain unchanged. The candidate and all fresh outcomes are saved for research; no global subtraction of 1.31 points was applied.

The next candidate should apply conference-specific treatment while preserving the existing nonconference forecasts, then be locked before a later test period. That combination would be a new model selected after these results; reporting its score on this same period as untouched validation would be misleading. January–March 2027 conference play is the useful next test and is not yet available.

All **25 tests pass** (14 original efficiency tests plus 11 fix/adapter/interface tests), including matched-fixture cancellation, fixed-venue independence from shrinkage, pair availability cutoffs, future-result isolation, interaction masking, period-score reconciliation, bootstrap bookkeeping and export/prediction parity. Frozen model/data hashes and the full fresh artifact inventory were checked. The historical three-season dataset, original v0 model and active pace work were preserved.

See [implementation and reproduction](README.md), [diagnosis](results/diagnosis.json), [source audit](results/source_audit.json), [locked protocol](results/protocol.json), [fresh comparison](results/fresh_comparison.json) and [decision](results/decision.json).
