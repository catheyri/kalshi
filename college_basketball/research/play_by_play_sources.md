# Play-by-play sources and a path to pace estimation

Researched December 28, 2026. Scope: men's Division I, including games against non-Division-I opponents where the source includes them. This follow-up changes the initial recommendation: **make play-by-play the core research dataset and use box-score pace as a cross-check/fallback. We do not need a paid feed to start.**

The strongest new find is a downloadable NCAA-derived archive with both event records and reconstructed possessions. I downloaded and audited the 2024–25 season rather than relying on its documentation. School JSON, old HTML game reports, and PDF game books also yielded usable material.

## What was actually retrieved

| Route | Observation from this investigation | What it gives us |
| --- | --- | --- |
| SportsDataverse NCAA-derived bulk files | **3,019,827 events, 6,293 games, 873,405 possession rows** for 2024–25 | Main historical event corpus; candidate possession labels |
| School SIDEARM JSON | Duke–Georgia Tech, Dec. 21, 2024: **316 events, 40 substitution records**, no missing event clocks | Direct school feed with clocks, teams, actions, players, and substitution text |
| Old school StatCrew-style HTML | Maryland–Northwestern, Jan. 16, 2025: **428 timed table rows**, including overtime | Recoverable event text where JSON is unavailable |
| Official school PDF game book | NC State–Duke, Jan. 27, 2025: **21 pages**, ten PBP pages with **442 timed text lines** | Clocks, team columns, starters, substitutions, fouls, rebounds, free-throw sequences |
| ESPN summary JSON | Auburn–Kentucky, Mar. 1, 2025: **506 events** plus team/player boxes | Alternate event stream and score/stat checks |

Counts are different units: an HTML row can contain actions by both teams, a PDF event can wrap across lines, and a JSON substitution record can contain several players. They must not be used as possession counts or compared as if they were equivalent.

Exact source URLs, file hashes, and aggregate results are in [play_by_play_audit.json](play_by_play_audit.json). The executable [audit](audit_play_by_play.py) reproduces those checks. Raw downloads are cached locally under the ignored `college_basketball/data/pbp_research/` directory.

## 1. NCAA-derived bulk play-by-play: the best historical lead

