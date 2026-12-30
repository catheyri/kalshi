# Full-season dataset coverage

Seasons 2023–24, 2024–25 and 2025–26. This is full-corpus production coverage using the frozen reconstruction policies, not a new independent accuracy estimate.

**All 18,835 completed scheduled games are retained. 18,501 (98.23%) have usable pace labels. Reliable joint lineup stretches cover 88.77% of total game-clock time.**

| Season ending | Games | Strict pace | Estimated pace | Unavailable pace | Usable pace | Reliable joint lineup time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2024 | 6,243 | 5,396 | 654 | 193 | 96.91% | 91.66% |
| 2025 | 6,292 | 5,551 | 656 | 85 | 98.65% | 88.65% |
| 2026 | 6,300 | 5,626 | 618 | 56 | 99.11% | 86.01% |

## What remains usable

- Lineups: 15,432 full games and 1,428 partial games retain eligible joint stretches; 1,975 games have no eligible joint stretch. Every provisional/ambiguous result remains saved.
- 40,442,521 of 45,559,800 game-clock seconds have eligible joint lineups. Both lineups are identified before minute validation for 44,717,896 seconds.
- 35,526 of 37,670 team-games have their own reliable stretches. One team's reference problem does not remove the other team's independent result.
- 18,835 final-score targets remain available; 18,501 games have regulation pace targets. Period scores reconcile to the final totals in 18,834 games.
- A pace failure does not discard independently usable lineups, and a lineup failure does not discard a pace label. Missing targets remain null, with reasons.

## Source availability

Counts below refer to the completed-game frame. Presence does not certify completeness or accuracy.

| Season ending | Completed games | NCAA PBP | ESPN PBP | Player boxes |
| --- | ---: | ---: | ---: | ---: |
| 2024 | 6,243 | 6,243 | 6,151 | 6,241 |
| 2025 | 6,292 | 6,292 | 6,135 | 6,289 |
| 2026 | 6,300 | 6,297 | 6,275 | 6,300 |

## Identity checks

- 0 conflicting season-level NCAA-to-ESPN team mappings; 0 conflicting observed conference affiliations; 0 duplicated non-null player IDs within a game.
- 44 player-box rows across 39 games lack native player IDs. They remain in `unresolved_player_boxes`; actual event actors without a reliable match stay unmapped. They are never merged into a shared null-ID player.
- 54 player-season records appear under multiple teams, and 6 have multiple display-name forms. These are retained as review flags: transfers, roster placeholders and aliases are possible explanations, not automatic errors.
- 2 NCAA player identities have conflicting corroborated ESPN links. The conflict table is preserved; no player merge is inferred from names alone.
- 54 assessed games reverse the NCAA source's home/away orientation relative to ESPN. All exported sides are mapped by team ID; original sides are retained on lineup stints.

Division membership is inferred from observed season-specific conference affiliation, not independently verified against an official membership directory. Unknown affiliations remain unknown rather than being labeled non-D-I or excluded. Coverage is stratified by this distinction.

The out-of-frame inventories preserve NCAA contest `5737378` (UIC–Aurora, November 30, 2024) without an ESPN mapping, and ESPN game `401726454` (Northwestern State–John Melvin), whose archive has events and boxes while the schedule still says scheduled with zero periods. Neither is silently matched or admitted as a verified completed game.

## Remaining pace and lineup limitations

Most frequent strict blockers among games still unavailable for pace (a game may have several):

| Blocker | Games |
| --- | ---: |
| `no_consistent_event_order` | 157 |
| `box_stat_mismatch` | 131 |
| `large_provider_count_gap` | 130 |
| `large_box_estimate_gap` | 93 |
| `incomplete_ft_trip` | 71 |
| `ambiguous_numbered_ft_group` | 44 |
| `steal_without_unique_turnover` | 26 |
| `held_rebound_box_mismatch` | 15 |
| `unresolved_penalty_assignment` | 12 |
| `missing_or_ambiguous_box_or_schedule` | 11 |
| `held_control_box_mismatch` | 10 |
| `native_rebound_interval_requires_complete_graph` | 9 |

The [cross-game identity review](results/identity_conflict_review.json) examined the two single-game links that disagree with other games. Both were already blocked by the lineup matcher's roster-identity ambiguity checks: the disputed identities receive **zero eligible exposure** in those games. Hawaii game `401722338` still retains 918 seconds of reliable joint lineups; East Texas A&M game `401726022` retains 1,383 seconds. No global ID merge or reconstruction change was made.

2,091 team-games have unresolved minute conflicts. For 356,777 played player-games with fully identified exposure, the mean absolute difference from printed minutes is 17.51 seconds; median 16.00; 95th percentile 39.00; maximum 2,100 seconds. These statistics include failed teams, not just accepted lineups; large discrepancies remain provisional.

354,224 pass the display allowance alone and 355,010 pass the combined display/clock allowance. Integer minute values use ±60 seconds, fractional values ±1 second, plus 2 seconds per identified stint. These are frozen conservative tolerances, not measured timestamp error or video-ground-truth accuracy.

43 games use the frozen supplemental reference correction policy. Those caches were collected for earlier validation selections rather than uniformly across this full corpus; the coverage report explicitly separates games with and without cached references. Differences between those groups are descriptive, not causal estimates.

| Supplemental reference cache | Games | Usable pace |
| --- | ---: | ---: |
| False | 18,770 | 98.31% |
| True | 65 | 75.38% |

## Verification and artifacts

All 18,835 game artifacts passed independent conservation/partition/eligibility checks. Processing errors: **0**. The separate verifier checked 37,670 compressed artifacts, source/code/table/catalog hashes, the full schedule denominator, canonical team sides, null unavailable targets and exact full JSON/Parquet round trips.

Regression checks reproduce all 1,000 frozen pace labels and all 180 frozen lineup coverage results without differences. Five adapter tests and the existing 15 lineup tests pass. The 96-game initial export smoke test preceded full materialization; it is an integration check, not an accuracy holdout.

The local catalog is [`data/dataset/v1/dataset.duckdb`](../data/dataset/v1/dataset.duckdb). [Usage and reproduction](README.md) describe its tables, flags and constraints. Tracked reports: [summary](results/summary.json), [full coverage slices](results/coverage.json), [identity checks](results/identity_preflight.json), [run manifest](results/run_manifest.json), and [verification](results/verification.json).

Full team/conference/month/OT/margin/special-foul/source-availability slices remain in the coverage JSON. Conference and team slices count team-game appearances; intraconference games contribute two appearances. Raw data and full derived tables remain under the basketball folder and outside Git.

The dataset supports retrospective game-level pace/efficiency research and qualified lineup exposure. It does not yet certify possession timing, same-clock scoring attribution, live/as-of features, official historical division membership, or player stat totals beyond the existing minute/identity checks. No predictive model has been trained by this build.
