# Frozen v3 evaluation checkpoint

Version 3.0.0 reached 1,505/1,671 (90.07%) on previously inspected games, but its untouched 1,000-game validation accepted only **874/1,000 (87.4%)**. This misses the requested 90% target. The failed holdout is preserved in [v3_holdout_results.json](v3_holdout_results.json), with [freeze_v3.json](freeze_v3.json), [selection_v3.json](selection_v3.json), and [methodology_v3.md](methodology_v3.md). Further development requires a new disjoint holdout and a new freeze.

The prior version 2 report below is historical, not the current result.

---

# Possession reconstruction v2: exclusion review and fresh validation

Version 2 accepts **606/1,000 fresh games (60.6%)** for game-level pace. On the same 600 previously tested games, acceptance rises from **131/600 (21.8%) to 355/600 (59.2%)**. External score/stat/count-disagreement thresholds were not relaxed.

The earlier **300 games were a validation sample**, not our inventory. We already have **102,693 NCAA PBP games**, with 18 season labels (2010–2027, 2027 partial). The three completed seasons used here contain **18,833 NCAA games**. NCAA inventory counts include games outside the completed ESPN-linked sampling frame; these are different denominators.

## What the excluded games revealed

[exclusion_review.json](exclusion_review.json) compares all 600 previously tested games and preserves source excerpts for 15 targeted cases. It distinguishes confirmed source conflicts from unresolved reconstruction questions. The cases were chosen to investigate recurring failure types, not to estimate manual ground-truth accuracy.

| Disposition of prior 600 games | Games |
|---|---:|
| Previously excluded, recovered through reconstruction rules | 192 |
| Previously excluded, recovered with bounded FT-clock repair | 34 |
| Accepted by both versions | 129 |
| Still excluded with confirmed event/box-stat conflict | 3 |
| Still excluded; source defect versus remaining rule gap unresolved | 240 |
| Previously accepted, now withheld for count/and-one ambiguity | 2 |

All **129 games accepted by both versions have unchanged per-team counts**. There are 226 newly accepted games and two new exclusions, a net gain of 224. The two new exclusions are Nebraska–Wisconsin `401600363` (ambiguous and-one association) and Southern Illinois–Indiana State `401601900` (multiple first-half count vectors).

Representative findings:

| Case | Diagnosis and treatment |
|---|---|
| Vanderbilt–Kentucky `401597171` | An ordinary technical creates a statistical turnover while Vanderbilt remains entitled to ordinary FTs. Fixed control logic; keep the turnover in the box check. |
| Purdue–Michigan `401600346` | Flagrant FTs retain Purdue's ball. Fixed retained-possession handling. |
| Davidson–Wright State `401589373` | Held-ball transfers already have turnover/steal records. Fixed double counting. |
| Jacksonville–Georgia Southern `401594619` | Same-player basket and explicit and-one foul/FT clocks differ by five seconds. Bounded association fixes the sequence. |
| Denver–Idaho State `401594599` | Offensive rebound is timestamped after the and-one and opposing defensive rebound it must precede under the accepted control path. Recovered using a bounded FT-stoppage window; exact timing remains unapproved. ESPN repeats the same bad clocks. |
| Western Kentucky–FIU `401744546` | Turnover, steal and made three share a rounded `00:00`. Fixed horn handling recognizes observed offense without inventing an empty inbound possession. |
| Grambling–Arkansas-Pine Bluff `401606615` | UAPB raw turnovers 11 versus ESPN box 10: confirmed cross-source conflict, still excluded. |
| UMES–Cairn `401604793` | Cairn raw FGA/3PA 56/17 versus box 53/16 despite matching scores: confirmed conflict, still excluded. |
| Charleston Southern–UNC Asheville `401601241` | Both teams have one extra raw turnover versus boxes: confirmed conflict, still excluded. |
| Alcorn–Alabama State `401600118` | Recorded Alcorn turnover/opposing steal followed by Alcorn shooting with no return of control. Both feeds repeat it; source omission or remaining semantics unresolved. |
| King–ETSU `401604369` | Basket, non-shooting foul eight seconds later, then another shot by the scoring team. Needs original gamebook/video to distinguish retained-ball foul timing from missing control. |
| Drexel–UNCW `401600623` | A made 1-of-1 FT followed by a lane-violation turnover may conceal a nullified additional attempt. Recorded attempt/award numbering is insufficient; still excluded. |

