# 4. Directional personnel and conditional drift — completed

The available player boxes support a small directional signal, but not a confident model upgrade. Broadly increasing drift after rotation changes did not help; strong mean reversion was also unhelpful.

## Directional player changes

For each team with enough valid history, project minutes from the last three available games and subtract the average shares in its earlier season games. Combine both teams' signed player-share changes into one sparse design row. Regress the original model's **chronological** pace errors on these changes, using ridge penalties 0.1, 1, 10 and 100. Refit on Mondays using games through Saturday, pooling available prior seasons and current-season observations. New/unseen player coefficients are zero.

This tests changes around an established rotation, not player talent levels or possession-aligned on-court effects. Each team's signed changes sum to zero. Missing/invalid boxes do not become zero-minute appearances. Native ESPN identities are used without name-based merging. Prior seasons may inform a transferred player's coefficient, but cannot establish that his effect transfers across roles.

| Player correction | 2025 MAE | 2026 MAE |
|---|---:|---:|
| None | 3.128312 | 3.131424 |
| Ridge 0.1 | 3.166208 | 3.162104 |
| Ridge 1, selected | **3.126611** | **3.127691** |
| Ridge 10 | 3.127882 | 3.130784 |
| Ridge 100 | 3.128265 | 3.131354 |

The selected improvement is 0.00373 possessions; the week-block 95% interval is −0.00958 to +0.00149. There are nonzero player-change rows in 4,818 of 5,752 scheduled 2026 games. Weak regularization clearly overfits. Neither small in-sample player coefficients nor the small aggregate gain establish causal player effects.

## Conditional drift and mean reversion

Rotation-dependent process variance multiplies a team's baseline variance rate by `1 + k × lagged_rotation_change`, with k of 5 or 20. It uses the last assimilated game's pregame rotation feature; it never uses the upcoming game's realized minutes. The alternative Ornstein–Uhlenbeck transition lets a team's deviation decay toward its stable-season effect with e-folding times of 60, 120 or 240 days. Those times are **not recency half-lives**; historical evidence for static effects remains undiscounted.

| Drift variant | 2025 MAE | 2026 MAE |
|---|---:|---:|
| Baseline random walk | 3.128312 | 3.131424 |
| Rotation multiplier k=5 | 3.132740 | 3.130610 |
| Rotation multiplier k=20 | 3.156475 | 3.145332 |
| Mean reversion, 60 days | 3.131224 | 3.138669 |
| Mean reversion, 120 days | 3.126844 | 3.133669 |
| Mean reversion, 240 days, selected | **3.125938** | 3.131381 |

The selected 240-day model is essentially tied in 2026: difference −0.00004, interval −0.00209 to +0.00237. Faster reversion and strongly increased rotation-triggered drift are worse. The stale last-observed rotation proxy may miss abrupt changes, so this does not rule out an availability-aware process model.

## Disposition and follow-up

Retain fixed slow drift. Keep directional minute shares as a low-priority challenger with strong regularization; do not present the fitted coefficients as player rankings. The more valuable data investment is timestamped injuries, projected starters and expected minutes before tipoff. Then test role-aware player effects and abrupt availability changes, with uncertainty for expected rotations. Possession-aligned effects require a separate timing/ownership certificate.

Runner: [study04_personnel.py](study04_personnel.py). Full selections, subgroup results, hashes and per-week training cutoffs: [04_players](../results/research_cycle_v1/04_players/) and [04_conditional_drift](../results/research_cycle_v1/04_conditional_drift/). All comparisons remain development evidence.
