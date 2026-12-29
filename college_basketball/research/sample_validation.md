# Ten-game validation: scoring passes more often than possession quality

Audited December 29, 2026. **NCAA-derived possession scoring matches ESPN box scores for all 10 games and all 20 teams. ESPN scoring-event totals match in only 8 games. The data is useful, but possession boundaries, event fields, and lineups need quality gates before modeling.**

## Sample and method

The previous three seasons mean the three most recent completed seasons: **2023–24, 2024–25, and 2025–26**. Sampled 3, 3, and 4 games respectively, without replacement, from the completed ESPN schedule. Python `random.Random(20261229)` draws from sorted game IDs. The seed and allocation were fixed before inspecting outcomes; games were not filtered for PBP availability or replaced after selection. The completed-game populations were 6,243, 6,292, and 6,300.

All selected games had both PBP sources, NCAA possession records, both team-box datasets, and both schedules. The random sample includes three games against non-Division-I opponents; these are retained. All ten are regulation games, so this sample does not test overtime handling in real data.

Read **4,884 NCAA event rows, 4,014 ESPN event rows, and 1,397 NCAA possession rows**. Rechecked local SHA-256 hashes for the 21 input files against the collected manifest. Compared:

- NCAA possession `pts`, grouped by possession owner, to ESPN box-score points for each team.
- Every NCAA possession's points and owner to its underlying event rows; checked both directions for missing possession keys.
- Made-event scoring by the actual scoring team, ESPN events grouped into possessions, final running scores, schedule scores, and box-score shooting arithmetic.
- Shooting attempts/makes and turnovers reconstructed from events; 11 NCAA-derived box statistics against ESPN box statistics.
- Duplicate records/IDs, clocks, period order, score changes, missing fields, lineup completeness, free-throw trips, and possession timing/counts.

The NCAA team boxes and schedules share the NCAA event-processing lineage. Their agreement is an internal check. The ESPN box-score comparison is the more useful separate-source check; neither archive is treated as independently adjudicated truth. No source data was changed.

## Per-game results

Scores and possession counts below are **home–away**. NCAA scoring is the sum of possession `pts`; ESPN scoring is the sum of `score_value` on `scoring_play` events, grouped into possessions and credited to the scoring team. All scoring events in this sample have a possession assignment.

| Season | Home vs. away | ESPN box | NCAA possession points | ESPN event points | NCAA possessions | ESPN possessions |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 2023–24 | South Alabama vs. SIUE | 86–74 | 86–74 | 86–74 | 61–61 | 60–60 |
| 2023–24 | Louisville vs. Notre Dame | 50–72 | 50–72 | 50–72 | 66–65 | 67–66 |
| 2023–24 | Queens vs. Carolina University | 112–64 | 112–64 | **113–64** | 72–73 | 72–73 |
| 2024–25 | Idaho State vs. Southern Oregon | 87–63 | 87–63 | **85–63** | 66–66 | 66–65 |
| 2024–25 | CSU Bakersfield vs. UC Davis | 75–64 | 75–64 | 75–64 | 66–65 | 65–64 |
| 2024–25 | South Carolina State vs. NC Central | 87–71 | 87–71 | 87–71 | 74–77 | 74–75 |
| 2025–26 | Lipscomb vs. Bryan | 98–53 | 98–53 | 98–53 | 75–75 | 76–76 |
| 2025–26 | UConn vs. New Haven | 79–55 | 79–55 | 79–55 | 66–66 | 65–65 |
| 2025–26 | Dartmouth vs. Cornell | 90–111 | 90–111 | 90–111 | 78–78 | 77–77 |
| 2025–26 | Morgan State vs. Howard | 59–84 | 59–84 | 59–84 | 73–74 | 71–72 |

Every NCAA possession also reconciles to the sum of its underlying made events. All final running-score fields, both schedules, and box-score shooting arithmetic match the ESPN box-score totals. That final-score agreement conceals the two ESPN event-scoring errors below.

## Confirmed inconsistencies

**Queens–Carolina University, game `401583721`: an ESPN shot is worth one point too many.** First half, 3:31, ESPN play 130 describes Deyton Albury making a three-pointer and sets `score_value=3`, but its scoreboard advances by two. The NCAA event at the same time, play 208, describes a made two-point hook shot. Summing ESPN scoring events produces 113 rather than 112 for Queens. Its preserved final scoreboard is correct. This is an event-description/value inconsistency, not a missing possession.

**Idaho State–Southern Oregon, game `401720878`: an ESPN scoring event contributes zero.** Second half, 17:21, ESPN play 175 has `scoring_play=true`, null text, and `score_value=0`, while the home scoreboard rises by two. NCAA play 277 records an Evan Otten two-point hook shot assisted by Dylan Darling. ESPN event scoring totals 85 instead of 87. Missing-value handling must not silently turn this into a valid zero-point event.

**South Carolina State–NC Central, game `401727130`: one free-throw trip is split into two NCAA possessions.** In the second half, Keishon Porter's first of two free throws appears at 3:49 in possession 134, and the second at 3:44 in possession 135. Both carry `ft_trip_id=16`; only substitutions intervene. The clock runs five seconds between free throws, and the possession number changes. This is direct evidence that final-score reconciliation does not validate possession boundaries.

**CSU Bakersfield–UC Davis, game `401714313`: incomplete lineups marked `CLEAN`.** There are 68 NCAA event rows with a missing lineup name; for example, at first-half 16:37, the fifth Bakersfield player is null. There are 401 rows with at least one missing lineup player ID. Do not interpret the provider's `CLEAN` status as a guarantee of complete lineups or usable player identifiers.