[SportsDataverse's ncaa-mbb-hoops-data](https://github.com/sportsdataverse/ncaa-mbb-hoops-data) builds season tables from archived stats.ncaa.org pages. This is a separate source lineage from its ESPN datasets. The project declares CC BY 4.0 and identifies its upstream source. Keep that attribution and the input versions with derived research.

The live GitHub release inventories contained files for season-ending years **2010–2027**. The current season is partial. Downloadable formats include Parquet and gzipped CSV; Python/R packages are optional.

- [Play-by-play release](https://github.com/sportsdataverse/sportsdataverse-data/releases/tag/ncaa_mbb_pbp)
- [Possessions release](https://github.com/sportsdataverse/sportsdataverse-data/releases/tag/ncaa_mbb_possessions)
- [2025 PBP file](https://github.com/sportsdataverse/sportsdataverse-data/releases/download/ncaa_mbb_pbp/ncaa_mbb_pbp_2025.parquet): 75,835,003 bytes in our download.
- [2025 possessions file](https://github.com/sportsdataverse/sportsdataverse-data/releases/download/ncaa_mbb_possessions/ncaa_mbb_possessions_2025.parquet): 14,130,005 bytes.

The [event schema](https://github.com/sportsdataverse/ncaa-mbb-hoops-data/blob/main/docs/datasets/pbp.md) includes period, clock, elapsed game seconds, event sequence, event team, event description, result, possession number/team/length, lineup fields, and repair flags. Sort using the documented sequence, preserving equal-clock order. The [possession schema](https://github.com/sportsdataverse/ncaa-mbb-hoops-data/blob/main/docs/datasets/possessions.md) includes first-shot timing, final-event timing, points, and derived transition/garbage-time labels. These labels are algorithmic outputs, not directly observed tracking data.

Our downloaded season had zero null clocks and 6,292 distinct ESPN game IDs for its 6,293 games. These are useful starting properties, not proof that all clocks, identity matches, or possessions are correct.

The provider's own coverage file reports PBP coverage of 100% of its 6,293 listed 2025 games and approximately 99.95% of 6,300 listed 2026 games. **Those percentages use the provider's denominator.** A separate full-schedule audit is still needed, particularly for exhibitions, canceled games, non-D-I opponents, and missing contests.

### The derived possessions need checking

The audit found:

- 873,405 unique `(contest_id, poss_num)` keys, with no duplicate keys or null/negative final-event durations in the downloaded possession file.
- **877 games** where assigning all `pts` to `poss_team` did not reproduce the PBP's final team scores; **14** also differed in combined points.
- **416 games** where the two teams' possession-row counts differed by more than two. This is a review flag, not a proof of error; period endings, overtime, and conventions matter.
- **845 games** with event-order repair flags and **18 games** with lineup-quality flags. A lineup flag need not invalidate game-level pace.

The Auburn–Kentucky example explains why naive aggregation fails. The PBP's final score and ESPN agree on Auburn 94, Kentucky 78. Aggregating possession points by `poss_team` produces Auburn 92, Kentucky 80. Two made Auburn free throws following a Kentucky flagrant foul are associated with a Kentucky possession. We must attribute scoring to the scoring team even when possession bookkeeping attaches the event elsewhere. This is not evidence that all 877 pace estimates are wrong.

**Decision:** use the event corpus, retain its candidate possession IDs for comparison, and validate/reconstruct possession boundaries ourselves. Do not promote derived columns to ground truth merely because they are already in a table.

## 2. School athletic sites: a practical JSON scraping route

Many schools use SIDEARM. Derek Willis documents [collecting school game JSON](https://buttondown.com/dwillis/archive/fundraising-emails-as-data-and-wbb-games/) for women's basketball and publishes the [collector](https://github.com/dwillis/wbb/blob/main/ncaa/games/game_utils.py). I tested the same route on a men's game successfully:

```text
https://goduke.com/api/livestats?game_id=23927&detail=full
```

The school-local ID comes from the [public box-score URL](https://goduke.com/sports/mens-basketball/stats/2024-25/georgia-tech/boxscore/23927). It is not an ESPN or NCAA contest ID.

The actual payload has `Game`, `Stats`, and `Plays`. Each sampled play contains a period, `ClockSeconds`, team side, narrative, action/type, and event ID. Substitution records can bundle several IN/OUT actions. All 316 sampled events had clocks, spanning both halves. The final score is Duke 82, Georgia Tech 56.

Proposed collection strategy:

1. Enumerate each school's season schedule and follow its published box-score links.
2. Extract the school-local game ID; request the corresponding full JSON once and cache it.
3. Parse bundled substitutions and descriptions into atomic events while preserving original order and IDs.
4. Match game identities by teams, date/time, venue, and score. Include both school domain and local ID in the source key.
5. Search **both teams' sites and tournament-host sites** for missing games. The visiting school's archived copy can survive when the home site changes vendors.

Not every school uses SIDEARM or the same version. A single successful route is not a universal API contract. The collector should validate each payload and fall back to the published HTML/PDF links rather than assume a blank response means no plays.

## 3. Static school HTML: often easier than live sites

[Maryland's archived Northwestern game](https://static.umterps.com/custompages/stats/mbb/2024-25/011625nu.htm) returned ordinary HTML containing play tables for the first half, second half, and overtime. Our parser found 204, 182, and 42 timed rows respectively.

This format retains misses, offensive/defensive/dead-ball rebounds, turnovers, fouls, and substitutions. It is much richer than a scoring-only recap. A parser must preserve left/right team columns and split compound rows: a foul on one side and a made free throw on the other can occupy the same row.

Useful discovery paths are season-statistics indexes, archived schedule links, old `custompages/stats/` directories linked by schools, and the opponent's equivalent report. Filenames vary; derive them from links rather than enumerating guessed names at scale. This is a good gap-filling adapter for older seasons and smaller programs.

## 4. Official game-book PDFs: viable even with substantial processing

The [NC State–Duke game book](https://goduke.com/documents/download/2025/1/28/Duke_MBB_vs._NC_State_Final_Game_Book.PDF) is a text PDF, not a scan. I extracted it and visually checked a PBP page. Its tables show separate team columns, score, game clock, initial lineups, and individual substitution events. The ten PBP pages yielded 442 clock-prefixed text lines.

For a collector, use table coordinates rather than plain text alone: wrapped descriptions can appear before or after their clock in extraction order. Carry period/team headers across page breaks, strip repeated footers, preserve simultaneous actions, and reconcile the score. Use OCR only for scanned pages, with confidence flags and manual review for ambiguous clocks. PDFs are a useful final-report archive, not a demonstrated low-latency live feed.

A school's game books can also provide independent starter and box-score evidence when the main PBP source has lineup errors. Some will share the same scoring-system origin, so agreement does not automatically mean independent confirmation.

## 5. Other routes worth keeping in the source map

| Source | Why it is relevant | Verification / priority |
| --- | --- | --- |
| [ESPN + hoopR-mbb-data](https://github.com/sportsdataverse/hoopR-mbb-data) | Direct summary JSON and bulk ESPN-derived seasons | Direct game payload verified. Use for reconciliation and current-game collection; latency not measured |
| [ncaahoopR_data](https://github.com/lbenz730/ncaahoopR_data) | Pre-scraped ESPN game logs and schedules, organized by season/date/game | Repository inventory verified; useful older archive, not an independent statistical source from ESPN |
| [CBBD PBP](https://api.collegebasketballdata.com/data-availability) | Keyed structured plays, shot data, substitutions, and lineups | Docs reviewed; authenticated payload still untested. Advertised PBP: 2003 and 2006 onward, with gaps |
| [StatBroadcast archives](https://mu.statbroadcast.com/events/archived.php?id=655820) | Indexed archive pages advertise final PDF, HTML, and XML downloads | This sample returned HTTP 403 from our client. Keep as conditional, not a verified working collector |
| [Google BigQuery NCAA data](https://www.skills.google/focuses/624?parent=catalog) | Google's own tutorial documents `bigquery-public-data.ncaa_basketball.mbb_pbp_sr` | Historical candidate; current latest season, retention, access, and cost untested. Useful to investigate gaps, not assume live coverage |
| [bigballR](https://github.com/jflancer/bigballR) | Existing possession/lineup reconstruction logic | Maintainer says September 2026 site/terms changes stopped further updates. Study parsing concepts; do not assume its scraper still works |

The StatBroadcast failure is not a reason to abandon a game: public school-hosted final reports may contain the same scorer's event log. No access-control workaround was attempted. For direct stats.ncaa.org collection, the site's [current terms](https://www.ncaa.org/terms-of-service/) and the maintainer's reported breakage are concrete operational constraints; the downloaded community archive is a distinct access route whose provenance should remain explicit.

## What “pace” should mean in this model

We should retain several related measurements:

| Measurement | Calculation / interpretation |
| --- | --- |
| Game pace | Average of the two teams' possession counts, scaled to 40 game minutes |
| Offensive possession duration | Game-clock elapsed time from possession acquisition to its end; report distribution, not only mean |
| Time to first shot | Separates initial offensive speed from extended possessions after offensive rebounds |
| Pace by starting event | After a steal, defensive rebound, made basket, or dead-ball inbound |
| Context-adjusted pace | Separate neutral situations from late-game fouling, clock-killing, blowouts, and overtime |
| Opponent-adjusted team pace | Estimate each team's contribution after accounting for who it played; calculate using only prior games |

For a men's game with `k` overtime periods:

```text
pace_per_40 = ((home_possessions + away_possessions) / 2) * 40 / (40 + 5*k)
```

Do not divide by wall-clock broadcast duration. Do not treat clock time between any two events as a possession. Game-clock-derived durations also are not exact ball-control or tracking measurements: clocks can run between made baskets and the next inbound, and events have coarse timestamps.

For a box-score check, the established college approximation is:

```text
estimated_possessions = FGA - offensive_rebounds + turnovers + 0.475 * FTA
```

Average the two teams and normalize for overtime. The coefficient approximates free-throw trips; it is not an exact rule or a substitute for parsing and-ones, bonus attempts, and retained-possession fouls. [KenPom's explanation](https://kenpom.com/blog/ratings-glossary/).

In the Auburn–Kentucky sample, the box-score estimate is **73.8875 possessions per team**; the archive's candidate counts are 73 and 75, averaging **74**. That agreement is encouraging for pace but does not validate other games, possession durations, or scoring attribution. The season's candidate median pace is 68.5 per 40, explicitly unvalidated.

### Reconstruction and validation work

The required event-processing rules are tractable, but deserve a real parser:

1. Normalize teams, periods, clocks, and event ordering. Preserve source IDs, original text, and correction history. Never reorder same-clock actions alphabetically.
2. Track the team in control and why control began. Turnovers, defensive rebounds, ordinary made baskets, free-throw trip completion, and period endings are candidate boundaries; each needs contextual handling.
3. Keep offensive rebounds inside the same possession. They can restart a shot-clock segment without starting a new possession. Preserve team/dead-ball rebounds separately from live rebounds.
4. Parse free-throw trips, one-and-ones, and-ones, technical/flagrant fouls, lane violations, and retained possession. Assign points to the scoring team independently of the possession label.
5. Treat jump balls, corrections, missing rebounds, and end-of-period dribbling as explicit states. Mark ambiguity rather than silently fabricating clean boundaries. Score-only timelines cannot recover missed shots or unrecorded turnovers.
6. Reconcile scoring and event counts against independently sourced box scores, test clock monotonicity within periods, inspect possession-count imbalance, and verify period duration. Allow lineup features to fail without discarding otherwise sound pace data.
7. Compare parsers and sources on a hand-reviewed set: ordinary games, overtime, heavy fouling, flagrant/technical fouls, offensive-rebound sequences, and small-conference games. Use that set to calibrate quality flags and fallback rules.

Historical rules matter. The men's shot clock shortened from 35 to 30 seconds after 2014–15, and 2019–20 changes introduced a 20-second reset for qualifying offensive rebounds. Include rule-era features rather than pooling possession durations blindly. [NCAA historical memo](https://ncaaorg.s3.amazonaws.com/championships/sports/basketball/rules/men/Jan2019PRMBB_DirectionoftheGameMemo.pdf), [2019–21 rules changes](https://ncaaorg.s3.amazonaws.com/championships/sports/basketball/rules/men/2019-21PRMBB_RulesChanges.pdf).

## Recommended next implementation

Build a small, independent event normalizer and possession parser against the downloaded 2024–25 season. Validate a stratified set of games against ESPN and school game books before extending the backfill. Then derive team pace, first-shot timing, and context splits, using the box-score estimate for games that fail event-quality checks.

For ongoing collection, start with ESPN and school feeds, preserving each observed version. The archive's reconstructed historical data can train pregame models after validation, but it does not establish when a play reached a live feed. A live trading model would additionally need observed arrival times and measured latency.

### Reproduce this research audit

From the repo root:

```sh
python3 -m venv college_basketball/.venv
college_basketball/.venv/bin/python -m pip install -r college_basketball/research/requirements.txt
college_basketball/.venv/bin/python college_basketball/research/audit_play_by_play.py
```

The script caches seven public source files (about 91 MB combined), audits the whole downloaded season, and rewrites `play_by_play_audit.json`. It is an evidence-gathering tool, not a production collector or validated possession model. No golf dependencies, environments, credentials, or code are shared.
