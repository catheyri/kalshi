# 3. Fast/slow matchup interactions — completed

The additive two-team pace rule remains the default. A nonlinear challenger won 2025 selection but did not improve overall 2026 accuracy.

| Candidate | 2025 MAE | 2026 MAE |
|---|---:|---:|
| Additive baseline | 3.128312 | 3.131424 |
| Absolute pregame rating gap | 3.123957 | 3.129372 |
| Rating product | 3.126096 | 3.131593 |
| Gap and product | 3.124152 | 3.131065 |
| Gap, product and squared combined rating, selected | **3.123223** | 3.132123 |

The selected model's 2026 MAE difference is +0.00070 possessions, with a week-block 95% interval of −0.00247 to +0.00417. These differences are practically small. Choosing the gap-only version after seeing the 2026 ranking would reuse the comparison period for selection.

Features use the original filter's **pregame** stable-plus-drift team effects: `abs(a-b)/4`, `a*b/9`, and `(a+b)^2/16`. They are symmetric under exchanging teams and regularized at the existing context precision of 20. Each game's ratings use only outcomes that have cleared the two-date lag. There are no unrestricted team-pair effects, realized pace inputs or season-end ratings in earlier predictions.

## Matchup diagnostics

Strata were defined before examination using team effects above +1.5 or below −1.5 possessions. Positive bias means overprediction.

| 2026 strict stratum | Games | Baseline MAE / bias | Selected MAE / bias |
|---|---:|---:|---:|
| Fast–fast | 281 | 3.090 / −0.013 | 3.113 / +0.152 |
| Slow–slow | 353 | 2.968 / −0.489 | 2.967 / −0.334 |
| Fast–slow | 543 | 3.134 / +0.407 | 3.124 / +0.292 |

There is a descriptive hint that mixed matchups finish slower than the additive estimate, and the final fitted gap coefficient is negative. But correcting that slice introduces error elsewhere. These ratings contain uncertainty and the nonlinear terms overlap; the coefficient is not evidence that the slower coach controls the game.

## Disposition and follow-up

Do not promote the interaction model. Keep gap-only as a small, predeclared future challenger. A stronger mechanism test would use separately certified offensive and defensive possession durations, because aggregate game counts do not reveal which team controlled possession length. Evaluate the interaction again after context and personnel changes are independently confirmed, using new seasons rather than further selection on 2026.

Runner: [study03_matchups.py](study03_matchups.py). Inputs, selection, all candidates, intervals and diagnostics: [03_matchups artifacts](../results/research_cycle_v1/03_matchups/). Symmetry and temporal exclusion tests are in [test_research.py](test_research.py).
