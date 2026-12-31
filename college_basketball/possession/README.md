# Independent NCAA possession reconstruction

Frozen v3.2 accepted **885/1,000 fresh games (88.5%)**, below the original 90% target. Technical/flagrant coverage is 84.03%, versus 90.54% otherwise. Every approval reconciles scoring and core box statistics. Detailed possession features remain unapproved; the broad development rerun was interrupted at the user's time limit.

The optional [approximate-count lane](approximate/README.md) now retains **993/1,000 games** using 885 unchanged strict labels plus 108 estimates with uncertainty and lower training weights. See its [error and coverage report](approximate/report.md); estimated coverage is distinct from strict accuracy.

See the [validation report](validation_report.md), [methodology](methodology_v3_2.md), [fresh results](v3_2_holdout_results.json) and [remaining exclusions](holdout_exclusion_review_v3_2.json). Historical reports: [v3.1](evaluations/v3_1_0/validation_report.md), [v3.0](evaluations/v3_0_0/validation_report.md), [v2.0](evaluations/v2_0_0/validation_report.md).

Tests: `college_basketball/.venv/bin/python -m unittest discover -s college_basketball/possession -p 'test_*.py' -q`.

Frozen reproduction: `college_basketball/.venv/bin/python college_basketball/possession/evaluate_v3_2.py --cohort holdout`. Changed code requires a separately frozen new sample. The v3.2 sample is now inspected. Code, dependencies and data remain separate from golf.
