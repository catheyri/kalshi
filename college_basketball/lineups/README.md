# NCAA lineup reconstruction

Retrospective five-player lineups from NCAA play-by-play, checked against separately collected ESPN player-box minutes. Ambiguous intervals are retained with possible/certain player sets; identifiable stretches elsewhere in the game can remain eligible for lineup features.

The frozen first version was developed on 30 games and evaluated on a separate random 150-game sample, balanced across seasons ending in 2024–2026. The holdout retained both lineups with compatible minute checks for **88.1% of playing time**: 124 complete games and useful partial stretches in another 9. See [validation_report.md](validation_report.md) for the denominators, minute errors and limitations.

## Collected player data

Three [SportsDataverse ESPN player-box release assets](https://github.com/sportsdataverse/sportsdataverse-data/releases/tag/espn_mens_college_basketball_player_boxscores) provide **603,075 player-game rows across 18,831 games**. They include ESPN player/team IDs, names, starter and DNP flags, position, jersey number, minutes, shooting, rebounds, assists, steals, blocks, turnovers, fouls and points. Attribute completeness varies; player biographies and season-to-season identity quality have not been audited.

| Season ending | Player-game rows | Distinct games |
| --- | ---: | ---: |
| 2024 | 198,586 | 6,241 |
| 2025 | 207,613 | 6,290 |
| 2026 | 196,876 | 6,300 |

[player_box_manifest.json](player_box_manifest.json) pins asset IDs, SHA-256 digests and source paths. Data is stored under `college_basketball/data/player_box/`, outside Git. Existing pace source manifests, possession code and golf files are unchanged by this work.

## Reconstruction and validation

- Start the first half from five box-score starters when available. Infer the second half and each overtime separately from events; do not assume the previous period's lineup carries forward.
- Apply same-clock substitutions atomically. Enumerate possible replacements for missing IN/OUT counterparts, then constrain candidates with observed on-court actors and subsequent substitutions. Technical turnovers and foul records do not establish on-court presence.
- Keep all compatible candidates. A contradiction breaks the local inference chain and quarantines the affected interval. Malformed substitution clocks quarantine the affected period. Later unambiguous components can still be retained.
- Match identities within each team using exact or uniquely normalized names. NCAA and ESPN IDs are separate namespaces. Nicknames can be bridged only through at least two unique matching raw events, with agreement from ESPN event text and player IDs. Evidence is exported.
- Sum certain and possible exposure to produce each player's lower/upper minute bounds. Numerical box minutes never select a lineup. Provider-supplied five-player columns are compared only after reconstruction and never fill gaps.
- Validate bounds against printed player minutes. Integer minutes use a conservative ±60-second display allowance; fractional minutes use ±1 second. Add 2 seconds per identified stint for second-level clock endpoints. These are stated tolerances, not measured ground-truth timing errors.

An eligible team stretch must have exactly one five-player lineup, mapped identities, usable minute references for those players, and no unresolved team minute contradiction. A joint stretch requires both teams to qualify. Uncertainty confined to a few substitutions does **not** automatically exclude the whole game. An unexplained whole-game minute conflict remains provisional because its location is not established. Those stretches and the other team's independent result are still exported.

This is retrospective reconstruction: future events may resolve earlier uncertainty. It is not an as-of/live feature pipeline. A lineup eligibility flag does not validate possession chronology or possession duration; combine it with the separate possession-quality flags when building features. Estimated game-level pace remains usable independently of lineup coverage.

## Outputs

Current frozen results are under:

```text
college_basketball/data/lineups/v1/development/53be73c19389/
college_basketball/data/lineups/v1/holdout/53be73c19389/
```

| File | Contents |
| --- | --- |
| `games.json` / `.parquet` | Every sampled game, including failures, with time coverage and team validation status |
| `team_stints.json` / `.parquet` | Team, period, boundaries, five-player lineup or uncertainty sets, identity and eligibility flags, source event IDs |
| `joint_stints.json` / `.parquet` | Aligned home/away intervals and the joint eligibility flag |
| `player_minutes.json` / `.parquet` | Player identity, lower/upper exposure, printed minutes, tolerances and discrepancies |
| `games/<game_id>.json` | Full per-game diagnostics, identity-bridge evidence, resets and all team results |
| `summary.json` | Denominator-preserving aggregate metrics and source/code hashes |

Times are elapsed seconds **within the period**. Use half-open intervals `[start_seconds, end_seconds)`; period 1 and 2 last 1,200 seconds, later periods 300. Match an event at a substitution clock using an explicit before/after policy: atomic groups establish interval boundaries, not ordering among individual same-clock events. Do not automatically attach every event at that timestamp to the new lineup.

Example DuckDB query, from the repository root:

```sql
SELECT game_id, period, start_seconds, end_seconds,
       home_player_ids, away_player_ids
FROM read_parquet(
  'college_basketball/data/lineups/v1/holdout/53be73c19389/joint_stints.parquet'
)
WHERE eligible_for_lineup_features;
```

All rows remain available when that filter is omitted. `certain_player_ids` and `possible_player_ids` support partial player exposure even when the full five-player group is uncertain. Lower/upper bounds are individual marginal bounds, not a claim that every combination of player totals is jointly feasible.

## Run and reproduce

Use the existing basketball virtual environment and pinned DuckDB dependency in `data_collection/requirements.txt`. The bulk NCAA PBP, ESPN PBP, ESPN schedules and read-only `data/bulk/basketball.duckdb` catalog must already exist from the collection pipeline.

```bash
# Restore or verify the exact player-box bytes pinned by this evaluation.
college_basketball/.venv/bin/python college_basketball/lineups/tools/restore_player_boxes.py

# Meaningful reconstruction/identity/partial-game tests.
college_basketball/.venv/bin/python -m unittest discover -s college_basketball/lineups -p 'test_*.py' -q

# Independently audit the existing frozen exports.
college_basketball/.venv/bin/python college_basketball/lineups/evaluations/audit_exports.py --cohort holdout

# Optional re-execution into a new destination; completed output is never overwritten.
college_basketball/.venv/bin/python college_basketball/lineups/evaluate.py --cohort holdout --output college_basketball/data/lineups/v1/reproduction
```

The optional output directory must be beneath `college_basketball/` because the evaluator records a path relative to that root.

The tracked selection and freeze files preserve the actual random IDs and implementation before holdout execution. The holdout evaluator verifies source and engine hashes before and after running. `fetch_player_boxes.py` is the original acquisition tool; with its existing manifest it verifies cached files. Use `tools/restore_player_boxes.py` to restore missing files. An upstream replacement with different bytes is rejected and requires a separately versioned inventory/evaluation, not an overwritten manifest.

Only sample lineups have been materialized so far. All three seasons of player boxes are downloaded; a full-season lineup batch and predictive-model integration remain separate work.
