# In-game trading by phase and final score margin

[Illustrated report](../../data/kalshi/analysis/in_game_v1/report.html) ·
[Exact summaries and checks](../../data/kalshi/analysis/in_game_v1/summary.json)

Close means a **final margin of 1–5 points**; blowout means **20+**. The middle
group (6–19) is retained in the report. This is a retrospective classification,
not the score margin known at each trade. Second half includes overtime.

## Volume

The complete phase split covers 6,947 unique games: 1,805 close, 3,380 middle,
and 1,762 blowouts. Across these games, game-winner in-game volume divides into
**28.5% first half, 5.6% halftime, and 65.9% second half/OT**.

Median game-winner contracts traded per wall-clock minute, summing both sides:

| Phase | Close | Blowout |
|---|---:|---:|
| First half | 2,048 | 1,320 |
| Halftime | 1,205 | 316 |
| Second half / OT | 7,990 | 239 |

The median within-game second/first-half rate ratio is **3.50×** for close games
and **0.20×** for blowouts. These are medians of individual game ratios, not
ratios of the table's medians. Excluding overtime retains the pattern: close
games have median rates of 2,089 first half and 7,654 second half. Both archived
seasons have the same direction of difference.

Spreads and totals behave differently. Even in blowouts, median within-game
second/first-half rate ratios are **1.62× for spreads** and **2.21× for totals**.
This is consistent with those outcomes retaining uncertainty after the game
winner is largely decided; these descriptive comparisons do not establish cause.
All listed alternate lines contribute, so family comparisons also reflect the
number of available contracts.

## Prices

Each game uses the same favorite selected by its higher fresh pregame price.
Prices at the start, first-half end, second-half restart and game end must all
be past-only observations no older than five minutes. This yields 3,782 games,
including **1,331 close games and 348 blowouts**, with the same games in every
phase comparison within each group.

Median absolute endpoint change:

| Phase | Close | Blowout |
|---|---:|---:|
| First half | 14¢ | 16¢ |
| Halftime | 1¢ | 1¢ |
| Second half / OT | 41¢ | 6¢ |

Excluding overtime, the second-half comparison remains **40¢ versus 6¢**.
In the balanced minute-price subset (1,268 close games, 317 blowouts), the median
second-half range is **65.0¢ versus 9.0¢**. The median game-level median absolute
adjacent-minute change is **2.17¢ versus 0.23¢**. First-half ranges are much more
similar: **28.5¢ versus 26.3¢**. Halftime ranges are **1.7¢ versus 1.2¢**.

## Interpretation and validation

- Price coverage is unequal: roughly **74% of close games but only 20% of
  blowouts** pass all fresh-price requirements. These price statistics describe
  a selected liquid subset; volume uses the broader population. Missing end
  prices are not replaced by settlement values.
- A close finish need not have been close throughout. Final margin is an
  outcome label and cannot be used as an as-of trading feature.
- Game boundaries are ESPN feed timestamp proxies. Half durations include
  stoppages. Range windows have unequal duration; the adjacent-minute measure
  provides a common interval but only where consecutive minutes have trades.
- Second-half prices naturally converge toward the result; endpoint movement
  measures both that convergence and other repricing. Ranges additionally show
  reversals. Executed prices can include bid/ask bounce.
- Exact quantities and execution counts reconcile **for each phase and market
  family** to the previous validated EDA. Unique-game, complete-phase,
  positive-duration, fresh/past-only price and telescoping signed-change checks
  all pass. Original databases are read-only.

Run `college_basketball/.venv/bin/python -m college_basketball.kalshi.analysis.in_game`
from the project root. Outputs include `in_game.duckdb`, game-level and summary
CSVs, PNG/SVG figures, a standalone HTML report, cohort counts and source/code
hashes. The full report includes the middle-margin group, spread/total volume,
season splits and regulation-only comparisons.

Sources: frozen Kalshi public trades through December 30, 2026 and the existing
SportsDataverse/hoopR ESPN archive (CC BY 4.0), with completed timing through
December 27, 2026. Methodological prerequisites are in [the initial EDA](README.md).
