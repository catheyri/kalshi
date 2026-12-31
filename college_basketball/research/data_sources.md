# College basketball data-source survey

Researched December 28, 2026 (America/Los_Angeles). Initial scope: men's NCAA Division I, with pregame game-winner, spread, and total modeling as the first use case. Women's coverage is distinguished below. Prices are public USD list prices observed during research, not purchases or quotes.

**Follow-up:** the [play-by-play investigation](play_by_play_sources.md) found and downloaded a substantial NCAA-derived event archive and verified school JSON, HTML, and PDF routes. For pace modeling, that follow-up supersedes the initial box-score-first recommendation below: evaluate raw PBP as the core dataset, with box scores as checks and fallback.

## Recommendation

There is enough accessible data to begin a basketball model without a large scraping project. Evaluate **CollegeBasketballData (CBBD)** as the main structured source, **ESPN / sportsdataverse** for checks and historical play-by-play, **Bart Torvik** as an external ratings benchmark, and an independent **Kalshi** collector for target-market data. Add **The Odds API** if timestamped sportsbook comparisons are part of the backtest. The source sections below provide evidence for these choices.

My proposed first experiment is a pregame team-strength and pace model using recent completed seasons. Start with schedules, team box scores, venues, and pregame ratings; add roster continuity and player availability after the baseline works. In-play modeling needs a separate assessment of latency and play-by-play quality.

This is an access survey, not a completeness audit. Paid payloads were not tested. Public endpoint samples are recorded in [endpoint_checks.md](endpoint_checks.md); one successful request does not establish season-wide coverage or service reliability.

## Source comparison

| Source | Access / cost | Main role | Main limitation | Assessment |
| --- | --- | --- | --- | --- |
| CBBD | Official REST API; free key and inexpensive paid tiers | Core games, stats, rosters, ratings | Field coverage and historical snapshot provenance need validation | Best first evaluation |
| ESPN / sportsdataverse / hoopR | Public JSON endpoints and downloadable community datasets | Box scores, play-by-play, schedule cross-checks | Unofficial access; correlated upstream errors possible | Strong supplemental source |
| Bart Torvik / toRvik | Public CSV/JSON and community wrapper | Efficiency, tempo, player metrics, benchmark predictions | Final-season files are not pregame snapshots | Useful benchmark |
| KenPom | Official paid API | Archived ratings and prediction benchmark | Restrictive usage terms; subscription required | Optional paid benchmark |
| NCAA / henrygd NCAA API | NCAA web data through community API or own collector | Official-result cross-checks, rankings, brackets | Community service and upstream changes | Secondary validation |
| The Odds API | Keyed REST API; paid history | Timestamped sportsbook moneylines, spreads, totals | Credits scale with sampling; snapshots miss intermediate changes | Preferred odds-history evaluation |
| Kalshi | Public market-data REST; streaming separately | Market definitions, results, quotes, trades, candles | Shorter market-specific history; historical depth is not a full order book | Essential for Kalshi evaluation |
| SportsDataIO | Keyed commercial API; quote | Stats, odds, availability, operational feed | Validate contracted coverage and trial-data realism | Upgrade candidate |
| Sportradar | Keyed commercial API; trial / sales | Managed schedules and detailed event feeds | Per-game coverage and historical entitlements vary | Upgrade candidate |
| Official conference / NCAA reports | Web reports and linked documents | Player availability | Uneven competition and historical coverage | Targeted collection |
| Sports Reference | Web tables / exports | Manual historical checks | No public API; scraping restrictions | Low priority |
| Kaggle March Mania | Competition downloads / Kaggle tooling | Offline research candidate | Current payload and reuse rights not verified here | Supplement only |

The sections below substantiate each row and distinguish advertised coverage from tested access.

## 1. CollegeBasketballData: broadest low-cost starting point

