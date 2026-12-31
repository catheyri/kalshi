# Three-season basketball dataset

This build materializes the **18,835 completed games** in the pinned ESPN schedules for seasons ending in 2024, 2025 and 2026. It applies the frozen strict/estimated possession engines and lineup reconstruction to the full population. Games are selected before reconstruction, without filtering by conference, source availability or outcome quality.

See [coverage_report.md](coverage_report.md) for the completed build's results and remaining identity/reference issues. The earlier random samples remain validation evidence; running the production corpus is not a new accuracy holdout.

## Use the dataset

The local catalog is `college_basketball/data/dataset/v1/dataset.duckdb`. Open it read-only:

```python
import duckdb

db = duckdb.connect(
    "college_basketball/data/dataset/v1/dataset.duckdb", read_only=True
)
print(db.sql("""
    SELECT season, pace_tier, count(*) AS games
    FROM games GROUP BY season, pace_tier ORDER BY season, pace_tier
"""))

# Only observed/estimated game-level pace targets that pass their respective gates.
pace = db.sql("SELECT * FROM usable_pace_games")

# Preserve reliable intervals even when the rest of a game is ambiguous.
stretches = db.sql("SELECT * FROM reliable_lineup_stretches")
```

Parquet tables under `data/dataset/v1/tables/` can also be read directly. Compressed JSON Lines provide the same exported rows. Compressed per-game artifacts retain reconstruction evidence and rejected/provisional results.

| Table/view | Grain and contents |
| --- | --- |
| `games` | All completed schedule games; IDs, dates, venue, final/regulation scores, source availability, pace tiers and weights, lineup time coverage, blockers, artifact paths |
| `game_teams` | Two rows per game; canonical team/opponent IDs, scores, counts, PPP, archived box stats, reference-correction evidence and team/joint lineup coverage |
| `period_teams` | One row per team-period; regulation/OT exposure, approved counts and score targets where available; missing targets remain null |
| `lineup_team_stints` | Every reconstructed team interval, including uncertain/quarantined intervals, player sets, source event IDs and eligibility flags |
| `lineup_joint_stints` | Aligned home/away intervals; separate identified and eligible flags |
| `player_minutes` | Active/observed player-game exposure bounds, printed minutes, allowances and discrepancies |
| `lineup_team_quality` | Both teams in every game, including missing references and unsuccessful reconstructions |
| `player_identity_links` | Corroborated NCAA-to-ESPN player links with source names, game/team context and matching event evidence |
| `player_identity_link_conflicts` | NCAA player identities associated with multiple ESPN player IDs; requires review before cross-source merging |
| `event_fragments` | Local fragments from estimated possession reconstruction, including uncertainty; never certified possession-duration rows |
| `identity_issues`, `processing_errors` | Explicit failures and reference problems, independently of other usable lanes |
| `team_seasons`, `team_crosswalk`, `conference_labels` | Observed team identities, native ID mappings and season-specific source affiliation metadata |
| `player_seasons`, `player_team_seasons` | Native ESPN player IDs, name variants, team associations and first/last observed dates; these are observations, not verified transfer dates |
| `source_player_boxes` | Read-only view of all downloaded raw player boxes across the three seasons |
| `unresolved_player_boxes` | Raw player-box rows lacking a native player ID; never merged into one null-ID player |
| `schedule_not_completed`, `unmatched_ncaa_contests` | Schedule/source exceptions outside the completed-game frame, preserved for reconciliation |

`usable_pace_games` and `reliable_lineup_stretches` are convenience views. Their underlying tables retain excluded and uncertain rows.

## Quality and identity contracts

Pace retains the original **strict / estimated / unavailable** tiers and heuristic reliability weights. Estimated counts remain noisy measurements, with the frozen uncertainty allowances. Lineups retain per-stretch eligibility and per-player exposure bounds. A lineup problem does not invalidate a game's pace; a pace failure does not invalidate independently usable lineup stretches.

Canonical `home` and `away` refer to ESPN schedule team IDs, not whichever orientation the NCAA feed used. The adapter preserves `source_side` on lineup teams/stints and records reversals. NCAA team/player IDs are never equated numerically with ESPN IDs. Native IDs and team-season mappings are checked for conflicting associations; names alone do not merge players. Multiple team associations can reflect transfers, DNP roster rows or source issues, so they are review flags rather than automatic identity errors.

`player_identity_links` contains corroborated **candidate** links, including candidates the lineup matcher can reject because they conflict with another roster identity. Use native ESPN IDs from eligible lineup rows for player features. Do not treat this evidence table as an unconditional player crosswalk; inspect its conflict table and game-specific ambiguity first.

Rows without a player ID are preserved outside the identified player tables. They cannot become a fictitious shared player called `None`. If an actual event actor lacks a usable identity/reference, the frozen lineup solver retains that actor as unmapped and only permits eligible stretches where the required five identities are supported.

