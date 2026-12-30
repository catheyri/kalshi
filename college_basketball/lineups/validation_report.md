# Lineup validation — frozen version 1

Evaluation date: December 29, 2026 (Pacific). Engine: `lineups-1.0.0`, SHA-256 `53be73c1938946e6b34c9e623e3ee635cd5b86b7234b0e7ce2fa7ba4d7a0a0fa`.

The untouched holdout retained **319,564 of 362,700 game-clock seconds (88.1%)** with both lineups uniquely identified and player-minute checks passing. The engine identified both lineups for **357,783 seconds (98.6%)** before minute validation. These are different claims: internal event consistency alone does not establish reliable player exposure.

## Sampling and independence

[selection_v1.json](selection_v1.json) fixes seed 20270108, 30 development games (10 per season) and 150 holdout games (50 per season), drawn from completed ESPN schedules for seasons ending 2024–2026. Populations are 6,243 / 6,292 / 6,300 games before prior-lineup-inspection exclusions. Selection did not require NCAA availability, complete lineups, player boxes or successful reconstruction. No failures were replaced; all selected game time remains in the denominator. All 150 holdout games had sufficient inputs to attempt both teams.

Eleven games previously inspected specifically for lineups were excluded. Some selected games may have appeared in earlier possession research; this is a fresh holdout for this lineup algorithm, not a claim that every game was previously unseen for all research. The code, selection and source bytes were frozen before holdout reconstruction. There was no reconstruction or tolerance tuning after reading holdout results.

Player boxes are separate measurements from reconstructed exposure, but can share original scorer errors with play-by-play. Box starters, identities and DNP flags are solving inputs; numerical minutes are held out from the solver. Consequently this is a minute-consistency validation, not a fully independent audit of all underlying scorer data or a video-ground-truth evaluation.

## Results

| Metric | Development | Holdout |
| --- | ---: | ---: |
| Games | 30 | 150 |
| Games with some reliable joint lineup time | 29 | 133 |
| Reliable joint playing-time coverage | 95.9% | 88.1% |
| Team-game minute checks compatible | 59 / 60 | 280 / 300 |
| Played player-games with fully identified exposure | 564 / 585 | 2,795 / 2,956 |
| Mean absolute difference from printed minutes | 16.1 sec | 17.4 sec |
| Median absolute difference | 14 sec | 16 sec |

Holdout split: **124 games fully retained, 9 partly retained, 17 with no eligible joint stretch**. Every game's reconstructed/provisional data remains exported. A team can retain its own eligible stretches when the opposing team fails minute validation.

| Holdout season | Games | Identified joint seconds | Eligible joint seconds | All game seconds | Eligible coverage |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2024 | 50 | 120,093 | 112,971 | 120,900 | 93.4% |
| 2025 | 50 | 119,974 | 103,277 | 120,300 | 85.8% |
| 2026 | 50 | 117,716 | 103,316 | 121,500 | 85.0% |

These are time-weighted rates in the balanced sample, not proven population rates or confidence intervals. The season differences and excluded stretches should be monitored when sampling model training data.

For the 2,795 fully identified holdout player-games with positive printed minutes, 2,770 (99.1%) differ by at most 60 seconds; 2,778 (99.4%) pass the frozen display-plus-clock allowance. The absolute discrepancy's 95th percentile is 39 seconds and maximum is 149 seconds. This error calculation includes failed teams and excludes zero-minute/DNP rows, avoiding a favorable denominator dominated by zeros.

The source usually reports whole minutes, with undocumented rounding direction. The frozen check uses ±60 seconds for integer displays, ±1 second for fractional displays, plus 2 seconds per identified player stint for endpoint quantization. During development, the latter admitted two 61-second discrepancies; it is an explicit conservative allowance, not proof that those discrepancies came from clocks. On holdout it admits eight additional fully identified player-games beyond the base display tolerance. The field `fully_identified_players_within_display_tolerance` in the frozen evaluator summary includes **both** allowances despite its abbreviated name; [evaluations/holdout_audit.json](evaluations/holdout_audit.json) reports them separately.

Ambiguous players have lower/upper exposure bounds. Compatibility means the boxed value, allowing its stated tolerance, intersects that interval. It does not make the interval exact or make all its lineup candidates eligible.

## Partial games are useful

Examples from the holdout:

- `401589451`: retain all 40 regulation minutes; the overtime lineup remains ambiguous.
- `401588679`: retain 2,271 of 2,400 seconds (37m 51s), leaving the uncertain 2m 09s flagged.
- `401700265`: retain 2,305 of 2,400 seconds (38m 25s).
- `401804890`: retain 2,700 of 3,000 seconds, preserving regulation and one overtime.

All nine partial-game IDs and exact retained durations are in the audit JSON. No arbitrary candidate was chosen to improve minute agreement. Tests explicitly verify that missing substitution partners can leave a local gap while later reliable stretches survive, and that future observations can resolve candidates where supported.

## Remaining discrepancies

Twenty team-games across 17 games have minute conflicts involving 31 players. Their stints remain provisional. The per-player bounds, reference minutes, allowances, unmapped identities and reconstruction issues are recorded in the audit's `conflict_teams` array.

- Some conflicts occur alongside explicit local resets. For example, Milwaukee–Green Bay (`401587642`) has a localized 11-second uncertainty but larger exposure disagreements for Angelo Stuart and Langston Wilson. The known gap alone cannot explain the boxed totals; accepting the rest without resolving the larger mismatch would overstate validation.
- Other event streams are internally consistent but differ modestly from boxed minutes. Georgia's Justin Abson (`401708342`) reconstructs to 267 seconds against a 180-second box value, beyond the 62-second allowance. Kansas State's Marcus Johnson (`401851285`) reconstructs to 237 against 300, just outside a 62-second allowance. These remain unresolved source/timing or reconstruction discrepancies, not automatically classified as bad box scores.
- Campbell–Mid-Atlantic Christian (`401828297`) has severe player-identity/reference disagreement and no identity-complete joint time. It needs source/roster reconciliation before lineup features can be trusted.

The next investigation would compare original player boxes/substitution logs for these exact cases, distinguish minute display conventions from omitted or mistimed substitutions, and localize any repairs before reclaiming stretches. Increasing a global tolerance merely to raise coverage would not resolve those cases. No extra source scraping or video review was performed for these remaining conflicts.

## Verification and artifacts

All 15 focused tests pass. They cover first-half starters, independent halftime/overtime inference, balanced and missing substitution partners, same-clock ordering, local period quarantine, minute/provider-lineup independence, missing references, duplicate identities, bounded state enumeration and cross-feed alias safeguards.

The independent export audit passed for both cohorts: frozen code and source digests; all selected IDs preserved; complete non-overlapping team and joint time partitions; five-player unique lineups; disjoint team rosters; per-player bounds recomputed from saved stints; five-player exposure conservation; eligible-stint flags; aggregate totals; and exact JSON/Parquet round trips.

The holdout exports contain 7,241 team stints, 5,334 joint intervals and 2,974 active/observed player rows (including unmatched or zero-minute cases). Detailed artifacts are in `college_basketball/data/lineups/v1/holdout/53be73c19389/`. Tracked summaries are [holdout_results.json](holdout_results.json), [development_results.json](development_results.json), and the [independent audit](evaluations/holdout_audit.json).

This validation supports retrospective lineup feature research with explicit quality filters. It does not certify every substitution timestamp, resolve within-clock event order, validate possession duration, or create live/as-of player features. No predictive model has been trained on these lineups yet.