The [official quickstart](https://api.collegebasketballdata.com/getting-started) documents bearer-token authentication and Python, TypeScript, and R access. Example: `GET https://api.collegebasketballdata.com/games?season=2025&team=Duke`. Our request without a key returned HTTP 401, as expected.

Selected documented coverage:

| Data | Available history / qualification |
| --- | --- |
| Scores and schedules | 1949 onward; early coverage sparse |
| Team and player box scores | 2003 onward; substantially broader from 2005 |
| Play-by-play | 2003 and 2006 onward; early coverage sparse |
| Shot coordinates | 2019 onward; many shots lack coordinates |
| Lineup statistics | 2024 onward; requires usable substitutions and plays |
| Adjusted efficiency / daily ratings | 2014 onward |
| Rosters | 2003 onward; completeness varies |
| Transfers / player recruiting | 2021 / 2007 onward |
| Betting lines | 2013 onward; fields and providers vary |

Seasons use their ending year. Large game/team-stat responses cap at 3,000 records; paginated operations have separate rules. Historical pregame replays use corrected data and do not prove contemporaneous availability. For observed pre-tip features/lines, the documentation calls for `origin=captured` and `market.timing=observed`. A stored betting line is not necessarily the closing line. These distinctions make coverage auditing and time-aware filtering necessary. [Availability documentation](https://api.collegebasketballdata.com/data-availability).

The [access tiers](https://collegebasketballdata.com/api-tiers) list free access at 1,000 calls/month, $1/month at 5,000, $5/month at 30,000, and $10/month at 75,000. The $5 tier includes current-season daily ratings history; historical daily ratings and historical pregame features require the $10 tier or higher. Quotas are shared with the provider's football API.

The provider's [terms](https://www.collegebasketballdata.com/terms) expressly allow private storage, backtesting, model training, and commercial derived outputs, while restricting raw-data redistribution. Use its API rather than scraping its website. This is a practical advantage for a model that may eventually feed a product.

**Next validation:** acquire a key, compare counts against another source for selected dates and seasons, measure missingness by field, and inspect whether historical features were captured or reconstructed.

## 2. ESPN and sportsdataverse: accessible granular data

The community [hoopR ESPN implementation](https://github.com/sportsdataverse/hoopR/blob/main/R/espn_mbb_data.R) exposes ESPN game summaries containing team/player box scores and play-by-play. These are public website endpoints, not a contracted ESPN developer service. They currently work without a key in our samples.

The [hoopR bulk loader documentation](https://hoopr.sportsdataverse.org/reference/load_mbb_pbp.html) lists play-by-play and shots for 2003 and 2006 onward, with 2004–05 absent; team/player box-score loaders begin in 2003. Published-season availability is not proof of complete game or shot coverage. Bulk releases can reduce requests compared with game-by-game retrieval. Python can consume source files or JSON directly; using R is optional.

Our March 1, 2025 scoreboard request returned 133 events. An Auburn–Kentucky summary returned 506 plays and two teams' box-score groups. [Exact requests and observations](endpoint_checks.md).

**Model uses:** possessions, shooting mix, rebounding, turnovers, player minutes, and independent schedule/result checks. Validate event ordering, overtime, missing player attribution, and shot-coordinate missingness before building possession or lineup features. Do not infer a player's pregame injury status from their eventual minutes. Public access does not establish redistribution rights or latency guarantees.

## 3. Bart Torvik: free bulk ratings and player statistics

Torvik's own [data guidance](https://adamcwisports.blogspot.com/p/data.html) points users to bulk CSV/JSON rather than mass scraping. Examples include `https://barttorvik.com/2025_team_results.csv` and player exports using `getadvstats.php?year=2025&csv=1`. The season team file downloaded successfully during our check.

The [toRvik project](https://torvik.dev/) documents team/player statistics, four factors, game results, recruiting, transfers, and historical game-prediction tools. It advertises prediction functions back to 2014–15, transfer histories to 2011–12, and recruiting to 2007–08. Its hosted API was not tested here; it is a community dependency separate from the bulk files.

**Model uses:** external efficiency/tempo baseline, player impact, roster turnover, and recruiting priors. A season file retrieved after the season contains information from later games. Date-filtered calculations also need provenance checks: recalculating a past date today does not necessarily reproduce what was published then. Archive future observations with retrieval timestamps. Confirm intended recurring/commercial use with the provider before making this a production dependency.

## 4. KenPom: official API, including historical archives

KenPom advertises [API access for $145/year](https://kenpom.com/register-api.php), including web access. This is a separate API offering, not merely a website subscription.

The [official API documentation](https://kenpom.com/api-documentation.php) covers efficiency, tempo, strength of schedule, four factors, height/experience, archived ratings, and archived FanMatch predictions. Example: `GET https://kenpom.com/api.php?endpoint=archive&d=2025-02-15` with a bearer token. Historical depth should be checked by endpoint after access is obtained.

An important schema trap: archive responses include both as-of ratings and fields such as `AdjEMFinal`. Exclude final-season fields from pregame features. An archive date also needs a clear relationship to tip time before using same-day ratings.

The [API terms](https://kenpom.com/terms-api.php) permit personal research/model building but restrict commercial use, redistribution, and automated public display, and require attribution for derived work. Treat it as an optional personal-research benchmark; clarify permission for a commercial application before depending on it. No authenticated call was made.

## 5. NCAA sources: results, rankings, brackets

The [henrygd NCAA API](https://github.com/henrygd/ncaa-api) is an unofficial wrapper over NCAA.com, supporting scores, stats, rankings, schedules, brackets, and game details. Its maintainer recommends self-hosting for long-term reliability; the public demo documents a three-request-per-second limit. Our sample scoreboard request returned 133 games.

This is useful for independent reconciliation and tournament structure. The [release notes](https://github.com/henrygd/ncaa-api/releases) document upstream endpoint changes and possible empty/error responses for some seasons. Do not confuse NCAA-originated data with an NCAA-supported API contract. NCAA statistical pages and school box scores are additional targeted fallback candidates, not tested collectors in this branch.

## 6. Sportsbook odds: The Odds API

The [pricing page](https://the-odds-api.com/) lists a free plan with 500 credits/month and no historical odds; paid history starts at $30/month for 20,000 credits. Moneylines, spreads, and totals are the relevant initial markets.

Its [historical documentation](https://the-odds-api.com/historical-odds-data/) lists men's NCAAB coverage from November 16, 2020 and women's from November 12, 2024. Snapshot spacing is generally ten minutes before September 2022 and five minutes afterward. A historical request returns the nearest snapshot at or before the requested time. Coverage still varies by bookmaker and market. Featured historical requests cost ten credits per region per market.

Example route: `GET /v4/historical/sports/basketball_ncaab/odds` with `date`, `regions`, `markets`, and an API key. Paid responses were not tested.

**Budget calculation:** three markets × one region × ten credits = 30 credits per timestamp. At three timestamps per day over 180 days, that is 16,200 credits per season, before retries or other calls. Five seasons would need 81,000 credits. A five-minute full-season backfill is a different budget. This calculation is a proposed sampling plan, not a coverage guarantee.

For a first test, capture a few decision times and the last available pre-tip snapshot. Preserve each bookmaker's update time. Compare a model to de-vigged sportsbook probabilities and the executable Kalshi side, while accounting for spreads, fees, and timing.

## 7. Kalshi: collect the actual target market separately

The [public market-data guide](https://docs.kalshi.com/getting_started/quick_start_market_data) documents unauthenticated reads on `https://external-api-read.kalshi.com/trade-api/v2`. Our series query found `KXNCAAMBGAME`, `KXNCAAMBSPREAD`, `KXNCAAMBTOTAL`, `KXMARMAD`, and women's counterparts. Both current and archived men's game-market requests returned records. These observations establish accessibility, not earliest coverage or liquidity.

Kalshi separates recent and archived data. Read `/historical/cutoff`, then use the appropriate markets, trades, and candle routes; older events and series remain on their original endpoints. [Historical-data guide](https://docs.kalshi.com/getting_started/historical_data).

The [historical candle schema](https://docs.kalshi.com/api-reference/historical/get-historical-market-candlesticks) includes bid/ask and trade-price summaries. Candles and trade prints cannot reconstruct full historical order-book depth or prove fillability. Record live depth prospectively if execution research needs it. Full candle/trade backfills were not run.

Keep market rules, event/market identifiers, settlement results, thresholds, quote timestamps, and game-ID mappings. A winner, spread, total, and tournament contract require different labels. Do not treat a market's contractual closing time as the game's tip time. Implement any collector wholly inside `college_basketball/`.

## 8. Commercial feeds

**SportsDataIO:** its [CBB documentation](https://sportsdata.io/developers/api-documentation/ncaa-basketball) exposes keyed schedules, team/player stats, and odds endpoints. Its [coverage announcement](https://sportsdata.io/cbb-confirmed-coverage) describes history to 2016 and expanded availability information, but this is not an endpoint-level completeness guarantee. The [pricing page](https://sportsdata.io/pricing) uses a scoped commercial quote and distinguishes API integration testing from validation with real data. Confirm whether trial fields are scrambled. Ask specifically for historical injury publication times, roster history, bookmaker timestamp history, and contracted latency; do not assume all of these are included.

**Sportradar:** its [API comparison](https://developer.sportradar.com/getting-started/docs/league-specific-vs-general-sport) identifies dedicated men's and women's NCAA basketball APIs with detailed league feeds. The [game-status workflow](https://developer.sportradar.com/basketball/docs/ncaamb-ig-game-status-workflow) documents schedule access and coverage levels assigned per game. Treat production pricing, exact historical seasons, injury coverage, and latency as quote/validation items. No credentials or paid sample were used.

These are candidates if maintaining community feeds becomes more expensive than licensing a managed service.

## 9. Player availability: targeted scraping is useful here

Official sources now provide meaningful coverage:

- [SEC reports](https://www.secsports.com/reports): public availability reporting began in 2024–25 for conference basketball games.
- [Big 12 reporting](https://big12sports.com/sports/2025/8/21/availability-reporting.aspx): conference basketball reporting began in 2025–26.
- [Big East announcement](https://www.bigeast.com/news/2025/12/12/general-big-east-to-provide-public-availability-reports-for-mens-and-womens-basketball.aspx): public reports for men's and women's conference games in 2025–26.
- [NCAA championship reporting](https://www.ncaa.org/news/media-center-ncaa-releases-penalty-and-process-details-for-march-madness-player-availability-reports/): the 2026 men's and women's tournaments piloted reports submitted the previous evening and updated before tipoff.

Collect the original document/page, published time, retrieval time, player, team, status, and game mapping. Retain every revision; a final report alone cannot tell us what was known the previous morning. Status definitions and covered competitions differ. Missing reports must remain unknown, not be translated into a healthy roster.

This survey did not establish a comprehensive historical national availability feed. School announcements and press notes can fill individual gaps, but automated extraction would need source-specific validation. Availability includes reasons beyond injury; do not invent diagnoses from status labels.

## 10. Other sources and women's coverage

**Sports Reference:** useful for manual historical spot checks. Its [data-use guidance](https://www.sports-reference.com/data_use.html) discourages aggressive spidering, and its [bot policy](https://www.sports-reference.com/bot-traffic.html) explains that a public API is not its model. Not a recommended bulk ingestion dependency.

**Kaggle March Machine Learning Mania:** the [2026 competition data page](https://www.kaggle.com/competitions/march-machine-learning-mania-2026/data) is a relevant offline-data candidate, but its file listing was not readable through the research tool. File inventory, date ranges, current refresh cadence, download access, and reuse terms remain unverified. Do not build a live pipeline or commercial backtest around assumed competition-data rights.

**Women:** Kalshi women's game/spread/total series were directly observed. The Odds API advertises women's history separately, and Sportradar has a separate women's API. Conference/NCAA availability sources above cover both. Treat women's basketball as a separate coverage audit and model; do not assume men's CBBD, KenPom, or hoopR coverage transfers automatically.

## Proposed first dataset and acceptance checks

| Table | Grain | Important fields |
| --- | --- | --- |
| `teams` / `team_source_ids` | Team and season / source ID | Stable internal ID, aliases, division, conference history |
| `games` | One game | Source IDs, tip time UTC, teams, venue, neutral flag, status, final score, overtime |
| `team_game_stats` | Team-game | Shooting attempts/makes, rebounds, turnovers, fouls, possessions and derivation |
| `player_game_stats` / `rosters` | Player-game / effective membership | Player IDs, minutes, usage inputs, class, roster interval |
| `rating_snapshots` | Team-source-as-of time | Offense, defense, pace, data-through time, captured/replayed provenance |
| `availability_snapshots` | Player-game-publication time | Raw status, normalized status, source and revision |
| `odds_snapshots` | Game-book-market-time | Line, price, observed time, provider update time |
| `kalshi_markets` / `kalshi_observations` | Contract / observation | Rules, threshold, result, prices, quantity where available, time |

This schema is a proposal, not implemented infrastructure. Every ingestion should preserve source, retrieval time, original identifier, and immutable raw response locally.

Recommended implementation sequence:

1. Build the independent team/game identity layer and backfill one recent season of schedules and team box scores. Audit coverage by conference, including small conferences, neutral sites, and D-I/non-D-I matchups.
2. Reconcile totals and duplicate games across sources. Matching day-level counts is insufficient: check team pairs, final scores, and timezone boundaries. Avoid treating providers with a shared upstream feed as independent truth.
3. Construct pregame features strictly from information available before each decision time. Use time-ordered seasons for validation; keep final scores, final rankings, later roster changes, and later injury reports out of inputs.
4. Add Kalshi market mapping and timestamped sportsbook samples. Measure the actual overlapping history and missing markets before promising a multiseason trading backtest.
5. Evaluate a baseline for calibration and predictive accuracy, then an execution-aware simulation. Add player/availability features only when their timestamps and missingness are understood.

Suggested data spend for evaluation: free public samples first; then roughly **$40/month** for CBBD's $10 historical tier plus The Odds API's $30 entry historical plan, subject to the sampling budget above. KenPom is optional at its separately billed annual price. No subscription has been purchased, no vendor contacted, and no account created.
