# 2. Calendar, schedule and opponent quality — completed

Some apparent pace movement is explained by matchup quality and schedule context, but those adjustments do not eliminate the benefit of slow team drift.

| Candidate | 2025 MAE | 2026 MAE |
|---|---:|---:|
| Original drift baseline | 3.12831 | 3.13142 |
| Remove conference flag | 3.13741 | 3.13565 |
| Remove season progress | 3.13445 | 3.13864 |
| Remove neutral flag | 3.13575 | 3.13620 |
| Remove raw-margin mismatch | 3.12757 | 3.13188 |
| Remove rotation features | 3.13676 | 3.15016 |
| Opponent-adjusted mismatch | 3.12542 | 3.12313 |
| Piecewise season progress | 3.12719 | 3.13040 |
| Rest features | 3.12279 | 3.12148 |
| Repeat-opponent indicator | 3.12886 | 3.13231 |
| Combined context, selected | **3.11783** | **3.11509** |

The combined candidate replaces raw-margin mismatch with opponent-adjusted mismatch and adds January/March hinges, rest and repeat-opponent indicators to the existing context bundle. The 2026 improvement is 0.01634 possessions (week-block 95% interval −0.03218 to −0.00262). Its RMSE is 3.96894 versus 3.99145. January bias falls from +0.270 to +0.207 and March/April bias from −0.469 to −0.300. These are remaining residual patterns, not proof of a causal calendar effect.

The adjusted-strength proxy is a separate daily ridge model of reconciled regulation margins: home rating minus away rating, fixed three-point nonneutral home correction, precision 10, and 50% prior-season carryover. Those constants were fixed, not tuned against pace. Counts are not needed for the margin target. Outcomes enter after the same two-date lag. The last two source dates are conservatively omitted from the next season's strength prior. This is a deliberately simple opponent adjustment; it is not the independently fitted efficiency model.

Rest is capped at seven days. Short rest means at most two days, averaged over the two teams. Repeat-opponent status uses earlier fixtures. Historical fixture dates were known in principle before tipoff, but archived publication/postponement timestamps are unavailable; prospective use must read the actual as-of schedule. All outcome-based features remain lagged.

## Does the richer context remove drift?

We froze the 2025-selected context and compared monthly random-walk standard deviations 0, 0.5, 1 and 2. The same **1 possession per 30 days** setting won 2025 selection.

| Monthly drift SD | 2025 MAE | 2026 MAE |
|---|---:|---:|
| 0 | 3.14119 | 3.14563 |
| 0.5 | 3.12720 | 3.12836 |
| 1 | 3.11783 | 3.11509 |
| 2 | 3.15412 | 3.13601 |

Thus improved context explains some error without replacing slow team adaptation. The random walk still includes statistical learning and unmodeled inputs; its movements cannot be read directly as coaching adjustments.

## Disposition and follow-up

Advance the combined context as a challenger, retaining the original drift model as the benchmark. Repeat-opponent status alone did not help, so prune the selected bundle in a later, separately declared study rather than claiming each included feature is useful. Compare the strength proxy with the efficiency model's **pregame** neutral ratings; audit tournament/rest slices and collect actual schedule-availability timestamps. Confirm on a genuinely new period before promotion.

Candidate definitions and runner: [study02_context.py](study02_context.py). Frozen selections, hashes, full subgroup metrics and paired comparisons: [02_context](../results/research_cycle_v1/02_context/) and [02_context_drift](../results/research_cycle_v1/02_context_drift/). The 2026 season is an already-inspected development comparison.
