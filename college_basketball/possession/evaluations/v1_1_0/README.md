# NCAA event possession reconstruction

Version **1.1.0** builds our own possessions from NCAA-derived events and keeps the source files unchanged. It is independent of the golf project and does not consume the provider's possession numbers, possession owners, possession durations, free-throw-trip IDs, and-one labels, or rebuilt running scores.

The [validation report](validation_report.md) covers development, known problem cases, and two successive 300-game random evaluations. The final, fresh holdout reconciles scoring in all 300 games, but only **69 pass the conservative pace gate**. This is a research implementation with explicit exclusions, not a complete team-pace training dataset.

## Reconstruction rules

The state machine in [reconstruct.py](reconstruct.py) reads event team/name, description, type, result, shot value, period, clock, and source play number. Team names identify the two sides within a game; absent ESPN IDs do not discard scoring events. Cross-source box comparisons separately match ESPN team IDs, with a unique-opponent fallback when only one side has an ID.

- Made baskets, completed ordinary free-throw trips, turnovers, and defensive rebounds end possessions. Offensive rebounds continue the existing possession. A missed final free throw remains live until resolved.
- Numbered free throws are grouped by shooter/team/period. Unique attempt numbers at a shared clock can be reordered. Small clock drift can be grouped only without intervening live play; its original timestamps remain in source data and the repair log.
- A made basket plus a numbered single free throw is one possession when the shooter and nearby shooting-foul evidence agree. A reversed free-throw/basket sequence can be repaired. Clock differences above two seconds require an explicit one-free-throw award; the maximum grouping window is 15 seconds.
- A rebound immediately before its same-clock miss can move after that miss when its direction agrees and no preceding unresolved miss already explains it. Ambiguous multi-action sequences are not generally reordered.
- Dead-ball rebounds between free throws do not change possession. An explicit offensive/defensive dead-ball award after a live miss can establish control when the next offensive action agrees. A held-ball award can be inferred from the next observed control action.
- Points are credited to the scoring team, including points scored while the other team owns the possession. Each possession has separate home and away points. Explicit own-basket text overrides the archive's erroneous turnover classification for scoring and credits the opponent; that game's boundaries remain excluded pending review.
- Technical/flagrant-foul games remain excluded from pace in this version. Clear supplemental foul shots preserve the existing possession, but mixed foul administration and retained-ball awards are not treated as fully validated.

NCAA statistical accounting allows team points without a corresponding ordinary field goal, and distinguishes dead-ball rebounds from player control. That is why field-goal/free-throw arithmetic alone cannot validate every score and why a rebound label must be interpreted in context. See the NCAA's [basketball statistics manual, field goals and rebounds](https://s3.amazonaws.com/fs.ncaa.org/Docs/stats/Stats_Manuals/Basketball.pdf), particularly Section 1, Article 8 and Section 3. The implementation's conservative exclusions are our research policy, not a claim that NCAA rules prohibit counting those games.

## Counting convention and timing

Each period starts with the team established by its first observed control action, assigned a period-start time of zero. After a clear change or entitlement, the next possession starts immediately if clock time remains. If it has no further recorded events, it ends at the horn. A made basket exactly at the horn does not create a phantom next possession. Offensive rebounds do not add possessions.

Periods 1–2 are 20 minutes; subsequent periods are five minutes. This supplies the denominator for `40 * mean(team possession counts) / game_minutes`. Summed possession durations cover the full game, including silent endings. Those durations contain inferred boundaries and repairs to source ordering: **they are not validated shot-clock or time-to-shot measurements**. Possession conventions can differ from provider counts, especially at period endings.

## Quality gate

`check_game()` in [validate.py](validate.py) compares reconstructed scoring against team-ID-matched ESPN boxes and schedule scores. It also checks FGA, FGM, 3PA, 3PM, FTA, FTM, and turnovers, verifies period count and full-duration coverage, and requires each period's team counts to differ by at most one.

Any unresolved reconstruction issue blocks pace. Missing/ambiguous identity, scoring/stat disagreements, or a large reference-count difference also block it. The frozen thresholds are over two possessions per 40 versus either available provider, or over five versus the box heuristic `FGA - ORB + TO + 0.475*FTA`. These are review triggers, not targets used to alter our counts. Reference-count comparisons can be absent; independent box/schedule validation is required.

