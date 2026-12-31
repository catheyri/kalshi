# Opponent-adjusted pace model

This page documents the original pace experiment. The [current model defaults](defaults/README.md) now use the richer combined pregame model and the repaired V2 live simulator. Use [the standard prediction entry point](defaults/predict.py) for those defaults; this experiment's code and results remain reproducible.

The first model predicts **regulation possessions per team**. Read [the findings and next experiment](pace_v0_findings.md) for interpretation and [the results report](pace_v0_report.md) for chronological validation, flat-versus-decay comparisons, calendar/rotation diagnostics, and limitations. The longer [model plan](pace_model_plan.md) covers later conditional scoring and live models.

The locked selection uses flat weights, shrinkage 5 and 50% prior-season carryover. It achieved 3.166 possessions MAE on 5,157 strict-label test games. A locked 30-day challenger achieved 3.127; its small test advantage is retained as evidence for the next experiment, without changing the original selection after testing.

The [stable-season-plus-drift experiment](drift_v1/README.md) adds a small time-varying team deviation while keeping calendar coefficients as constant season parameters. Its [follow-up results](drift_v1/report.md) use the same validated inputs and explicitly treat 2026 as an already-inspected comparison period. The original v0 code and artifacts remain intact.

The [completed seven-study research cycle](research_cycle_v1/README.md) investigates priors, calendar and opponent quality, matchup interactions, personnel, uncertainty, half-specific pace, and joint pace/PPP distributions. It identifies context and uncertainty challengers, documents the duration-data gate, and saves a prospective confirmation protocol without replacing the existing models.

The [joint uncertainty implementation](joint_uncertainty_v1/README.md) connects context-dependent pace variance and pregame rating uncertainty, subtracting historical rating uncertainty before adding the upcoming matchup's uncertainty. Its chronological comparison improves early-game coverage; the leading challenger uses efficiency-rating uncertainty, while the fully connected variant is retained explicitly. Existing prediction defaults remain unchanged.

## Model

For game `g` between teams `i` and `j`:

```text
expected regulation pace = baseline + team_effect[i] + team_effect[j] + context[g] · coefficients
weight[g, forecast_date] = label_reliability[g] × 2^(-age_in_days / half_life)
```

Flat weights replace the decay factor with one. Weighted ridge regression fits both teams' effects simultaneously, so a team's observed fast schedule is not automatically attributed to its own pace. The objective is weighted squared prediction error plus penalties around prior coefficients. Team effects use penalty λ; the baseline and context coefficients use fixed penalties of 20. All coefficients have proper priors, which identify the additive parameterization; team effects are **not** explicitly constrained to sum to zero.

The season-start team prior is `carryover × previous_season_team_effect`. Prior-season fits always use flat weights with the same shrinkage and carryover settings, isolating within-season decay from prior construction. The baseline and context coefficients carry forward separately without multiplying by team carryover. With no previous season, the baseline prior is 70, team/context priors are zero. A team's estimate moves toward its prior when it has few effective observations; λ is approximately a prior-game count when other coefficients are held fixed. Decay also reduces effective sample size, so half-life and shrinkage are tuned jointly.

The implementation uses daily sufficient-statistic updates and a Cholesky solve. Every game on a UTC date uses only games with start dates at least two UTC dates earlier. The full intervening day protects against overnight games whose final results were not available at midnight. This conservative policy also applies to player features and benchmark forecasts; it can omit some recent information that a timestamped production feed would already have. Dates, season definitions, grid, population, selection policy and quality weights are fixed in [the experiment configuration](configs/pace_v0.json).

## Experiment

- Season ending 2024 supplies history, 2025 tunes, and 2026 evaluates locked finalists with sequential rating updates.
- Grid: flat/14/30/60/120-day weights × shrinkage 1/5/15/40 × carryover 0/.5/1.
- Three variants: team-only; calendar/conference/venue/mismatch; the same plus lagged rotation change and missingness.
- Two training lanes: strict labels; strict plus existing lower-weight estimates. Both are scored on the same unweighted strict-label population.
- Flat is preferred within each variant/lane unless the best decayed alternative has a negative upper endpoint for its paired validation MAE difference. The lowest validation MAE among the six recommendations selects the model. Twelve finalists are locked before testing.

The primary model population requires both teams' season-specific ESPN conference IDs. The complete schedule remains in the dataset denominator. Overtime is removed using period counts rather than scaling the whole game to 40 minutes. Current-game lineups, minutes, scores and final margins never enter pregame features. Retrospective player boxes provide prior minute-share changes; they are not an injury feed or a model of individual players' causal pace effects.

## Run

Run from the repository root using the basketball environment. All raw inputs must already be downloaded and verified, including the frozen v3.2 possession artifacts and player-box manifest.

```bash
college_basketball/.venv/bin/python -m pip install -r college_basketball/modeling/requirements.txt
college_basketball/.venv/bin/python college_basketball/modeling/build_game_dataset.py --workers 6
college_basketball/.venv/bin/python college_basketball/modeling/audit_dataset.py
college_basketball/.venv/bin/python -m unittest discover -s college_basketball/modeling -p 'test_pace.py' -v
college_basketball/.venv/bin/python college_basketball/modeling/run_pace_experiment.py --stage tune
college_basketball/.venv/bin/python college_basketball/modeling/run_pace_experiment.py --stage test
college_basketball/.venv/bin/python college_basketball/modeling/write_report.py
```

The full validator run takes several minutes and is resumable. It creates an indexed source cache and per-game labels under ignored `data/modeling/pace_v0/`. A smoke run with `--limit` cannot be used for fitting. The builder refuses changed source contracts, and the experiment refuses changed code, configuration or features between tuning and testing. Completed runs are not silently overwritten; use `--output` for a new experiment. The audit and report renderer use the canonical `pace_v0` paths.

Small manifests, hyperparameter scores, locked selections, aggregate diagnostics and the exported model are saved under `results/pace_v0/`. Large labels, features and per-game predictions remain under ignored `data/modeling/pace_v0/`. The saved configuration and code hashes make the run reviewable; data access and the archived manifests are required to rebuild it.

## Predict

`predict_pace.py` reads the exported historical model. Its timestamp is **end of season 2026**, not a current-season or live forecast. Pass the ESPN team IDs and every context feature required by that artifact. An unknown team gets zero team effect and is flagged. Exchanging the teams leaves the prediction unchanged.

```bash
college_basketball/.venv/bin/python college_basketball/modeling/predict_pace.py \
  --home-id 150 --away-id 153 \
  --context '{"conference":1,"season_progress":1,"neutral":0,"strength_mismatch":0,"rotation_change":0,"rotation_missing":1}'
```

The context above is an illustrative input, not measured matchup data. Extra context fields are ignored; required missing fields raise an error. Output is an expected regulation possession count, not a full predictive distribution or betting recommendation.

## Verification and next extensions

Tests cover synthetic recovery under an imbalanced schedule, shrinkage, carryover, new teams, decay, exclusion of estimated/missing targets, batch-versus-online equivalence, same-day/future leakage, lagged player features, and prediction symmetry. The data audit independently compares full-season labels with all 1,000 frozen holdout records and their strict/approximate labels.

Next experiments should isolate calendar/conference features, test directional player and coach priors, and repeat the locked comparison on additional seasons. Possession duration and live game-state extensions require their own validated labels. Preserve 2026 as the reported test for this implementation; any post-result changes need another evaluation period.
