# Possession reconstruction validation — version 1.1.0

**Scoring reconciles in all 300 fresh holdout games. Only 69 games pass the conservative pace gate.** The implementation fixes identifiable ordering/scoring problems and records unresolved ones. It is suitable for further possession research; the accepted subset is too selective to treat as a representative team-pace training dataset.

## Evaluation design

Used the downloaded 2023–24, 2024–25, and 2025–26 men's seasons. Sampling starts from completed ESPN schedules, without filtering on PBP availability or replacing inconvenient games.

1. The original ten diagnostic games and a known Auburn–Kentucky flagrant-scoring game are kept separate from random evaluation.
2. Seed `20261230` selected 20 development and 100 initially held-out games per season. Engine 1.0 and validation thresholds were frozen before inspecting that test set.
3. That first test exposed two explicit own baskets misclassified upstream as turnovers, and one cross-source home/away reversal. We preserved the first evaluation, added own-basket scoring and team-ID matching, and reclassified its 300 games as regression data.
4. Seed `20261231` selected a **new 100 games per season**, excluding all previously inspected development/test/diagnostic games. Engine 1.1, validator, and sample hashes were frozen before this new test. No further engine or validator tuning followed it.

The final test contains **145,459 NCAA event rows**, 280 regulation games, 18 single-overtime games, one double-overtime game, and one triple-overtime game. All 300 had NCAA events and usable independent boxes. Source hashes, selected IDs, per-game outcomes, and issue/repair references are in [holdout_results.json](holdout_results.json).

## Fresh holdout results

| Check | Result |
| --- | ---: |
| Reconstructed scoring matches both teams' ESPN boxes and schedule | **300 / 300 games** |
| Every event point conserved in reconstructed possessions | **300 / 300** |
| Core shooting/turnover statistics match boxes | **298 / 300** |
| Pass all pace gates | **69 / 300 (23%)** |
| Excluded from pace | **231 / 300** |
| Overtime games passing pace gate | **9 / 20** |
| Games with documented repairs | **298 / 300** |
| Naive provider possession points grouped by owner match boxes | **258 / 300** |

The reconstructed scoring therefore reconciles **42 additional games** compared with naive provider possession-owner scoring. This is primarily a scoring-attribution improvement, not proof of correct possession counts. All 300 games in this final cohort conserve points within the possession records themselves; none needed the optional outside-possession supplemental ledger.

| Season | Games | Score matches | Pace gate passes |
| --- | ---: | ---: | ---: |
| 2023–24 | 100 | 100 | 27 |
| 2024–25 | 100 | 100 | 22 |
| 2025–26 | 100 | 100 | 20 |

Among the accepted games, mean absolute differences per 40 minutes are 0.56 versus NCAA provider counts, 0.44 versus ESPN provider counts, and 0.59 versus the box-score estimate. These are **conditional diagnostics, not accuracy estimates**: large reference disagreements are themselves one of the exclusion rules, and neither provider nor the box estimate is a gold-standard possession annotation.

## What was fixed

- **Split free throws:** same-shooter numbered trips stay together when only administrative events intervene, including bounded source-clock drift. The known NC Central attempts at 3:49 and 3:44 now share one reconstructed possession.
- **Reversed and-ones:** the known NC Central free throw at 8:39 and same-player basket at 8:38 now share one possession, supported by the explicit one-free-throw shooting foul. Three fresh holdout games also triggered this repair.
- **Same-clock order:** reordered identifiable FT attempt numbers and shot/rebound pairs. Raw events remain unchanged; the derived action order and original event IDs are auditable.
- **Scoring ownership:** points follow the scoring team, even when foul shots occur during the opponent's possession. The known Auburn–Kentucky case now totals Auburn 94, Kentucky 78, rather than 92–80 from naive attribution. Its complex foul boundaries remain excluded from pace.
- **Own baskets:** initial-test games `401828154` (Memphis–North Texas) and `401824356` (Northeastern–Boston University) contain explicit `2pt wrongbasket ... made` descriptions that the upstream parser labeled `Turnover` with no shot value/result. The revised scorer restores the opponent's two points. Own-basket boundaries remain flagged for review; this repair was tested in regression because the fresh sample happened not to contain an own basket.
- **Team identity:** initial-test Villanova–Wisconsin `401823567` reverses home/away roles between NCAA and ESPN. Validation now uses team IDs instead of positional labels. The fresh holdout independently contained another reversal, Furman–Coastal Carolina `401582112`, which reconciles after ID matching.
- **Game length:** period-ending entitlements are explicit; silent final seconds no longer shorten the pace denominator. Overtime uses five-minute periods. We verified full-duration coverage and withheld pace whenever that invariant failed.

