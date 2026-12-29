# Endpoint checks

Small, read-only requests performed December 28, 2026 (America/Los_Angeles). No credentials, existing golf clients, or golf datasets were used. Counts below describe individual responses, not validated historical completeness. Raw sports payloads were inspected in memory and are not committed.

## ESPN scoreboard

`GET https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard?dates=20250301&groups=50&limit=1000`

- HTTP 200; JSON; 133 events.
- First observed event: `401708421`, Auburn Tigers at Kentucky Wildcats, `2025-03-01T18:00Z`.

## ESPN game summary

`GET https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/summary?event=401708421`

- HTTP 200; JSON; 506 plays.
- Two team box-score groups and two player-team groups.
- Other top-level keys included game information, odds, and win probability; completeness and timing of those fields were not assessed.

## NCAA community scoreboard

`GET https://ncaa-api.henrygd.me/scoreboard/basketball-men/d1/2025/03/01`

- HTTP 200; JSON; 133 games.
- Top-level keys included `games` and `updated_at`.
- Same count as ESPN for the sample date; no full record-by-record reconciliation was performed.

## Torvik season CSV

`GET https://barttorvik.com/2025_team_results.csv`

- HTTP 200; `text/csv`; 213,700 bytes in the sampled response.
- Header included team, conference, record, adjusted offense, adjusted defense, Barthag, and schedule-strength fields.
- This is a season file, not proof of pregame snapshot availability.

## CBBD authentication boundary

`GET https://api.collegebasketballdata.com/games?season=2025&team=Duke`

- HTTP 401 without an API key.
- This verifies the authentication boundary only. No authenticated sports-data response was tested.

## Kalshi series discovery

`GET https://external-api-read.kalshi.com/trade-api/v2/series?category=Sports`

- HTTP 200; 4,497 series in the response.
- Selected observed series:

| Series | Returned title |
| --- | --- |
| `KXNCAAMBGAME` | Men's College Basketball Game |
| `KXNCAAMBSPREAD` | Men's College Basketball Spread |
| `KXNCAAMBTOTAL` | Men's College Basketball Total Points |
| `KXMARMAD` | Men's College Basketball Tournament Champion |
| `KXNCAAWBGAME` | Women's College Basketball Game |
| `KXNCAAWBSPREAD` | Women's College Basketball Spread |
| `KXNCAAWBTOTAL` | Women's College Basketball Total Points |

An earlier request to the legacy `api.elections.kalshi.com` host returned HTTP 200, but a local five-megabyte read cap truncated its body before JSON decoding. The discovery results above come from a complete follow-up response on the documented read host.

## Kalshi archive cutoffs

`GET https://external-api-read.kalshi.com/trade-api/v2/historical/cutoff`

- HTTP 200.
- `market_settled_ts` and `trades_created_ts`: `2026-11-20T00:00:00Z`.
- `orders_updated_ts`: `2026-12-14T00:00:00Z`.
- `market_positions_last_updated_ts`: `2026-11-20T00:00:00Z`.
- These cutoffs move; collectors must query them rather than hard-code these values.

## Kalshi current and archived game markets

`GET https://external-api-read.kalshi.com/trade-api/v2/markets?series_ticker=KXNCAAMBGAME&limit=2`

- HTTP 200; two records and a nonempty continuation cursor.
- Sample: `KXNCAAMBGAME-27JAN01FAIRRID-RID`, title `Rider wins`, status `active`.

`GET https://external-api-read.kalshi.com/trade-api/v2/historical/markets?series_ticker=KXNCAAMBGAME&limit=2`

- HTTP 200; two records and a nonempty continuation cursor.
- Sample: `KXNCAAMBGAME-26NOV19FLAWVU-FLA`, title `Florida wins`, status `finalized`, result `yes`.

Neither request was paginated. Earliest available basketball history, candle/trade completeness, depth, and executable liquidity remain unmeasured.

## Repeating a check

Use an ordinary HTTP GET, for example:

```sh
curl --fail --silent --show-error \
  'https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/summary?event=401708421'
```

These URLs are samples for inspection, not a production collector. Respect each provider's access rules, cache responses, and validate content types and schemas; HTTP 200 alone is insufficient. Keyed providers other than the explicit CBBD no-key check were researched through documentation only.
