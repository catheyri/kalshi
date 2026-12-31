# 6. Half-specific pace and possession timing — completed with a data-gated duration subquestion

Keep the whole-game model for pregame pace. Half-level counts support useful descriptive and retrospective halftime work now. Offensive/defensive possession-duration models require a new certificate before their targets can be admitted.

## Executed half-count experiments

We fit separate first- and second-half filters with the same lagged pregame features, prior precision 5, carryover 50%, baseline 35 possessions and observation SD 3. Monthly drift SD candidates were 0, 0.5 and 1 possession per half. Selection for full-game prediction minimizes 2025 MAE of their sum and includes the original whole-game model.

| Model | 2025 full-game MAE | 2026 full-game MAE | 2026 first-half MAE | 2026 second-half MAE |
|---|---:|---:|---:|---:|
| Whole-game baseline, split equally | **3.12831** | 3.13142 | 1.9008 | 2.1635 |
| Separate halves, no drift | 3.15328 | 3.16614 | 1.8862 | 2.2002 |
| Separate halves, monthly SD 0.5 | 3.13229 | 3.14125 | 1.8744 | 2.1971 |
| Separate halves, monthly SD 1 | 3.13468 | 3.13142 | 1.8760 | 2.2091 |

The unchanged whole-game predictor wins selection. An equal split overpredicts the first half by 0.403 and underpredicts the second by 0.370 possessions in 2026. Separate-half models largely remove those mean biases but add estimation noise; reduced bias alone does not imply lower error.

For the distinct halftime question, the half-SD-0.5 model wins the predeclared 2025 average-half-MAE criterion among separate-half candidates. A weekly ridge correction then predicts second-half residuals from observed first-half pace surprise, absolute halftime margin, a close-game indicator and an intercept. It uses earlier games only for fitting.

| Second-half forecast | 2025 MAE | 2026 MAE |
|---|---:|---:|
| Pregame separate-half prediction | 2.1602 | 2.1971 |
| Retrospective halftime-conditioned prediction | **2.0969** | **2.1475** |

This is a **retrospective halftime pilot**. The first-half count and score must already be known; archived final reconstructions do not prove when those labels were available live. It is neither a pregame feature nor a deployable live model.

## Timing feasibility audit

Across all 18,835 completed games, `duration_eligible = false` and `state_eligible = false` for every game. Ordering classifications are: 16,639 count-invariant; 292 count-certified; 1,888 unresolved; 14 missing; and only two marked unique. Of the two unique-order games, one is strict with boundary eligibility and 157 reconstructed possessions; the other is unavailable, with zero reconstructed possessions and unsupported events. A unique-order flag by itself is insufficient.

We inspected 29 archived reconstruction artifacts, selecting the first three IDs per ordering/tier stratum and both unique-order games. Hashes, issue counts and available possession fields are preserved in [timing_audit.json](../results/research_cycle_v1/06_halves_v2/timing_audit.json). This was a structural certificate audit, **not manual video adjudication**. A field named `duration_seconds` is not evidence that its values are validated. The [dataset contract](../../dataset/README.md) explicitly separates approved counts from timing/ownership and lineup eligibility.

## Required next certificate

1. Define elapsed live-clock possession length, ownership, period-end censoring, offensive rebounds, free throws, retained-possession fouls and zero-clock changes. Do not silently mix wall time, shot-clock time and game-clock time.
2. For each accepted duration, prove offense identity and start/end clocks are invariant across admissible event orders; where they are not, retain bounds/censoring or exclude the label. Unique ordering of every same-clock event is not necessary if the target itself is invariant.
3. Enforce nonnegative durations, period boundary limits, ownership alternation rules with documented exceptions, and game-clock conservation. Reconcile possession counts to the already frozen count release.
4. Review a blinded stratified sample of source timelines, including same-clock sequences, missing clocks, special fouls, period endings and disagreements. Version corrections and independent adjudication; report failures and full-denominator coverage.
5. Certify lineup attachment separately, including before/after substitution policy and identity ambiguity. For live use, rebuild an as-of layer that cannot use later observations to resolve earlier ambiguity.
6. Only then fit crossed offense/defense duration effects, evaluate by period/score/time remaining, and compare count-based forecasts on common games. Retain excluded-game diagnostics to avoid a clean-game selection bias.

## Disposition and records

No offensive/defensive duration model was fitted because its target gate fails; this is an explicit feasibility result, not a successful duration experiment. Advance a verified halftime feed and timing certification as the main data follow-ups. Keep the current full-game predictor.

Runner: [study06_timing.py](study06_timing.py); authoritative artifacts: [06_halves_v2](../results/research_cycle_v1/06_halves_v2/). The initial run retained the same validation-only halftime choice but wrote that choice after comparison execution. We preserved it, moved both selection records ahead of the replay and reran unchanged candidates. The amended run produces the same selections and numerical results; the audit correction is procedural, not a new search.
