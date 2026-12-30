# Conference-only efficiency candidate

The candidate uses the locked venue-correction model for **nonneutral matchups with matching season-specific conference IDs**. It returns the original v0 forecasts everywhere else, including neutral-site games. This is the same conference-home definition studied in `bias_v1`; it is not an independently verified official league-game classification.

**The default remains v0. Fresh confirmation is not complete.** A new December 28–30 snapshot contains only 14 corrected games, and its results are mixed. See [pilot results and status](report.md).

## How routing preserves the existing model

Two models are trained independently on the same eligible historical inputs with the same two-UTC-day information gap:

- The original log-link efficiency model: combined strict/estimated training, flat weights, shrinkage 8, carryover 0.5.
- The already locked `paired_plus_nonconference` correction from `bias_v1`.

At prediction time, `routing.combine` starts with a copy of v0's two-team PPP array and replaces only the rows selected by the conference-home predicate. No mixture of their team ratings is fitted. Both receive the same pregame pace forecast. Unrouted PPP and score arrays must be exactly equal to v0, not merely close within a tolerance. The candidate bundle also requires matching component configurations, seasons, as-of dates and identity vocabularies.

The candidate can affect conference-game totals as well as margins because it selects the full corrected PPP forecast. It does not produce a calibrated score distribution. The ordinary v0 prediction command and artifact are unchanged; candidate access requires the explicit `predict_conference.py` interface and bundle path.

## Locked test

[protocol.json](protocol.json) was frozen before inspecting the newly available game outcomes. Everything through **December 27, 2026** was already examined and is training/development only. The new calendar window is **December 28, 2026–February 7, 2027**, inclusive in UTC, for the season ending 2027.

The fixed confirmation requires:

- The complete six-week window, at least **300 corrected score games** and **six UTC week blocks**.
- Lower absolute corrected-game margin bias and no increase in corrected-game margin MAE.
- A paired calendar-week bootstrap 95% upper bound below zero for corrected-game MAE change, with 5,000 resamples and seed 20261230.
- Exact preservation of all other forecasts and no increase in aggregate margin MAE. Unresolved scheduled/in-progress rows also prevent promotion.

Snapshots before those requirements are met are pilots. They cannot trigger early promotion, change the period, or tune the router. The fixed-period confirmation will include the pilot dates under the unchanged protocol; there is no adaptive stopping rule. One-week pilots have no bootstrap interval: resampling a single week would otherwise falsely produce a zero-width interval.

The current date is December 30, 2026, so the confirmation period is not yet available. This code does not schedule a job, continually poll sources, or automatically change a default.

## Data and snapshots

`prepare_snapshot.py` fetches independently versioned source assets into ignored `data/modeling/efficiency_conference_v2`. It processes only games after the freshness boundary through the requested date, using the unchanged `bias_v1` adapter and frozen possession reconstruction. Historical games, labels, sources and player-minute shares through December 27 remain pinned. Later downloads cannot silently replace those historical records.

Missing possession labels affect efficiency training eligibility, but all reconciled regulation-score games remain in forecast evaluation. Neutral or ambiguous lineup stretches do not exclude team-level score targets. The model population still uses conference affiliation as a Division I proxy; official membership is not independently certified.

Each named snapshot has an immutable source manifest, build audit, replay manifest, predictions, result and candidate bundle. Its results cannot be overwritten. A later snapshot covering the same fixed confirmation window is explicitly cumulative, not a second independent test. Provider revisions within the newly collected period are tied to that snapshot's source hashes; old snapshots remain intact.

The period-completeness check uses the earliest upstream asset update date minus one full UTC day, capped at the requested endpoint. A current-day partial snapshot therefore cannot pretend to close the confirmation period. Data-status gaps are reported and block promotion.

## Commands

From the repository root, using the basketball environment and parent requirements:

```bash
college_basketball/.venv/bin/python -m unittest discover -s college_basketball/modeling/efficiency/conference_v2 -p 'test_*.py' -v
```

The existing pilot is saved under `results/pilot_20261230`; inspect it rather than replaying it. Once February 7 has finished and updated sources cover it, the same fixed experiment can be completed with:

```bash
college_basketball/.venv/bin/python college_basketball/modeling/efficiency/conference_v2/prepare_snapshot.py --name confirmation_20270207 --through 2027-02-07
college_basketball/.venv/bin/python college_basketball/modeling/efficiency/conference_v2/run_snapshot.py --name confirmation_20270207
```

Those commands assess evidence; they do not modify the default. For an explicit research prediction, pass a candidate bundle to `predict_conference.py` with `--home-id`, `--away-id`, `--season-progress`, and the applicable `--conference`/`--neutral` flags. Optional `--forecast-possessions` converts PPP into regulation score means. Do not use an end-of-snapshot artifact to predict a game before its as-of date; historical evaluation uses the daily replay.

The tests cover routing, exact preservation, unchanged inputs, neutral/unknown context, component/date mismatches, inference parity, duplicate identities, single-week uncertainty and prevention of premature promotion.
