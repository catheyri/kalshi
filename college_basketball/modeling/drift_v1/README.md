# Stable season pace plus gradual team drift

This experiment tests the proposed stable-team-plus-small-adjustment model. Read [the findings](findings.md) and [the chronological results](report.md). Original v0 inputs, source files, results and model remain unchanged.

The selected monthly drift standard deviation is one possession, with shrinkage 5 and 50% carryover. Follow-up 2026 MAE is **3.131**, compared with **3.166** for flat weights and **3.127** for 30-day decay. The difference from the decay model is inconclusive under the paired week-block comparison.

## Statistical model

For teams `i` and `j` at time `t`:

```text
pace = league_baseline + stable[i] + stable[j]
       + calendar_and_rotation_features · coefficients
       + deviation[i,t] + deviation[j,t] + noise

deviation[i,t+Δ] = deviation[i,t] + innovation
innovation ~ Normal(0, monthly_drift_std² × Δdays / 30)
deviation[i, November 1] = 0
```

Stable team effects, league baseline and context coefficients are constant latent parameters for a season. They have the same prior means as v0 and prior variances `observation_std² / ridge_penalty`. Their posterior estimates update with evidence, but their process variance is zero. Only team deviations get random-walk innovations. There is no exponential forgetting of any observation.

A monthly drift standard deviation of 0.5 means an unobserved 30-day change in one team's pace contribution has prior standard deviation 0.5 possessions. Both teams contribute to a matchup, so two independent changes have combined standard deviation approximately 0.71. It neither forces observed ratings to move nor specifies a half-life. The split between stable effect and deviation is regularized by the priors; it is not a causal identification of coach or player effects.

Observation variance is `16 / reliability_weight`, with zero-weight games excluded. The fixed noise standard deviation of 4 is close to v0's development-season residual RMSE. Prior-season fits use the same flat v0 construction, with carryover applied to stable team means; deviations reset each season. **Setting drift to zero exactly reproduces the flat weighted ridge model.**

The implementation is a joint full-covariance Gaussian/Kalman filter. Stable and dynamic effects are learned together; the second component is not fitted independently to residuals that have already been reused elsewhere. Games on the same observation date update as a batch. Historical observations are assimilated in event time only after the two-UTC-date availability lag clears. Forecasts project forward from the last eligible observation; gaps increase uncertainty without mechanically changing the expected pace.

## Evaluation

The existing 2024 history and 2025 tuning period are retained. Grid: monthly drift SD 0/.25/.5/1/2, team shrinkage 1/5/15/40 and carryover 0/.5/1, across calendar/rotation variants and strict/combined training lanes: 240 configurations. Both lanes are evaluated unweighted on the same strict labels.

For each lane/variant, choose the best zero-drift and positive-drift configurations on validation MAE. Retain zero drift unless the paired week-block validation interval favors the positive-drift candidate. Select the lowest validation MAE across those four recommendations. Lock all eight finalists and the selection before the comparison replay. The original flat and 30-day models are fixed references, and their saved metrics must reproduce numerically.

**2026 is a follow-up comparison, not a fresh holdout.** Its earlier results helped motivate this model. We do not change the configuration after inspecting this replay or replace the original artifact based on it. A new reserved period is needed to confirm a subsequent selection.

## Commands

From the repository root, using the existing basketball environment:

```bash
college_basketball/.venv/bin/python -m unittest discover -s college_basketball/modeling -p 'test_*.py' -v
college_basketball/.venv/bin/python college_basketball/modeling/drift_v1/run_experiment.py --stage tune
college_basketball/.venv/bin/python college_basketball/modeling/drift_v1/run_experiment.py --stage compare
college_basketball/.venv/bin/python college_basketball/modeling/drift_v1/write_report.py
```

The runner checks v0 source/input hashes, freezes new code and configuration, and refuses changed or overwritten runs. Use `--output` and `--data` to isolate a new run. The report renderer uses the canonical output paths. No new dependencies or raw-data rebuild are needed.

Results are in `modeling/results/pace_drift_v1/`. Large per-game predictions and per-date state traces are in ignored `data/modeling/pace_drift_v1/`. The exported model contains stable, drift and total effects; it is compatible with the original prediction CLI:

```bash
college_basketball/.venv/bin/python college_basketball/modeling/predict_pace.py \
  --model college_basketball/modeling/results/pace_drift_v1/model.json \
  --home-id 150 --away-id 153 \
  --context '{"conference":1,"season_progress":1,"neutral":0,"strength_mismatch":0,"rotation_change":0,"rotation_missing":1}'
```

Those context values are illustrative. This artifact is an end-of-2026-season historical fit, not a current-season forecast. Conditional parameter standard deviations are model-based diagnostics, not validated prediction intervals.

## Verification

Tests independently compare the filter with a batch Gaussian posterior, verify exact flat-ridge equivalence at zero drift across contexts/training lanes, enforce delayed/same-day/future information limits, check order invariance, exclude missing targets, and confirm that an unobserved gap changes uncertainty without moving the mean. A synthetic persistent change checks that the dynamic component can respond when warranted.
