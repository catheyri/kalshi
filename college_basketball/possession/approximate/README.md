# Approximate possession counts for pace

This optional lane keeps games with small unresolved control sequences as noisy pace measurements. The frozen v3.2 strict labels, validation gates and reports are unchanged. `strict`, `estimated` and `unavailable` are separate output tiers; estimated coverage is not strict reconstruction accuracy.

## Reconstruction

`preparation.py` reuses the pinned source normalization, foul/FT grouping and successful clock-window repairs. `solver.py` enumerates consistent event orders. If no incoming state can consume a clock bucket, it considers explicit local assumptions: resetting control to a compatible state or quarantining an inconsistent non-scoring boundary annotation. All observed scoring attempts, results and statistics remain in the production source; a latent control transfer does not create a statistical turnover or rebound.

For unresolved FT administration, the solver considers ordinary, neutral and retained-ball interpretations using the actual attempts. Within its local search policy, it chooses the minimum number of control assumptions and averages distinct tied count vectors. This average is a modeling estimate, not a posterior expected value learned from outcomes. Fractional estimated possession counts are intentional.

The search permits up to two control assumptions within a stoppage and four per game. It preserves local alternatives within one edit of the cheapest continuation, then reports the minimum-edit period count support. Search limits produce an unavailable result; paths are never silently truncated to make a count appear certain. The candidate range is conditional on this local search policy and is **not a mathematical bound on missing source events**.

The export partitions all source events into fragments, quarantining uncertainty from the preceding control anchor through the next clear control anchor. Consistent fragments retain their event IDs and points. They are not certified possession boundaries or durations: all detailed possession/duration-feature eligibility remains false. Game-level and regulation pace are the supported training targets.

## Labels and uncertainty

`pipeline.py` preserves every strict label exactly. An estimated label additionally requires matching source/box scoring and core FGA/FGM/3PA/3PM/FTA/FTM/TO statistics, a candidate pace span of at most four possessions per 40 minutes, and no more than 25% of event rows quarantined. Missing/unknown structural data and unsupported failure types remain unavailable. An estimate is withheld if every available external count/box estimate differs by more than five possessions per 40 minutes. External estimates never select the count or repair path.

An empirical padding floor is estimated on calibration games with synthetic defects and applied to candidate count support. The output explicitly marks this as an uncertainty allowance, **not a calibrated real-world probability interval**. Additional padding covers multiple control assumptions, FT-role uncertainty and control-stat conflicts.

Strict labels have reliability weight 1. Estimated labels have smaller heuristic weights based on repair count, FT uncertainty, source conflicts and interval width. These weights are transparent defaults, not learned accuracy probabilities or an inverse-selection correction. Train both strict-only and strict-plus-estimated variants and compare predictive results on common cohorts. Pace and points-per-possession derived from the same uncertain denominator must not be treated as independent errors.

## Reproduce

From the repository root, with the basketball virtual environment and verified source archive present:

```bash
college_basketball/.venv/bin/python -m unittest discover -s college_basketball/possession -p 'test_*.py' -q
college_basketball/.venv/bin/python college_basketball/possession/approximate/evaluate.py --synthetic-games 240 --output college_basketball/data/possession/approximate/reproduction
college_basketball/.venv/bin/python college_basketball/possession/approximate/evaluations/audit.py college_basketball/data/possession/approximate/reproduction
```

The evaluator refuses to overwrite an existing run manifest. It verifies the strict engine, benchmark and source hashes, records configuration and random selection before evaluating, and checks the implementation/input hashes again at completion. Reproduction repeats an inspected test; it does not create another fresh accuracy claim.

## Outputs

`data/possession/approximate/v2/` contains:

- `game_labels.parquet` / `.json`: all 1,000 game IDs, strict eligibility and blockers, label tier, total-game pace per 40 minutes, regulation pace, team and period counts, uncertainty allowance, and reliability weight. Unavailable labels remain null with weight zero.
- `event_fragments.parquet` / `.json`: event IDs, period/time span, team points and local control consistency for reconstructed non-strict games. These are event fragments, not possession rows. Fragments of games that still fail the approximate gate are marked accordingly.
- `games/<id>.json`: repair assumptions, candidate period counts, original preparation problems, source corrections and conserved points.
- `run_manifest.json`, `corruption_results.json`, `summary.json`, `export_audit.json`: provenance, error experiment, coverage and export checks.

The data remains wholly within `college_basketball/`; no golf code or data is used.

## Validation scope

The coverage benchmark is the existing, already inspected 1,000-game v3.2 sample, not a new strict holdout. The error experiment selects 80 calibration and 160 test games with seed 20270107, excluding 270 games used in earlier action-level pilots. Games never overlap across calibration/test. The selection is written before outcomes.

The final experiment modifies raw NCAA events and their matching raw ESPN records, then reruns all preparation. Defects include one or three missing rebounds, a seven-second delayed rebound clock in both feeds, and missing foul-administration metadata while preserving FT attempts/results. No previously derived control constraints from deleted events are reused. Native sequence and remaining source clues are still available, as they are in production.

All selected games remain in the experiment, including any uncorrupted-method disagreements and failed reconstructions. Scoring must remain unchanged. Errors compare with frozen strict counts; those counts are references, not scorer/video ground truth. The tests cover these explicit corruption families, not every possible missing shot, long source outage or ambiguous penalty. Real excluded-game errors remain unknown without independent adjudication. See the [results report](report.md) and saved evaluation artifacts for counts and limitations.

## Using the labels in a model

Use `usable_for_pace` to select target rows and `reliability_weight` as an explicit optional sample weight. Keep `tier`, the interval, and original strict blockers for diagnostics and ablations; do not overwrite the strict target column. `regulation_pace` excludes overtime, while `pace_per_40` normalizes the full observed game to 40 minutes. Team-specific estimated counts are available in stable `home_possessions` / `away_possessions` columns.

These 1,000-game files are validation exports, not the complete schedule training corpus. The `label_game(raw_ncaa_rows, raw_espn_rows, strict_artifact, uncertainty_floor=...)` API applies the same policy to other validated game inputs. A later full-schedule dataset build should preserve unavailable games and use an explicit as-of split; this change does not fit or evaluate a predictive pace model.
