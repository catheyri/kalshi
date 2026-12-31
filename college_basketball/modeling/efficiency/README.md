# College basketball efficiency

This implements the efficiency portion discussed in **Research Basketball Betting Models**: compare additive and multiplicative opponent adjustments, estimate offense and defense jointly, and use shrinkage and chronological forecasts. It lives separately from the pace experiment and has no golf dependencies.

The [home-margin bias investigation](bias_v1/report.md) traces the venue/shrinkage problem and tests a structural candidate on a fresh 2027-season period. The candidate improves same-conference home forecasts but fails the aggregate promotion rule; v0 remains the default.

The [conference-only follow-up](conference_v2/report.md) preserves v0 outside nonneutral same-conference matchups. Its fresh pilot is too small for promotion; the fixed six-week confirmation remains pending.

## Targets and coverage

The target is each team's **regulation points per own regulation possession**. `dataset/v1` supplies canonical team IDs, reconciled period scores, and reconstructed period possession counts. First and second halves are summed separately for each team; overtime scoring and possessions are excluded from the target, while the regulation portions of overtime games remain usable. The ingestion adapter checks identities, duplicate keys, score reconciliation, source hashes, and that the two exposures reproduce the certified regulation pace.

All 18,835 schedule records remain in the derived data with eligibility reasons. The model population comprises 17,242 games with both season-specific conference affiliations present, a proxy for Division I membership rather than an independently audited census. Of those, **16,986 (98.52%)** have usable efficiency labels: 15,239 strict and 1,747 estimated. The only additional exclusion beyond pace eligibility is one game with nonreconciling period scores. Missing lineup stretches do not affect eligibility: **1,567 usable games have no reliable joint lineup stretch**. The 979 usable overtime games contribute regulation observations.

The combined training lane uses the existing heuristic possession reliability weights; strict-only training is a challenger. Both are evaluated on the same strict-label population, with estimated-label results reported separately. Strict labels are certified counts, not infallible ground truth; estimated weights are not calibrated probabilities.

## Models

For team A against B, the additive model is:

```text
PPP_A = baseline + offense_A + defense_B + venue/context effects
```

It minimizes half the weighted squared PPP error, using weight `reliability × recency × possessions / 70`, plus quadratic penalties centered on preseason priors. Offense and defense are separate parameters; positive defense means allowing more scoring. Positive penalties identify all parameters without arbitrary unpenalized reference teams.

The log-link model is:

```text
E[points_A | possessions_A] = possessions_A × exp(baseline + offense_A + defense_B + context)
```

It minimizes a penalized Poisson mean objective divided by 70. Actual possessions enter as exposure during fitting, not a pregame feature. Its score variance is **not assumed Poisson**. The objective is used to estimate a positive mean; predictive residual dispersion is measured separately. A sparse Newton solver checks convergence and uses a line search. The additive prediction has a fixed 0.05 PPP positivity guard, and every activation is counted.

Both models include signed home venue (zero at neutral sites), a neutral-site indicator, equal conference IDs, and clipped days since November 1 / 120. These are predictive adjustments, not causal estimates. They do not use final margins, current-game minutes, actual possession counts, injuries learned later, or market outcomes as pregame features.

Preseason team priors are a selected fraction of the previous season's flat-weight fit. League and context priors carry forward separately. The grid compares flat, 60-day, and 120-day recency weighting, shrinkage 2/8/24, and team carryover 0/50%. This decay is an evidence-weighting baseline, **not** the stable-plus-drift pace model being developed in the other thread.

## Chronology and selection

Season numbers denote ending years: 2024 is warmup, 2025 validation, 2026 comparison. Each UTC date can use only games dated at least two UTC days earlier; the entire intervening day is held back to protect games finishing after midnight. No result from the forecast date or immediately preceding UTC date is admitted. Cross-season fits only use the previous season.

The 72 configurations are compared on unweighted 2025 team-game MAE, in points per 100 possessions. One finalist per model family/training lane and an overall choice are locked before 2026 replay. Code, configuration, table, selection, and forecast hashes prevent silent changes between stages. The test stage refuses to overwrite results. Week-block paired bootstrap intervals preserve paired team observations and games within weeks, but do not correct for hyperparameter selection or every repeated-team dependence.

**2026 was already inspected for pace and dataset development.** This is a chronologically separated efficiency comparison with settings chosen on 2025; it is not an entirely untouched project-wide holdout. Subsequent model changes need a new period or explicit development labeling.

Baselines use strict historical labels and the same information cutoff: a league PPP average with a previous-season league prior, and raw offense/defense PPP with five-game shrinkage. The raw baseline adds team offense and opposing defense and subtracts league average; it has no opponent adjustment, venue correction, or team-specific previous-season prior. The comparison measures the full fitted model bundle, not the causal benefit of one feature.

## Running

From the repository root, using the basketball virtual environment:

```bash
college_basketball/.venv/bin/python -m unittest discover -s college_basketball/modeling/efficiency -p 'test_*.py' -v
college_basketball/.venv/bin/python college_basketball/modeling/efficiency/run.py --stage tune
college_basketball/.venv/bin/python college_basketball/modeling/efficiency/run.py --stage test
college_basketball/.venv/bin/python college_basketball/modeling/efficiency/combine_pace.py
```

Dependencies are pinned in `requirements.txt` (NumPy, SciPy and the basketball data-collection requirements). Frozen source tables live in `data/dataset/v1`. Large derived games and chronological forecasts live in ignored `data/modeling/efficiency_v0`; compact results and the season-end model live under `results/v0`. Choose **both** a new `--output` and `--artifacts` directory for a new run. Keep the default experiment immutable.

The predictor returns both teams' PPP and can accept the pace agent's **pregame forecast**:

```bash
college_basketball/.venv/bin/python college_basketball/modeling/efficiency/predict.py \
  --home-id 150 --away-id 153 --season-progress 1.3 --neutral \
  --forecast-possessions 68
```

This illustrates the interface using the historical season-end artifact. It is not a current-season pick or a prediction of any earlier game. For historical evaluation use the replay forecasts, never the end-of-season fit. Unknown teams receive zero offense/defense deviations and are reported explicitly.

`combine_pace.py` joins the **locked pace-v0 replay forecasts** by game, canonical home/away IDs and date. It never imports or modifies the ongoing pace implementation. Both sides receive the pace model's mean predicted possessions; their PPP forecasts produce regulation score means, totals and margins. The same pace forecast is used for efficiency baselines. Reconciled-score games can be evaluated even when possession labels are unavailable.

## Limits and next work

These are pregame team-level mean models. They do not yet identify the effects of specific players, lineup matchups, possession origin, clock, score state or fouls. Reliable lineup stretches are retained in the source dataset, but possession-aligned state/duration certification and historically available projected rotations remain separate work.

Pace times PPP is a plug-in approximation: the expected product also depends on covariance. Shared possession-count error can create apparent pace/PPP residual dependence. The integration reports that diagnostic and keeps all score outputs regulation-only. Calibrated joint score distributions, overtime, uncertainty in projected rotations, and timestamped market backtests are required before producing betting probabilities. No Poisson win probabilities or independent total/margin simulations are emitted.
