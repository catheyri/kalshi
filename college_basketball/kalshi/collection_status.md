# Kalshi men's college basketball collection

Snapshot started: 2026-12-30T18:20:31.119891+00:00. Catalog: **complete**. Individual trades: **complete**.

Database: `college_basketball/data/kalshi/full_history_2026-12-30/cbb.duckdb`.

259,774 contracts across 29,528 Kalshi events and 136 selected series; 78,564,316 individual trades currently loaded.

Earliest market opening: 2025-01-23T13:00:00Z. Settlements observed: 2025-03-10T21:13:48.39469Z through 2026-12-30T18:06:11.921973Z.

| Market family | Contracts | Kalshi events | Settled | Contract volume |
| --- | ---: | ---: | ---: | ---: |
| game_winner | 15,910 | 7,955 | 15,418 | 7,897,437,166.70 |
| full_game_spread | 84,071 | 7,326 | 83,407 | 1,534,257,939.15 |
| full_game_total | 92,758 | 7,303 | 91,969 | 1,274,921,025.76 |
| march_madness | 3,133 | 114 | 1,594 | 788,759,922.69 |
| half_game | 41,744 | 5,458 | 41,374 | 138,564,974.34 |
| conference_tournament | 1,069 | 93 | 674 | 133,291,299.09 |
| season_and_other | 14,085 | 269 | 4,448 | 21,893,664.05 |
| game_prop | 1,875 | 850 | 1,862 | 10,275,391.07 |
| team_total | 5,129 | 160 | 5,129 | 5,922,059.36 |

Volume counts contracts, not dollars wagered. Different contract families may refer to the same game. The collection includes active/future contracts; filter `status='finalized'` for settled history.

Coverage is the history exposed by Kalshi for the versioned series selection, not an assertion of complete NCAA seasons. Missing prices/outcomes remain missing. Snapshot quotes and terminal prices must not be treated as pregame odds. No validated ESPN/NCAA game crosswalk or actual tipoff timestamps have been added.

See `validation.json`, `coverage.json`, raw compressed responses and the run manifest beside the database. Use [eda.sql](eda.sql) or [eda.ipynb](eda.ipynb) to begin exploration.
