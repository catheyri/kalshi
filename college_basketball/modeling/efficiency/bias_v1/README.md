# Home-margin bias investigation

**The dominant identified cause is interaction between team-rating shrinkage, nonconference scheduling and the fitted home adjustment.** A structural fix sharply improved same-conference home forecasts in a fresh period, but slightly worsened other forecasts. **It did not meet the locked promotion rule; v0 remains the default.** See [results](report.md).

The old model's regularized team effects understated strong-host/weak-visitor gaps early in the season. Its jointly estimated home coefficient absorbed some of that missing team strength, then carried the inflated adjustment into more balanced conference schedules. Increasing the team penalty increases the fitted home coefficient on the same outcomes; reciprocal home-and-away games and nearly unpenalized team fits give much smaller venue estimates. This diagnoses a statistical modeling effect, not a causal estimate of crowd or travel effects.

## Evidence and candidate

`diagnose.py` exactly reproduces the old replay forecasts and separates margin error into conditional efficiency, pace conversion, and using equal predicted possessions. It reports venue contributions, calendar slices and penalty ablations. [Source checks](results/source_audit.json) contain reproducible SQL, score/identity checks, arena metadata and the ten provider wrong-basket aggregate discrepancies. Our reconstructed scoring already handles all ten correctly; none requires changing the efficiency targets.

`model_v1.py` keeps the selected log-link model, shrinkage 8, carryover 0.5, flat weights and existing strict/estimated training lanes. It changes venue estimation:

1. Pair strict, nonneutral reciprocal fixtures without reusing a game. If `r` is log(home PPP / away PPP), the pair estimate is `(r_first + r_return) / 4`. Stable offensive and defensive team differences cancel in that expression.
2. Pool all previous-season pair estimates with current-season completed pairs available through the same two-day observation gap. The 0.02 log-PPP fallback is used only without pair history. This estimates a venue coefficient independently of the team-effect penalty; it remains an approximate matched-fixture estimate because team strength can change between meetings.
3. Fit regularized offense/defense and calendar effects with that venue coefficient held fixed via an exposure offset. Add a signed **different-conference venue interaction**, zero at neutral sites and when conference IDs match. This predictive term absorbs scheduling/shrinkage effects; it should not be interpreted as physical home-court advantage.

Same/different conference means equality of source season-specific conference IDs, consistent with v0; it is not an independently verified official league-game classification. The reciprocal sample is mostly conference play and does not certify the same effect for every venue, team or game type.

Development compared paired venue alone, a free conference interaction, and the combined candidate on already inspected 2025/2026 data. Paired venue alone underpredicted different-conference home margins. The combined candidate had the smallest absolute 2025 margin bias and lower margin MAE than v0. The model and test protocol were locked before inspecting any 2027 model outcomes. The 2026 results are development evidence, not a fresh test.

## Fresh evaluation

The [protocol](results/protocol.json) pins November 1–December 27, 2026 (season ending 2027), six already archived source assets, the newly acquired player-box asset, model/pace code hashes, selection rationale, metrics and decision rule. The unchanged reconstruction engine was applied to every completed game. All score-reconciled games remain available to the score comparison, including unusable possession labels; no lineup-quality filter is imposed.

`build_fresh.py` writes under ignored `data/modeling/efficiency_bias_v1` and leaves the three-season dataset unchanged. Raw source rows, reconstructed artifacts and failures are retained. One initial build stopped before processing games because ancillary schedule columns contained Python date objects. Its contract and amendment record are retained; converting those fields to ISO strings fixed serialization without changing model, targets, eligibility or the test window. The final build had no processing errors.

`evaluate_fresh.py` replays v0 and the locked candidate with identical dates, labels and the two-day information cutoff. Both receive the same frozen pace-v0 configuration, recomputed chronologically with validated lagged player-box shares. It never uses realized possessions in a pregame score forecast. Forecasts and inputs are hashed; the fresh run refuses to overwrite an existing comparison. Whole UTC weeks are resampled in paired bootstrap intervals, retaining games and both team observations. Only nine week blocks are available, and the conference slice is small.

The candidate failed the preregistered requirement that margin MAE not increase. Its fresh conference improvement and different-conference deterioration are both reported. We did not retune, substitute another candidate, or evaluate a post-test conference-only combination as if it were untouched. A conference-specific application is a reasonable next candidate, but must be frozen and tested on later data; January–March 2027 is not yet available as of this investigation.

## Reproduction and interfaces

From the repository root:

```bash
college_basketball/.venv/bin/python college_basketball/modeling/efficiency/bias_v1/diagnose.py
college_basketball/.venv/bin/python college_basketball/modeling/efficiency/bias_v1/develop.py
college_basketball/.venv/bin/python college_basketball/modeling/efficiency/bias_v1/build_fresh.py --workers 6
college_basketball/.venv/bin/python college_basketball/modeling/efficiency/bias_v1/evaluate_fresh.py
college_basketball/.venv/bin/python -m unittest discover -s college_basketball/modeling/efficiency/bias_v1 -p 'test_*.py' -v
```

The historical sources and original pace implementation are required. Install the parent efficiency `requirements.txt` into the basketball environment. The completed fresh evaluation is immutable; inspect saved outputs instead of rerunning it. Large data and predictions are ignored; compact evidence, protocol, comparison and research-candidate artifact are tracked.

Use `predict_v1.py --model .../results/candidate_model.json` explicitly for candidate research. It handles the additional context coefficient; the original `predict.py` is the v0 interface and must not read v1 artifacts. The candidate interface reports its nonpromotion status. Neither model supplies calibrated joint score probabilities or overtime predictions. No source/reconstruction logic, original v0 artifact, active pace model, or default prediction path was changed.
