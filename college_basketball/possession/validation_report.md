# Frozen v3.2 validation

**885/1,000 fresh games passed (88.5%).** This remains below the original above-90% target. Development stopped at the user's subsequent five-minute limit. Previous frozen fresh results remain 87.4% and 87.2%; all failures and denominators are preserved.

Technical/flagrant coverage is **263/313 (84.03%)**, versus **622/687 (90.54%)** otherwise: a 6.51 percentage-point selection gap. Coverage measures automatic eligibility under the validation contract, not independently measured count accuracy. No pace model has been trained.

Scoring matches boxes and schedules in all 1,000 games. Core box statistics match in 996; every accepted game passes those gates. Export QA conserves all 147,147 points across 482,215 raw events and 139,063 possession rows, with zero export/gating violations. Approved games comprise 872 complete graphs and 13 conditional count certificates. There are 463 approvals with uncertain event clocks; detailed possession features remain unapproved. Fourteen total games have count-certified artifacts, including one excluded game; their possession rows stay diagnostic.

The new version enumerates complete penalty assignments, handles supported award-time/replacement-shooter cases and defensive lane violations, and corrects delayed rebound intervals using exact native source identities and sequence evidence. It also withdraws unsupported arithmetic proofs for omitted ordinary-award phases and duplicate miss resolution. Recorded attempts, results, rebounds, turnovers and points remain intact. Numerical thresholds are unchanged from v3.1. The earlier v3 provider-count gate changed, so gains over the old 60.6% result are not solely parser improvements.

All **533 possession tests plus 15 research/download tests pass**. Frozen engine/input hashes were verified before and after fresh evaluation. The full 3,671-game development rerun was intentionally interrupted to prioritize this completed fresh validation within the time limit: no full v3.2 development coverage, broad regression pass or new calibration is claimed. Fresh conditional certificates have not all received independent manual source review.

There are 115 exclusions. Reaching 98% on this sample requires **95 more recoveries**. A reasonable next work plan is roughly 3–7 engineering days for remaining compound awards and source-supported event ordering, followed by 1–2 weeks for a reusable official-school/scorer reconciliation pipeline and another frozen validation. Difficult localized reviews may take 20–60 minutes when useful records/video exist. These are effort estimates, not promised recoveries; genuine source contradictions may prevent automatic 98% coverage. The residual selection gap must remain visible in any exploratory pace modeling.

[Contract](methodology_v3_2.md), [freeze](freeze_v3_2.json), [selection](selection_v3_2.json), [fresh results](v3_2_holdout_results.json), [residual blockers](holdout_exclusion_review_v3_2.json), [export QA](evaluations/holdout_export_audit_v3_2.json), [prior certificate audit](evaluations/holdout_certificate_audit_v3_1.json), [penalty audit](evaluations/holdout_penalty_path98_v3_1.json), [native interval review](evaluations/native_rebound_interval_extension_review_v3_2.json), [interrupted development run](evaluations/development_audits/v3_2_known_interrupted.json).

Engine SHA: `65ea6fbf63dfc17a71eebdbe964e2e43bf7e7ffd92882939516b9c590a5ba481`. Local artifacts and Parquet exports are under `college_basketball/data/possession/v3_2/holdout/65ea6fbf63df/`.

300 was an earlier validation sample. The archive contains 102,693 NCAA PBP games, including 18,833 from completed seasons 2024–2026. Basketball remains isolated from golf.
