# Frozen v3 evaluation checkpoint

Version 3.0.0 reached 1,505/1,671 (90.07%) on previously inspected games, but its untouched 1,000-game validation accepted only **874/1,000 (87.4%)**. This misses the requested 90% target. The failed holdout is preserved in [v3_holdout_results.json](v3_holdout_results.json), with [freeze_v3.json](freeze_v3.json), [selection_v3.json](selection_v3.json), and [methodology_v3.md](methodology_v3.md). Further development requires a new disjoint holdout and a new freeze.

The prior version 2 report below is historical, not the current result.

---

# NCAA event possession reconstruction

Version **2.0.0** reconstructs possessions from NCAA-derived event facts, independently of the golf project and upstream possession labels. The fresh **1,000-game** test accepts **606 games (60.6%)** for game-level pace. See the [validation report](validation_report.md) and [exclusion audit](exclusion_review.json).

**300 was the previous validation sample, not the downloaded dataset.** The local archive has **102,693 NCAA PBP games across 18 season labels, 2010–2027**, with 2027 partial. Seasons 2024–2026 contain 18,833 NCAA games. A complete archive inventory is in the exclusion audit. Validation samples deliberately include unavailable reference data and do not replace failures.

## Inputs and reconstruction

[reconstruct.py](reconstruct.py) reads event team, description, type, result, shot value, period, clock and original play number. It does not read provider possession numbers/owners/durations, FT-trip IDs, and-one flags or rebuilt scores. [ordering.py](ordering.py) supplies the v2 control-state search. Boxes and provider counts are only used afterward by [validate.py](validate.py).

The new search consumes every live/scoring action and retains all feasible control states and count vectors across each period. Same-clock actions may be reordered, but a game needs **one possible per-team count vector for every period**. Distinct paths that finish with the same owner but different counts cannot be collapsed. Search limits fail closed. A representative path is exported when counts agree; its exact chronology is not asserted.

Rules include:

- Made FGs, ordinary terminal FTs, live turnovers and defensive rebounds end possessions. Offensive rebounds continue them; final missed FTs remain live.
- Unique numbered FT attempts are sorted and grouped. Consecutive same-shooter attempts with clock drift can be grouped within 15 seconds only without intervening live action at another clock. Incomplete explicit two-shot awards cannot masquerade as missed bonus front ends.
- Same-player FGM plus single FT is an and-one only with matching shooting-foul evidence. Larger clock differences require an explicit one-shot award and no intervening live clock. A narrowly identified lane violation can nullify the only FT: retain the FGM and turnover, count one ending, invent no FTA.
- Ordinary technical FTs score for the shooter without changing live control. A uniquely matched technical-related statistical turnover stays in the raw box check but does not create a live transfer. Equal opposing technical penalties can cancel. Unambiguous flagrant/contact-deadball penalties retain the offended team's throw-in; mixed or unassociated penalties stay excluded.
- Held balls already represented by a unique turnover plus matching steal are not counted twice. Loose-ball fouls and dead-ball awards can resolve a pending miss; the search keeps alternatives and requires agreement in the final counts.
- A defensive rebound, turnover and ensuing shot can all share a rounded `00:00`. Explicit subsequent offense may establish a possession; an unobserved final inbound does not add one.

If strict clock ordering fails, a second pass may treat a rebound within **five seconds of a FT stoppage** as a timestamp uncertainty window. It keeps every event and all feasible orders, requires invariant counts, and marks the game `uncertain_event_clocks`. Overlapping windows cannot exceed ten seconds; shot/turnover-only stretches are not widened. Original event clocks remain untouched. Canonical exported action times use the window end. This is a documented bounded-error assumption, not independent proof of the real chronology.

Points always go to the scoring team, including technical points during the opponent's possession. Explicit wrong-basket text credits the opposite team without inventing an ordinary FGA; those boundaries still require review. A possession can contain points for both teams. Include `supplemental_scoring` when reconciling points outside a live possession.

