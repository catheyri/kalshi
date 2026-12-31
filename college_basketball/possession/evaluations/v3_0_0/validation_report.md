# Version 3.0.0: failed fresh validation

Version 3 reached **1,505/1,671 (90.07%)** on previously inspected games, then accepted **874/1,000 (87.4%)** on its untouched sample. The fresh result missed the requested coverage target. It remains part of the evaluation history; these games subsequently became development data for version 3.1.

The exact implementation is preserved at Git commit `effd0fe`. Its [freeze](../../freeze_v3.json), [selection](../../selection_v3.json), [reference manifest](../../reference_inputs_v3_1.json), [methodology](../../methodology_v3.md), [known results](../../v3_known_results.json), [fresh results](../../v3_holdout_results.json), and [exclusion review](../../holdout_exclusion_review_v3.json) remain unchanged. Despite its filename, `reference_inputs_v3_1.json` is the version 1 reference-input revision used by frozen engine v3, not the engine v3.1 evaluation manifest.

| Fresh check | Result |
|---|---:|
| Pace eligibility | 874 / 1,000 (87.4%) |
| Technical/flagrant games | 257 / 321 (80.1%) |
| Other games | 617 / 679 (90.9%) |
| Season ending 2024 | 280 / 333 (84.1%) |
| Season ending 2025 | 296 / 333 (88.9%) |
| Season ending 2026 | 298 / 334 (89.2%) |
| Overtime | 49 / 55 (89.1%) |
| Event-to-allocated scoring conservation | 1,000 / 1,000 |
| Scoring matches box and schedule | 999 / 999 assessed; one missing reference |
| Core box statistics match | 997 / 1,000 |
| Core statistics match the original archived boxes | 990 / 1,000 |
| Independently checked newer box-reference corrections | 8 games |
| Accepted complete event graphs | 849 |
| Accepted conditional count certificates | 25 |
| Accepted games with clock uncertainty | 166 |
| Approved detailed possession features | 0 |

The 126 exclusions were mechanically grouped into 82 unresolved event-order/control cases, 34 FT/penalty cases, five count ambiguities, three observed statistic conflicts, one missing-reference case and one reference-count-only disagreement. These groups did not establish which control failures were source defects versus reconstruction gaps.

The fresh export retained all 1,000 games and 139,871 representative or diagnostic possession rows. Excluded games had null approved pace; count-certificate paths remained diagnostic; no detailed possession features were approved. Full local artifacts remain under `college_basketball/data/possession/v3/holdout/75c3abc28d20/`.

Version 3 changed the earlier provider-disagreement gate: agreement within two possessions per 40 with at least one complete provider was sufficient; another provider's disagreement became a warning. A complete event graph could also override reference-estimate disagreements when an independently calculated ledger agreed exactly and raw live rebounds reconciled. Thus improvement over v2 cannot all be attributed to event-parser fixes. See the methodology for the complete conditions.

Later v3.1 development discovered unsupported local count proofs in some previously accepted games. The original v3 results are historical observations under the frozen v3 contract, not endorsements of every count under the stronger v3.1 checks. Source conflicts and new ambiguities are retained as exclusions in the later comparison.