**Morgan State–Howard, game `401828716`: assist totals disagree.** NCAA-derived boxes give Morgan State 5 assists and Howard 18; ESPN boxes give 6 and 17. The other ten compared box statistics agree for this game. Which assist record is authoritative remains unresolved; no correction was applied.

## Pace and sequence findings

**Possession counts differ in 9 of 10 games.** Define pace here as the average of the teams' possession counts, scaled to 40 minutes using scheduled regulation/overtime length. The absolute NCAA-versus-ESPN pace difference is 0.5–2.0 possessions per 40 in those nine games. Morgan State–Howard is the largest difference: **73.5 versus 71.5**. Different treatment of period endings, retained possession, and administrative events can explain some differences; agreement with a final score cannot adjudicate them.

South Carolina State–NC Central deserves particular review:

- NCAA counts 74–77 possessions, versus ESPN's 74–75. There are five same-team consecutive possession pairs within a half, retained in the JSON with event context.
- Second half, NCAA play 400 records Timmy Adedire's made one-shot free throw at 8:39 in possession 117. Play 401 records his made layup at 8:38 in possession 118, followed by a shooting foul awarding one free throw. This strongly suggests a mis-timed and-one sequence; adjudication is still needed before merging it.
- At second-half 13:02, South Carolina State is credited with a defensive rebound, followed at 13:00 by an NC Central made layup, with no intervening turnover recorded. This could reflect a rebound-label error or a missing change of possession. It is an unresolved sequence gap.

Morgan State–Howard also has consecutive Howard field goals at first-half 10:06 and 9:34 without a Morgan State event between them. NCAA assigns two Howard possessions; ESPN puts both baskets into one. The available sequence is insufficient to determine the correct intervening possession history.

**Duration fields do not consistently cover the entire game.** Nine NCAA streams stop before 0:00, leaving 1–28 seconds after their last recorded event. Summed possession durations are 2,372–2,400 seconds and match the final event's elapsed clock in this sample. Treat the unrecorded final seconds explicitly; do not infer a shorter game from these durations. There are 20 zero-duration possessions; these can arise from free throws and dead-ball events and are review signals, not automatically errors. The longest duration is 77 seconds; an offensive rebound can extend a possession beyond one shot-clock interval.

For an additional diagnostic, the JSON includes `FGA - ORB + TO + 0.475*FTA`, averaged across teams and normalized to 40 minutes. This is a heuristic estimate, not an exact target that PBP counts must equal. No possession count was forced to match it.

## Other quality checks

- **Passed:** no duplicate full event rows, duplicate play numbers, duplicate ESPN event IDs, or duplicate NCAA possession keys. No missing possession-table/event keys, negative or missing NCAA possession durations, invalid clocks, backward clock steps, or decreases in final running-score streams. NCAA `game_seconds` agrees with the parsed clock. These checks concern the processed ordering; the free-throw example shows that monotonically decreasing clocks can still be wrong.
- **Passed:** NCAA event-derived FGA/FGM/3PA/3PM/FTA/FTM/turnovers match ESPN boxes for all 20 teams. All 11 compared NCAA-derived box statistics match except the two assist totals above. ESPN FGA/FGM/FTA/FTM/turnovers also match; shot-value completeness limits its three-point checks.
- **Field completeness:** ESPN `shot_value` is missing on every field-goal row in seven selected games, and on two field-goal rows in Idaho State–Southern Oregon: **858 rows across eight games**. Three-point counts from this field are reported as unavailable, never as zero. Some older and newer files therefore need field normalization or event-text parsing.
- **Score reconstruction:** 21 NCAA rows across eight games have `score_rebuilt_flag=true`. All sampled NCAA running scores use the provider's rebuilt stream. These flags often reflect within-timestamp score ordering, but the original and rebuilt scores should both be retained for auditability.
- **Identity completeness:** 703 NCAA events lack an ESPN team mapping, all in the three games against Carolina University, Southern Oregon, and Bryan. Matching by team ID alone would drop their events. There are also 722 named-player events with missing player IDs, and 2,007 rows across five games missing at least one lineup player ID. Missing IDs are distinct from missing lineup names.
- **Administrative events:** 62 ESPN rows have no possession assignment, but none is a scoring event. Team IDs are also absent on some administrative rows. These are not blanket failures; missing assignments on scoring or possession-ending actions require separate handling.

## Implication for the model

Use NCAA events as the initial scoring backbone and ESPN boxes as a reconciliation check. This sample supports that choice for scoring, but it does **not** establish that all NCAA games are clean. Keep an explicit per-game status for scoring reconciliation, possession boundaries, event completeness, and lineup/ID coverage.

Before pace modeling, validate free-throw trips and and-ones, period-end handling, and changes of possession; flag games with unresolved source differences. Before player/lineup modeling, require complete and stable player identities. Preserve both sources and apply corrections in a separate derived layer with provenance. A larger validation sample, including overtime and technical/flagrant-foul cases, is needed before estimating an overall error rate.

## Reproduce and inspect

- [Audit script](validate_sample.py)
- [Structured results, sampled IDs, hashes, and event evidence](sample_validation.json)
- [Validation tests](test_validate_sample.py)

```sh
college_basketball/.venv/bin/python college_basketball/research/validate_sample.py
college_basketball/.venv/bin/python -m unittest discover -s college_basketball/research -p 'test_validate_sample.py' -v
```

The default uses the latest local bulk manifest. To repeat this exact snapshot after a refresh, pass `--manifest college_basketball/<inventory_path>/manifest.json`, using `inventory_path` from the structured results. Exact input assets are versioned locally. Full sampled source rows are saved under ignored `college_basketball/data/validation/sample_20261229/`; only the audit, findings, and selected evidence are tracked.

Data attribution: SportsDataverse's NCAA-derived and ESPN-derived archives, documented in the [collection sources](../data_collection/README.md#sources).
