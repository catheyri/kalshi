# Market-informed pregame priors × live simulator

This study tests how timestamped pregame prices change final-outcome predictions as a game progresses, and whether the existing tempo/exact-margin/final-clock candidate adds value under identical market-informed priors. It is separate from the default runtime and from all frozen earlier experiments.

**Completed:** the selected partial anchors passed the locked gates and were subsequently promoted through the standard runtime's supplied-price `market-live` route. The tempo/clock candidate remains experimental. See [the findings and promotion decision](report.md). Evaluation artifacts retain their original comparator and stage-specific `defaults_changed: false`; the later promotion is recorded separately.

The development choice is locked in [results/selection_locked.json](results/selection_locked.json): half of the fitted winner differential for winner probabilities, half of the joint winner/total adjustment for total and margin distributions. “Half” refers to PPP adjustments, **not** an arithmetic average of probabilities. Full winner anchoring is an additional fixed comparison, not an evaluation-selected fallback.

The main [protocol](results/protocol.json) fixes the sample, fitting algorithms, checkpoints, losses and promotion gates. A [secondary halftime-market benchmark](results/halftime_benchmark_locked.json) was added before any development scoring; it never enters candidate selection. These historical seasons were inspected in earlier work. The chronological test is held out from this fit, not pristine unseen historical data.

## Inputs and isolation

- Current combined `p1e1u1` historical pace/PPP priors. Raw in-game efficiency updating stays off.
- Winner prices at recorded start minus five minutes, with both executions strictly before the cutoff and at most five minutes old. Same-timestamp fills use quantity VWAP; paired prices must sum to 0.90–1.10 before normalization. Team identities, final-score labels and recorded pregame timing are checked.
- Pregame total/spread contracts reselected nearest 50c using timestamp VWAP, then preceding volume/ticker tie-breakers. Spread direction comes from team identifiers, not ticker guesses. The joint anchor fits winner and total exceedance probabilities. Spread contracts provide an independent target check.
- Optional halftime benchmark: paired executions at explicit halftime plus five minutes, after the first-half marker and less than two minutes old, before the second-half marker, with identical reconstructed scores. No last-two-minute market-price comparison is claimed.
- Default and repaired simulators receive the **same** adjusted priors. All anchors are fitted using the default engine; separately reanchoring each engine would confound the engine comparison.
- Simulation workers receive an explicit feature allow-list, without outcomes or realized full-game statistics. Score labels enter only after saved forecasts exist. Pregame first possession is an exact 50/50 mixture. Common random seeds pair arms; fitting and evaluation seeds differ.

The fitting work is outcome-blind even for holdout games. Development outcomes select the candidate; holdout outcomes never select its coefficients. Missing total prices fall back to winner-only anchoring and are disclosed separately. No fit failure or inconvenient overtime outcome is discarded.

## Reproduction

Requires the existing ignored NCAA/ESPN and Kalshi archives, the archived model caches, and the live Python environment. Market inputs are frozen under `college_basketball/data/modeling/market_priors_v1/`; their hashes and sample IDs are committed. The old market-export database files come from the separate market research workflow. This study does not modify them or require importing that agent's source code.

Run the following scripts with `college_basketball/data/modeling/live_v1/.venv/bin/python`:

1. `prepare_market.py` — select and lock the 200/300/400-game sample. Refuses to overwrite the protocol.
2. `prepare_replay.py` — reuse the frozen causal replay builder with separate output paths, retaining each usable stretch.
3. `prepare_halftime.py` — lock the secondary benchmark before development scoring.
4. `run.py anchors --workers 6` — fit bounded per-game pregame anchors, with no outcome inputs.
5. `run.py development --workers 6`, then `score.py development` — choose and freeze target-specific priors. Refuses to overwrite that choice.
6. `run.py evaluation --workers 6`, then `score.py evaluation` — forecast the two later periods and verify frozen source hashes before scoring.
7. `figures.py`, then `audit.py` — export figures, independent anchoring-error checks, calibration and provenance.

The original default registry is copied byte-for-byte to `results/baseline_registry.json` before development scoring. Inference selections and all portable weights are checked against that snapshot; later research-note changes do not alter the comparator. Forecast stages resume by game, verifying existing draw-file hashes. They do not silently replace existing fitted records.

The comparator checks specifically cover the registry's existing `pregame`, `live` and `assets` sections. The new `market_conditioning` section was added after evaluation and does not retroactively change those forecasts. Runtime source is separate from the frozen experiment; portable golden fixtures verify that the promoted adapter reproduces its selected anchors and paths.

Behavioral checks:

```bash
college_basketball/data/modeling/live_v1/.venv/bin/python -m unittest discover -s college_basketball/modeling/market_priors_v1 -p 'test_market.py' -v
```

Six tests cover exact current-default parity, future-label isolation, initial-possession marginalization, PPP invariants/bounds, contract direction and joint cells, and game-level rather than snapshot-level inference. Full arrays and per-state scores remain in ignored data; compact evidence and source are versioned.

## Interpretation

Primary losses average the six prespecified checkpoints within each game, then games equally. Paired confidence intervals resample whole games or calendar weeks, retaining within-game dependence. Fixed-clock coverage differs by checkpoint; missing stretches do not remove the rest of a game. First-overtime and pending-free-throw states are diagnostics, excluded from candidate selection and primary averages.

Totals/margins use CRPS over overtime-inclusive legal integer score paths. Winner probabilities use Brier loss. Actual pregame spread/total thresholds, common baseline-derived tail thresholds and four-cell total/spread outcomes are additional diagnostics. The frozen pregame line remains a valid final-outcome threshold at live checkpoints, but its old price is not a live market benchmark. A different winning candidate for each target does not automatically constitute one coherent joint score distribution.

Historical executions are not executable bid/ask quotes, and event timestamps do not certify when a live feed delivered information. This study makes no profit or fill-quality claim. A market-dependent runtime additionally needs a maintained as-of pregame rating store and an explicit fresh-price input contract; the existing portable historical interface does not supply those automatically.