The original Bakersfield lineup gaps and assist disagreements are not guessed away. Missing lineup identities are measured separately; this is not a lineup reconstruction or certification system.

## Remaining exclusions

Counts overlap because one game can have several issues:

| Pace blocker | Games |
| --- | ---: |
| Unexplained change of control | 206 |
| Rebound without an established live miss | 149 |
| Technical/flagrant-foul game awaiting boundary review | 95 |
| Large disagreement with a provider's count | 56 |
| Defensive rebound attributed to the current offense | 53 |
| Orphaned numbered free throw | 35 |
| Another shot after a miss with no resolved rebound/award | 34 |
| Incomplete FT trip | 22 |
| Steal without a paired turnover | 21 |
| Large box-estimate discrepancy | 5 |
| Core box-stat mismatch | 2 |
| Per-period possession imbalance | 1 |
| Unresolved held ball at period end | 1 |

These are detector outcomes, not verified counts of source errors. Some represent unsupported ordering or rule cases in our conservative engine. For example, a defensive rebound followed by the other team's offensive action can reflect a missing turnover, a mislabeled rebound, or a foul/retained-ball sequence. The engine records that ambiguity instead of inventing a transition.

The two core-stat discrepancies are:

- `401604793`, Maryland Eastern Shore–Cairn: Cairn has 56 FGA / 17 three-point attempts in NCAA events versus 53 / 16 in ESPN boxes. Points still agree.
- `401601241`, Charleston Southern–UNC Asheville: events contain one more turnover for each team than the ESPN boxes. Points still agree.

No unsupported fixes were applied to those games. No ineligible game has a non-null approved `pace_per_40` in the exported game table.

## Validation history and limits

| Cohort | Games | Scoring matches | Pace gate passes | Role |
| --- | ---: | ---: | ---: | --- |
| Development | 60 | 60 | 14 | Used to build rules |
| Initial test, version 1.0 | 300 | 297 | 62 | Exposed own-basket and identity problems |
| Same initial games, version 1.1 | 300 | 300 | 62 | Regression only |
| Fresh test, version 1.1 | 300 | 300 | 69 | Untouched final evaluation |
| Known diagnostic cases | 11 | 11 | 5 | Targeted regressions, outside random rates |

The initial three scoring failures consisted of two real parser omissions and one validation identity mismatch; they should not all be described as missing NCAA points. The complete initial results and hashes are retained under [evaluations/v1_0_0](evaluations/v1_0_0/holdout_results.json).

Twenty-five automated tests passed, covering offensive-rebound continuity, FT/and-one order, live versus dead-ball rebounds, turnover/steal pairing, silent endings, overtime, technical scoring, own baskets, missing metadata, box mismatches, and neutral-site identity. Metamorphic checks verify that poisoned upstream possession labels do not affect our results and that input records are not modified. Additional artifact checks confirmed disjoint samples, frozen code hashes, real-case repairs, full scoring conservation for the eligible exports, and zero leaked pace values for excluded games.

There is no independently hand-labeled full-game possession gold set here. Passing the gate is evidence of internal and cross-source consistency, not a guarantee of every boundary. Excluding 77% of this sample—especially all technical/flagrant games—can bias team and style estimates. **Do not train a general team-pace model from this accepted subset without addressing coverage and selection bias.** The next substantial work is adjudicating unresolved sequences against school gamebooks/other feeds and improving special-foul and same-clock control ordering, followed by another fresh evaluation.

## Artifacts

- [Implementation and usage](README.md)
- [Final holdout results](holdout_results.json)
- [Frozen engine/validator/sample hashes](frozen_engine.json)
- [Known-case results](diagnostic_results.json)
- [Source survey and raw-data collection](../data_collection/README.md)

Local final exports: `college_basketball/data/possession/holdout/036a839db57c/games.parquet` and `possessions.parquet`. There are **42,179** reconstructed possession rows, **9,477** belonging to accepted games. Raw and derived bulk data stay Git-ignored and separate from golf.