**Division membership is not officially verified.** `division_i_inferred_from_conference` means a team has one observed conference affiliation in that season. Missing affiliation remains `unknown_division`; it is not automatically labeled non-D-I or removed. `division_stratum` supports sensitivity analyses. Conference labels are the archive's labels, not an independently audited historical membership directory.

The primary denominator is the completed ESPN schedule. Noncompleted schedule entries and unmatched source games remain in separate inventories. Event/box availability does not silently override a conflicting schedule status or create an unverified game mapping.

Archived box statistics remain original values. `box_count_estimate` comes from the strict validator's reference boxes when available; those can include documented supplemental reference corrections. Per-field corrections and original discrepancies are preserved. Supplementary reference caches were collected for prior validation selections, not uniformly across the complete schedule; coverage is stratified by their availability.

## Timing and modeling limits

These are **retrospective outcomes**, not prediction-time features. `games.state_eligible` and `games.duration_eligible` are false. Approved possession counts do not establish a uniquely observed event timeline. Likewise, lineup consistency and minute agreement do not certify which same-clock event happened before or after a substitution.

Stint boundaries are elapsed seconds within a period, using `[start_seconds, end_seconds)`. Future observations may resolve earlier lineup uncertainty. Build a separate as-of feature layer before live or pregame prediction; do not feed eventual minutes, future substitutions or final outcomes into earlier forecasts.

`period_teams` separates regulation from overtime. Schedule period scores are accepted only when the period count and sum agree with the final score; missing or inconsistent period scores remain null. `pace_per_40` normalizes the whole game, while `regulation_pace` uses the first two approved period counts. Both are target measurements, not pregame-known inputs.

Player minute comparisons retain the frozen display and clock allowances: ±60 seconds for integer printed minutes (±1 second for fractional minutes), plus 2 seconds per identified stint. Reported raw discrepancies are separate from those tolerances. Exposure bounds are marginal per-player bounds, not proof that every combination of player totals is jointly feasible.

## Reproduce or resume

Use the existing basketball virtual environment, verified bulk archive/catalog, pinned player boxes and frozen supplementary reference cache. These scripts do not download new data, change the engines, train a model, or touch golf code.

```bash
BASKETBALL_DATASET_RUN=college_basketball/data/dataset/reproduction

college_basketball/.venv/bin/python college_basketball/dataset/prepare.py --output "$BASKETBALL_DATASET_RUN"
college_basketball/.venv/bin/python college_basketball/dataset/build.py --lane pace --output "$BASKETBALL_DATASET_RUN" --workers 8 --batch-size 192
college_basketball/.venv/bin/python college_basketball/dataset/build.py --lane lineups --output "$BASKETBALL_DATASET_RUN" --workers 6 --batch-size 192
college_basketball/.venv/bin/python college_basketball/dataset/finalize.py --output "$BASKETBALL_DATASET_RUN"
college_basketball/.venv/bin/python college_basketball/dataset/verify.py --output "$BASKETBALL_DATASET_RUN"
```

The two build lanes may run in separate processes concurrently. Rerun the same lane command to resume: completed per-game artifacts are reused only under the same run fingerprints. Do not launch two writers for the same lane/output. A per-game computation exceeding 120 seconds is recorded as an explicit processing failure, leaving the other lane available. The output directory must remain under `college_basketball/` so artifact paths remain project-relative.

`prepare.py` refuses an already initialized run, and `finalize.py` refuses an already completed dataset. Failed/incomplete finalization can be rerun against its immutable per-game artifacts. `finalize.py --wait-for-workers` can audit available artifacts while the remainder of the workers finish; do not use that option if no workers are running.

`verify.py` rechecks frozen sources/code, every compressed per-game artifact, table/catalog digests, the complete schedule denominator, canonical team sides, eligibility invariants and exact full JSON/Parquet round trips. The finalizer also compares all 1,000 prior pace labels and 180 prior lineup results to their frozen samples.

```bash
college_basketball/.venv/bin/python -m unittest discover -s college_basketball/dataset -p 'test_*.py' -q
college_basketball/.venv/bin/python college_basketball/dataset/verify.py
```

The catalog contains absolute paths. If moving the workspace, rebuild a new dataset/catalog at the new location or recreate the views from its Parquet files; don't modify a published catalog without versioning its manifest.

## Provenance and reports

`run_manifest.json` records the full schedule selection, source SHA-256 hashes, engine/adapter hashes and uncertainty policy before processing. `artifact_inventory.json`, `table_manifest.json` and `completed.json` bind the final outputs. `verification.json` records the separate read-only verification.

`coverage.json` reports season, month, overtime, margin, special fouls, source availability, inferred division stratum, supplemental-reference availability, team-season and conference-season coverage. Team/conference slices count team-game appearances; an intraconference matchup contributes two appearances. `summary.json` reports overall coverage, failures, identity issues, minute discrepancies and frozen-sample regression checks. Small reports are also tracked under `dataset/results/`; raw and full derived tables stay in ignored `data/`.
