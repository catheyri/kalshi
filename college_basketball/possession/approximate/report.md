# Estimated pace labels: completed validation

**993/1,000 games now have usable game-level pace labels: 885 unchanged strict labels plus 108 explicitly estimated labels.** Seven games remain unavailable. This is 99.3% usable-label coverage on the existing, already inspected benchmark—not 99.3% verified reconstruction accuracy or a new untouched strict holdout.

| Cohort | Strict | Added estimates | Usable |
| --- | ---: | ---: | ---: |
| All games | 885/1,000 | 108 | 993/1,000 (99.3%) |
| Technical/flagrant | 263/313 | 47 | 310/313 (99.04%) |
| Other games | 622/687 | 61 | 683/687 (99.42%) |

The special-foul exclusion gap falls from 6.51 to 0.38 percentage points. This improves representation but does not prove that measurement error is unbiased across those groups.

## How much was guessed?

Of the 108 added estimates, 24 require no control-state repair but have unresolved count or metadata uncertainty; 55 require one repair, 17 require two, eight require three, and four require four. Tied minimum-assumption counts are averaged. Every assumption and candidate count is exported; source scoring and statistics are retained.

The median quarantined share is 10.1% of raw event rows. This includes administration and conservative clock windows, not just the triggering event. The rest remains available as locally consistent event fragments. These fragments are not certified possession boundaries or timing labels.

Estimated-label reliability weights range from 0.045 to 0.5, with a median of 0.333. Strict labels retain weight 1. Weights are heuristic; the model should be compared with and without these observations on common evaluation cohorts.

The seven remaining exclusions are four core box-stat conflicts, two games with uncertainty that is too broad or insufficiently localized, and one exceeding the supported local repair budget. They remain present in the exported denominator with null targets and weight zero. The [per-game review](evaluations/estimated_game_review.json) lists all 108 estimates and seven exclusions.

## Error experiment

We preselected 80 calibration games and 160 separate test games, excluding 270 games inspected during development pilots. Four defects were applied separately to each game: one missing rebound, three missing rebounds, a delayed rebound clock, and missing foul-administration metadata. Raw NCAA and matching ESPN facts were modified, then all grouping and control evidence was rebuilt. No derived control clue from a deleted event was reused. Scoring was preserved.

| Raw-feed stress cohort | Cases attempted | Counts recovered | Pace MAE | Signed bias | RMSE | Worst absolute error |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Calibration, 80 games | 320 | 319 | 0.059 | +0.045 | 0.236 | 2.0 |
| Test, 160 games | 640 | 637 | 0.024 | +0.018 | 0.131 | 1.0 |

Errors are possessions per 40 minutes, relative to frozen strict counts, and calculated among recovered cases. The three test failures all involve three missing rebounds and remain explicit failures. Four perturbations of one game are correlated; 640 cases are not 640 independent games.

The uncorrupted approximate solver matched the strict counts in 238/240 games; two differed by 1.0 pace possession. Both remain in the corruption results. Production preserves all strict labels exactly rather than replacing them with approximate output.

A one-possession padding floor, chosen on calibration games, plus repair-specific padding covered the reference count in all recovered test cases. This is a **synthetic stress result**, not a calibrated real-world confidence guarantee. Frozen strict counts are references, not video ground truth. These experiments do not cover every long source outage, missing shot, wrong team identity or compound penalty failure. Actual error in the 108 recovered real games still needs independent scorer/video adjudication or downstream sensitivity testing. The deliberately weaker prepared-action pilot is [preserved separately](evaluations/prepared_action_pilot_summary.json).

## Verification and outputs

All **549 possession tests pass**, including 16 new approximation/raw-corruption tests. Export QA found zero violations. All 1,000 strict eligibility/pace values are unchanged. Across the 110 reconstructed non-strict games, including two still withheld by the approximate gate, all **53,966 events and 16,254 points** are allocated exactly once. JSON/Parquet label values, team/period sums, regulation labels and overtime normalization match; frozen engine, benchmark and raw source hashes verify.

The model-ready [game-label Parquet](../../data/possession/approximate/v2/game_labels.parquet) contains total-game pace, regulation pace, team/period counts, original strict flags, estimate tier, uncertainty allowance and reliability weight. [Event fragments](../../data/possession/approximate/v2/event_fragments.parquet) preserve consistent/uncertain stretches without promoting duration features. Full case evidence is under `college_basketball/data/possession/approximate/v2/games/`.

Saved evidence: [run manifest](evaluations/run_manifest.json), [coverage](evaluations/summary.json), [all corruption cases](evaluations/corruption_results.json), [export audit](evaluations/export_audit.json). The [README](README.md) describes the algorithm, gates, API and reproduction commands. This implements the estimated-label lane; no predictive pace model was trained.
