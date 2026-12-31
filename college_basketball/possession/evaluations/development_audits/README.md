# Development audit provenance

These artifacts concern previously inspected games. They are not fresh-holdout evaluations and must not be reported as the final coverage estimate.

`calibrate_current_ledgers.py` compares per-period counts from complete event graphs with independently accumulated attempt and endpoint ledgers on the 1,671 previously inspected games. Run it from the repository root:

```sh
college_basketball/.venv/bin/python college_basketball/possession/evaluations/development_audits/calibrate_current_ledgers.py
```

The script records the engine, validator, selection, bulk-input manifest and reference-cache inventory hashes before and after execution. A changed bundle invalidates that run. It does not apply preparation or external score/core/rebound eligibility gates, and it does not use the independent event-alignment fallback. Agreement is a consistency check between count proofs, not independent video ground truth or a game acceptance rate.

The current result is `possession/current_ledger_calibration.json`. Earlier snapshots here preserve the prior engine hashes. The historical v2-action calibration is indexed by `possession/count_ledger_calibration.json`; its full 14.6 MB evidence is retained in the ignored `data/possession/audits/` archive with SHA-256 verification.

`possession/count_certificate_review.json` documents a seeded manual review of 15 accepted development cases, including failed-order neighborhoods, explicit corrections and period boundaries. It flags feeds with unexplained control gaps. This is not a whole-game manual possession count. Earlier versions of that review remain here so the corrected final-boundary counterexample and subsequent withdrawals are auditable.

All count-only game proofs require the external statistical gates in `validate.py`. Their diagnostic possession rows do not establish exact boundaries or support possession-level timing features. Fresh evaluation remains governed separately by `selection_v3.json`, the immutable source inventories and `evaluate_v3.py --freeze`.
