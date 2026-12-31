# Men's CBB market EDA

Start with [findings](findings.md), the [notebook with results](eda.ipynb), or the
standalone illustrated report at
`college_basketball/data/kalshi/analysis/eda_v1/report.html`.

The [in-game follow-up](in_game_findings.md) compares first half, halftime and
second half/OT by final score margin. Reproduce it with
`college_basketball/.venv/bin/python -m college_basketball.kalshi.analysis.in_game`.
Its database, game-level CSVs and illustrated report are saved separately in
`college_basketball/data/kalshi/analysis/in_game_v1/`; the initial EDA is read-only.

This follows the golf analysis's conventions: actual public executions, exact
contract quantities, explicit playing-time boundaries, reconciliation, exported
PNG/SVG charts and CSV summaries. The implementation and all data are independent
of golf and remain inside the basketball project.

## Reproduce

Use the existing basketball environment (DuckDB, NumPy and Matplotlib).
Opening and rerunning the notebook additionally requires Jupyter/IPython; the
commands below reproduce every query and figure without a notebook runtime:

```sh
college_basketball/.venv/bin/python -m college_basketball.kalshi.analysis.prepare_timing
college_basketball/.venv/bin/python -m college_basketball.kalshi.analysis.analyze
college_basketball/.venv/bin/python -m college_basketball.kalshi.analysis.report
college_basketball/.venv/bin/python -m college_basketball.kalshi.analysis.verify
```

Input databases are opened read-only. Outputs and caches are in the ignored
`college_basketball/data/kalshi/analysis/eda_v1/` directory. `analyze` checkpoints
256-file batches transactionally and resumes matching inputs. It refuses a
changed source manifest or timing snapshot; a changed input/aggregation contract
requires a fresh analysis output directory, not reuse of the old batch cache.
The frozen run and output paths are defined in `prepare_timing.py`.

## Coverage and quantities

- All 136 selected series and all statuses are included in catalog/volume
  summaries. Counts of contracts, Kalshi events and unique ESPN games are
  separate. Team sides and alternate lines are separate contracts.
- Actual trade quantities, not catalog snapshot volume, define analysis totals.
  Quantities are aggregated as integer hundredths of a contract. Volume is not
  dollars wagered, dollar turnover, unique capital, or resting liquidity.
- Monthly activity uses UTC **trade timestamps**. Empty months are shown.
  The final month is partial at the frozen snapshot.
- Observed game coverage compares unique matched ESPN game IDs with the local
  completed ESPN schedule, seasons ending in 2026 and 2027. Its last completed
  date is December 27, 2026. This is not an official Division I census or proof
  that unmatched games lacked Kalshi markets.

## Identity and game timing

The crosswalk begins with exact normalized names/abbreviations for both teams
on the event date. Two explicit aliases normalize UAlbany and USC Upstate.
Unmatched pairs can use Kalshi team UUIDs corroborated against at least two
strictly matched games; conflicting UUID links are never propagated.
Adjacent-day matches require the same pair and both market closes 60–360 minutes
after scheduled start. No fuzzy name matching is used. These matches and their
method labels remain inspectable in `game_timing.parquet`.

Accepted time windows require a completed schedule game, finalized binary
market outcomes consistent with its winner, an explicit first-period
`Start game` record at 20:00, and an explicit `End Game` record. Other gates:

- Duration 40–300 wall-clock minutes; start within −15 to +120 minutes of the
  archived scheduled time.
- Repeated start/end markers cannot disagree by more than two minutes.
- At most `max(2, 1% of PBP rows)` backward wall-clock jumps larger than two
  minutes, and final PBP scores must agree with the schedule.
- Halftime boundaries, when available, run from the explicit first-half end to
  the earliest second-half record, often a substitution. The interval must be
  5–40 minutes and lie inside the game. Other accepted windows retain an
  unsplit in-game category.

These are **feed timestamp proxies**, not independently verified tipoff/buzzer
times or certification of the dataset's possession/state timing. Kalshi contract
close, settlement, and milestone end times do not define the game boundaries.
The supplementary milestone probe is preserved as source evidence but is not
used in the timing join.

Full-game winner, spread and total events link by their shared exact event
suffix. Every execution is assigned once: pregame, first half, halftime proxy,
second half/OT, in-game unsplit, postgame, or unclassified timing. Five sensitivity
scenarios independently shift start/end ±2 minutes. These are not confidence
intervals. All other market families remain in total/calendar volume, without
being forced into a game window.

## Price comparisons

Winner contracts supply last observed YES trades at −60 minutes, just before
the recorded start, and +60 minutes. No future filling. Allowed staleness is
15 minutes at −60, and five minutes at the other checkpoints. A game must still
be underway at +60. Both sides must have fresh pregame trades, with prices
summing to 0.90–1.10. Relistings are resolved by combined pregame activity, then
the higher pregame price selects the favorite. Eventual outcomes do not select
the team. Ties are resolved deterministically.

Each paired observation is one unique ESPN game, comparing absolute changes
over two one-hour windows. This is a liquidity-selected cohort. The report also
shows a separate full-game range comparison using one-minute size-weighted
prices, with at least six pregame and twenty in-game active minutes. The full-game
window is longer; it is not equal-duration volatility. Minute bars overlapping
the end boundary are excluded from the in-game range calculation.

Illustrative paths use the four highest-volume eligible game events, not games
selected for dramatic swings. Displayed lines and minute volume refer to the
pregame-priced favorite; title volume sums both team contracts. Dates are Eastern
Time. Gaps exceeding five minutes are not joined by a plotted line.

Executed prices can reflect bid/ask bounce and trade selection. This is
descriptive EDA, not an as-of forecast dataset or validated trading strategy.

## Validation and artifacts

`aggregation_validation.json` reconciles every market's quantity and trade count
against the download checkpoints, then daily totals and all core-market phase
totals. Price checks enforce unique game IDs and past-only observations;
sensitivity scenarios conserve all quantities. `verify.py` additionally samples
price checkpoints directly from original trade partitions and validates the
rendered notebook/report assets. Three finalized-market API/catalog-volume
differences remain source flags, independent of aggregation correctness.

The analysis DB contains `game_timing`, `market_stats`, `daily_volume`,
`family_coverage`, `event_volume`, `phase_volume`, `timing_sensitivity`,
`winner_minutes`, `price_candidates`, `paired_price_moves`, `price_ranges`,
`coverage_monthly`, and `monthly_volume`. CSV summaries, exception lists,
Parquet timing rows, all chart formats, source/code hashes, and a self-contained
HTML report are saved beside it.

Sources: Kalshi public Trade API and the existing SportsDataverse/hoopR ESPN
archive, CC BY 4.0. Preserve the source names and snapshot limitations in any
downstream research.

## Reusable data tooling

[market_tools](market_tools/README.md) extracts reusable infrastructure from the
separate research work: strict past-only timestamp VWAP, input-checked resumable
batches, team/settlement audits, feed chronology, dated conference metadata and
descriptive line curves. It uses local archives read-only and writes its own
catalog and verification artifacts. It imports no trading strategies or model
experiments and changes no model defaults.