The NCAA [statistics manual](https://s3.amazonaws.com/fs.ncaa.org/Docs/stats/Stats_Manuals/Basketball.pdf), Section 4 A.R. 6–7 and 11–13, explains nullified FT attempts and statistical technical-foul turnovers. The [2024–25 men's rules](https://nbcsports.brightspotcdn.com/15/c2/e15320424538aa0c375182350c65/ncaa-2024-25-mens-rules.pdf), Rule 10 penalties, distinguish retained-ball penalties and offsetting fouls. These rules motivate the handling; the bounds and exclusions are our research choices. Validation covers men's seasons ending 2024–2026, not every historical rules era.

## Pace eligibility and limitations

All prior external gates remain in force:

1. Both teams' allocated points must equal ESPN box and schedule scores, joined by team identity rather than home/away labels.
2. Raw FGA, FGM, 3PA, 3PM, FTA, FTM and turnovers must match team boxes.
3. Completed-game and period metadata, full-duration accounting and per-period count balance must pass.
4. No unresolved reconstruction issue; differences greater than two possessions per 40 versus either available provider or five versus the box heuristic trigger review. These references are not targets for changing counts.

`pace_per_40 = 40 * mean(team possession counts) / game_minutes`, with 20-minute halves and five-minute overtimes. Possessions cover the period from first inferred control through silent endings. Duration coverage is an accounting check, **not validation of shot-clock duration**.

`eligible_for_pace` certifies these automated checks, not manually observed ground truth. Failed games have null approved pace. All 606 accepted test games have count-invariant but non-unique event paths; **none is approved for detailed possession features**. Filter `eligible_for_possession_features` separately; this flag is not a lineup-quality certificate. Administrative event order and missing lineups remain unasserted.

Acceptance differs by game type (41.9% of special-foul games versus 70.3% of other games in the holdout). This is useful research coverage but still a selected subset. Do not train an unqualified all-team pace model from accepted games without investigating missingness. The source feeds can share upstream errors; matching ESPN is corroboration, not fully independent ground truth.

## Reproduce

Use only the basketball environment:

```sh
college_basketball/.venv/bin/python -m unittest discover -s college_basketball/possession -p 'test_*.py' -v
college_basketball/.venv/bin/python college_basketball/possession/validate.py --cohort development
college_basketball/.venv/bin/python college_basketball/possession/validate.py --cohort regression
college_basketball/.venv/bin/python college_basketball/possession/validate.py --cohort diagnostic
college_basketball/.venv/bin/python college_basketball/possession/validate.py --cohort holdout
college_basketball/.venv/bin/python college_basketball/possession/review_exclusions.py
```

Dependencies remain in `college_basketball/data_collection/requirements.txt`. The holdout checks [frozen_engine.json](frozen_engine.json) against the combined `reconstruct.py`/`ordering.py` hash, validator hash and [selection hash](validation_sample.json). All source Parquet hashes are verified. Use `--manifest college_basketball/<inventory_path>/manifest.json` from the report to reproduce a prior downloaded snapshot.

A changed engine or gate requires a new evaluation version and fresh test games, not replacement of this freeze while claiming the same untouched test. Version 2 was frozen after 60 development games, 600 previously inspected regression games and 55 tests. Its 1,000 held-out games were selected before development (seed 20270101; 333/333/334 by season), excluding all previously inspected games. No holdout-driven changes were made.

Ignored local artifacts:

```text
college_basketball/data/possession/<cohort>/9cfa46379aac/
  <game-id>.json            # full reconstruction, scoring, assignments and quality
  <game-id>_evidence.json   # original event excerpts around repairs/issues
  games.parquet            # nullable pace, eligibility, ordering and clock flags
  possessions.parquet      # representative/diagnostic paths; filter explicitly
```

The holdout export contains 139,693 possession rows; 83,206 belong to the 606 pace-eligible games. Unresolved games retain legacy diagnostic paths solely for inspection; they cannot supply approved pace. The 998-game count in some summary checks excludes two games without ESPN boxes; internal scoring is conserved in all 1,000 reconstructions.

```python
import json
from pathlib import Path
import duckdb
root = Path("college_basketball")
report = json.loads((root / "possession/holdout_results.json").read_text())
folder = root / Path(report["games"][0]["artifact"]).parent
c = duckdb.connect()
c.read_parquet(str(folder / "games.parquet")).create_view("games")
print(c.execute("SELECT * FROM games WHERE eligible_for_pace LIMIT 10").fetchall())
```

## Evaluation history

- [Current fresh holdout](holdout_results.json): 1,000 games, version 2.0.
- [Regression results](regression_results.json): 600 prior test games, not fresh evidence.
- [Exclusion comparison and 15 targeted cases](exclusion_review.json): all prior games accounted for, source excerpts and explicit uncertainty.
- [Development](development_results.json) and [known diagnostics](diagnostic_results.json): never pooled into untouched test rates.
- [Archived version 1.1](evaluations/v1_1_0/validation_report.md): 69/300 fresh acceptance; original code commit `9171b28`.
- [Archived version 1.0](evaluations/v1_0_0/holdout_results.json): original code commit `5492272`.

No raw source files or golf code/environments were changed. Data attribution remains SportsDataverse's NCAA-derived and ESPN-derived archives; exact URLs and hashes are recorded in the result files.
