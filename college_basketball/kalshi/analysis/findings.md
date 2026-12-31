# College basketball market EDA

Trade snapshot: 2026-12-30 18:20 UTC. [Open the illustrated report](/Users/icathey/Documents/Projects/Kalshi/college_basketball/data/kalshi/analysis/eda_v1/report.html).

- **Coverage:** 259,774 contracts across 136 selected series; 78,564,316 executions. Game-winner listings start 2025-11-03. This is not complete coverage of all NCAA seasons.
- **Volume:** 11,805,204,784.11 contracts traded; game winners account for 66.9%. Volume is not dollars wagered.
- **Timing:** 7,899/7,955 winner events matched to ESPN; 7,282 passed timing checks. 94.9% of game-winner volume has accepted timing.
- **During games:** 85.1% of classified game-winner volume, including halftime; 14.0% pregame and 0.9% postgame.
- **Prices:** in 4,469 paired games, median absolute change is 1¢ over the final pregame hour versus 14¢ over the first hour after the recorded start. The 90th percentiles are 3¢ and 36¢. Fresh trade requirements make this a liquidity-selected cohort.

All source trades/quantities reconcile per market and across daily and phase aggregates. Timing uses ESPN feed wall-clock proxies with explicit exclusions and ±2-minute sensitivity scenarios. Three finalized-market catalog-volume discrepancies remain source flags. The completed schedule/PBP snapshot ends December 27, 2026.

See [methods and reproduction](README.md), [notebook](eda.ipynb), and the report's exact tables and downloadable figures. Source data remains unchanged.