A successful local repair does not approve an entire game: Canisius–Mount St. Mary's `401594257` has a recoverable late-rebound pattern but other unresolved failures. A failed control search is **not itself proof of bad data**.

## Engine changes

The v1 sequential state machine has been replaced, for approved counts, with a complete constrained search over same-clock live actions. It keeps all feasible states/count vectors across a period and accepts only invariant per-team counts. It never invents a missing live event or drops an inconvenient recorded shot, rebound, FT or turnover. A matched technical turnover is reinterpreted as statistical rather than live; its original event is retained.

Common repairs cover numbered FTs and and-ones, ordinary technicals, statistical technical turnovers, unambiguous retained-ball penalties, offsetting technicals, held-ball turnover correspondence, loose-ball foul awards, nullified one-shot and-ones and rounded horn sequences. If strict ordering fails, FT/rebound windows allow at most five seconds on either side of the stoppage, at most ten seconds after merging; all feasible orders must still agree on counts. Raw clocks and repair evidence are preserved.

This separates confidence in **counts** from confidence in **event timing/ownership**. All accepted fresh games have multiple feasible event paths; no game is certified for detailed possession features. The representative possession export must not be treated as uniquely observed chronology.

The [NCAA statistics manual](https://s3.amazonaws.com/fs.ncaa.org/Docs/stats/Stats_Manuals/Basketball.pdf), Section 4 A.R. 6–7, 11–13, supports the distinction between nullified FT attempts, technical statistical turnovers and live control changes. The [2024–25 men's rules](https://nbcsports.brightspotcdn.com/15/c2/e15320424538aa0c375182350c65/ncaa-2024-25-mens-rules.pdf), Rule 10 penalties, supports retained-ball and offsetting-foul handling. The timing bounds are explicit reconstruction assumptions, not NCAA rules.

## Untouched test design

- Fresh selection: **1,000 games**, seed **20270101**, 333/333/334 from seasons ending 2024/2025/2026.
- Selection was recorded before engine development and excludes the 60 development games, all 600 prior test games and known diagnostics.
- Sampling uses completed ESPN schedule IDs, without filtering on PBP/box availability or replacing failed games. Post-exclusion candidate populations were 6,020 / 6,068 / 6,076.
- Before inspecting test outcomes, the engine bundle, validator and selection were frozen in [frozen_engine.json](frozen_engine.json). Source-file SHA-256 hashes are recorded and checked on every run.
- No changes to engine, validator, selection or eligibility thresholds were made after the fresh results. Regression, development and diagnostics are reported separately.

The frozen engine bundle is `9cfa46379aac12c0fa9c862014173516be5796f534c991d0c8231efed89991bf`. Historical v1.1 results are preserved under [evaluations/v1_1_0](evaluations/v1_1_0/validation_report.md).

## Fresh results

| Check | Result |
|---|---:|
| Pace-eligible games | **606 / 1,000 (60.6%)** |
| Both teams' allocated scoring matches box and schedule | 997 / 1,000 |
| Scoring mismatch | 1 |
| Missing ESPN box references, unassessed | 2 |
| Core box statistics match | 987 / 1,000 |
| Core-stat discrepancies | 11 |
| Internal event-to-allocated-point conservation | 1,000 / 1,000 |
| Overtime games accepted | 27 / 50 |
| Technical/flagrant games accepted | 143 / 341 |
| Accepted games needing bounded FT-clock repair | 57 |
| Accepted games with detailed possession-feature eligibility | 0 |

The acceptance fraction has an approximate 95% Wilson interval of **57.5%–63.6%** for this sampling frame. This measures acceptance coverage, not accuracy of accepted counts. All 606 accepted games pass every external score/stat gate and count-uniqueness requirement. The 394 exclusions retain null approved pace.

| Season ending | Accepted | Sample | Coverage |
|---|---:|---:|---:|
| 2024 | 207 | 333 | 62.2% |
| 2025 | 196 | 333 | 58.9% |
| 2026 | 203 | 334 | 60.8% |

The complete raw sample has 484,264 events. The validator's `rows` sum is 483,251 because two games exit before reference-dependent quality fields are populated. Similarly, its `event_score_conserved` summary is 998 assessed games; inspection of all 1,000 reconstruction artifacts confirms conservation in every game. No missing-reference game is counted as eligible.

The prior provider's naive possession-owner points match both team scores in 855 games, versus 997 reconciled by our scoring allocation. This is a score-accounting comparison, not a ground-truth comparison of possession counts.

### Fresh failures preserved for the next version

- **Southern Miss–Bowling Green `401720999` and BYU–Kansas State `401725735`:** ESPN schedule rows exist but the downloaded ESPN team-box table has zero rows. They are not replaced in the sample.
- **Loyola Chicago–VCU `401724351`:** VCU reconstructs to 83 versus box/schedule 84. At second-half 8:24, NCAA play 407 says `3pt layup` but its structured shot value/type classify it as a two-point layup. ESPN play 247 is a made three by Zeb Jackson. This is a structured-field/text conflict and a future normalization case, not an invented missing point. The frozen v2 engine leaves it excluded; it also has a technical-penalty issue.
- Contact-deadball technicals with associated offensive turnovers still need separate handling from ordinary technical statistical turnovers. Three fresh games exhibit that overlap (`401573417`, `401745817`, `401828434`); all remain excluded. This is a remaining reconstruction gap, not established bad source data.
- **311 games** have no feasible complete control path under current ordering/window rules; **12** have multiple feasible count vectors; **3** hit a search-size limit. These are unresolved, not automatically source errors.
- FT/penalty blockers include incomplete trips (**42**), unresolved technical penalties (**32**), mixed ordinary/technical assignment (**28**), retained-ball ambiguity (**28**) and duplicate/ambiguous FT numbering (**24**).
- **159** differ substantially from at least one provider count; **14** differ substantially from the box heuristic. Counts overlap with other failures. **31** are excluded solely by provider-count disagreement, an explicit next review target rather than a reason to silently loosen the gate.

Special-foul acceptance is **41.9%**, compared with **70.3%** for other games. Before broad team-pace modeling, address that selection bias and establish independent manual count audits. Original NCAA/school gamebooks or video are preferable for unresolved sequences because NCAA and ESPN archives sometimes repeat the same upstream defect. Older seasons also need rules-era validation.

## Validation and artifacts

**55 tests passed:** 40 reconstruction/gate tests, 8 original audit tests and 7 downloader tests. New tests cover all 120 permutations of a same-clock multi-action sequence, count ambiguity, extra live events that cannot be discarded, search limits, special-foul semantics, lane violations, FT-clock bounds, horn rounding and unchanged raw inputs. External score/stat failures still withhold pace.

| Other cohort | Accepted | Purpose |
|---|---:|---|
| Development | 39 / 60 | Rule development only |
| Prior tests, now regression | 355 / 600 | Paired before/after comparison |
| Known diagnostic cases | 7 / 11 | Original problems plus Auburn–Kentucky |

[holdout_results.json](holdout_results.json), [regression_results.json](regression_results.json), [development_results.json](development_results.json), [diagnostic_results.json](diagnostic_results.json) and [exclusion_review.json](exclusion_review.json) contain per-game findings, input provenance and evidence references.

The ignored local directory `college_basketball/data/possession/holdout/9cfa46379aac/` contains all 1,000 game reconstructions plus Parquet exports: **139,693** representative/diagnostic possession rows, **83,206** from approved games. `games.parquet` exposes nullable pace plus count-order/timing flags; `possessions.parquet` carries separate pace and possession-feature eligibility. Raw data remains unchanged. No golf files were modified.