`eligible_for_pace` means these automated checks passed. It is **not a manually verified true-possession label**. Ineligible games have null `pace_per_40`. A separately named diagnostic count average remains in the audit JSON for debugging and must not be used as approved pace.

Lineup names/IDs and assists are not repaired by inventing missing players or choosing one source arbitrarily. Their completeness/disagreement is reported separately. This reconstruction does not certify lineup modeling. The original incomplete Bakersfield lineup and unresolved control changes remain visible and excluded where relevant.

## Run and inspect

Uses the basketball environment and its existing pinned DuckDB dependency:

```sh
college_basketball/.venv/bin/python -m pip install -r college_basketball/data_collection/requirements.txt
college_basketball/.venv/bin/python -m unittest discover -s college_basketball/possession -p 'test_*.py' -v
college_basketball/.venv/bin/python college_basketball/possession/validate.py --cohort diagnostic
college_basketball/.venv/bin/python college_basketball/possession/validate.py --cohort development
college_basketball/.venv/bin/python college_basketball/possession/validate.py --cohort regression
college_basketball/.venv/bin/python college_basketball/possession/validate.py --cohort holdout
```

The holdout command verifies the engine, validator, and selection hashes against [frozen_engine.json](frozen_engine.json). Changing any of them requires a new documented evaluation, not silently replacing the freeze to preserve the appearance of an untouched test set. Source Parquet hashes are verified on every run. To reproduce the collected snapshot after a data refresh, pass `--manifest college_basketball/<inventory_path>/manifest.json`, using `inventory_path` from the results.

For a single in-memory game, call `reconstruct(ncaa_event_rows)` and then `check_game(tables)` with the downloaded NCAA events, provider possession/team-box tables, and ESPN events/boxes/schedule. The pure reconstructor alone does not authorize a pace estimate; the cross-source gate is required.

Per-game artifacts and Parquet exports are ignored by Git:

```text
college_basketball/data/possession/<cohort>/<engine-sha-prefix>/
  <game-id>.json            # possessions, scoring, assignments, issues, repairs, gate
  <game-id>_evidence.json   # raw event excerpts around issues and repairs
  games.parquet            # eligibility and nullable pace
  possessions.parquet      # both eligible and excluded rows; filter explicitly
  game_export.json
  possession_export.json
```

Each event assignment references the original play number. A possession's score fields can contain points for either team; never blindly attribute their combined sum to `offense`. The general JSON schema also supports `supplemental_scoring` outside a live possession; it must be included when reconciling such games. None of the final holdout games required that separate ledger.

The current holdout exports contain 42,179 reconstructed possessions, of which 9,477 belong to the 69 eligible games. The directory is `data/possession/holdout/036a839db57c/`. Reruns with the same engine/cohort refresh those derived files; tracked reports retain input provenance, and the raw source assets remain versioned.

```python
import json
from pathlib import Path
import duckdb

root = Path("college_basketball")
report = json.loads((root / "possession/holdout_results.json").read_text())
folder = root / Path(report["games"][0]["artifact"]).parent
db = duckdb.connect()
db.read_parquet(str(folder / "games.parquet")).create_view("games")
print(db.execute("SELECT * FROM games WHERE eligible_for_pace LIMIT 10").fetchall())
```

## Provenance and evaluation history

- [Fresh holdout results](holdout_results.json): the final 300-game untouched evaluation of version 1.1.
- [Frozen selection](validation_sample.json): 60 development, 300 initial-test-now-regression, and 300 fresh holdout games, with fixed seeds and exclusions.
- [Regression results](regression_results.json): version 1.1 rerun on the initial test set; these are not fresh holdout evidence.
- [Diagnostic results](diagnostic_results.json): the original 10 games plus the known Auburn–Kentucky flagrant-scoring case; never used in random-sample rates.
- [Original version 1.0 evaluation](evaluations/v1_0_0/holdout_results.json): preserved failures that motivated version 1.1. Original engine/validator code is in commit `5492272`.

The two versions' random test sets are disjoint. The final holdout also excludes development games and all known diagnostic games. Do not pool regression and holdout results into a single claim of untouched accuracy.

Data remains attributed to the SportsDataverse NCAA-derived and ESPN-derived archives; exact source URLs and hashes are in every results file. No source files, golf code, or golf environments were modified.
