# Kalshi Mention Market Survey

Survey run: 2026-05-18

## Question

Which Kalshi mention market recurs most frequently while having a consistent or semi-consistent speaker?

The practical goal is to identify the best next target for the mentions pipeline: a market family with many repeated events, enough consistency in who is speaking, and enough event/transcript surface area to make word-frequency modeling worthwhile.

## Method

I used Kalshi's public API at the recurring series layer rather than counting individual child word markets.

Endpoints used:

- `GET /series?include_volume=true&include_product_metadata=true`
- `GET /events?series_ticker=<series>&limit=200`

Filtering:

- Started with all Kalshi series.
- Kept series whose ticker/title/category/tags/product metadata looked mention-like, using terms such as `MENTION`, `say`, `mention`, `word`, `phrase`, `speech`, `press`, `interview`, `announcer`, and `announcers`.
- For each candidate series, counted distinct parent `event_ticker`s.
- Treated sports broadcast markets as semi-consistent when the speaker role is the announcers/broadcast, even though the actual human announcer crew may vary.
- Excluded or downranked rotating-guest series when the top speaker was not consistent across events.

Scale:

- Series scanned: 10,235 total Kalshi series
- Candidate mention-like series: 376
- Candidate event pages queried: 377

## Top 10 Recurring Mention Series

| Rank | Series | Recurring event / speaker | Parent events | Speaker consistency | Example event title |
|---:|---|---|---:|---:|---|
| 1 | `KXNBAMENTION` | NBA game announcers / broadcast | 336 | 100.0% | What will the announcers say during Thunder vs Spurs Professional Basketball Game |
| 2 | `KXTRUMPMENTION` | Donald Trump event remarks/interviews | 153 | 97.4% | What will Trump say during his keynote address at Coast Guard Academy Commencement? |
| 3 | `KXNCAABMENTION` | College basketball announcers / broadcast | 138 | 100.0% | Announcers at College Basketball National Championship |
| 4 | `KXMAMDANIMENTION` | Zohran Mamdani announcements/pressers | 89 | 97.8% | What will Mamdani say during his announcement? |
| 5 | `KXMLBMENTION` | MLB game announcers / broadcast | 77 | 100.0% | What will the announcers say during Blue Jays vs Yankees Professional Baseball Game |
| 6 | `KXTRUMPMENTIONB` | Donald Trump secondary mention series | 74 | 98.6% | What will Trump say during his Fox News interview? |
| 7 | `KXNFLMENTION` | NFL announcers / broadcast | 71 | 100.0% | What will the announcers say during the Pro Football Draft (Round 1) |
| 8 | `KXSECPRESSMENTION` | Karoline Leavitt press briefings | 59 | 98.3% | What will Karoline Leavitt say in next press briefing? |
| 9 | `KXTRUMPSAY` | Donald Trump weekly mention markets | 36 | 100.0% | What will Trump say this week? |
| 10 | `KXVANCEMENTION` | JD Vance appearances | 34 | 100.0% | What will JD Vance say during his Fox News interview? |

Tie note: `KXHOCHULMENTION` also had 34 parent events, but `KXVANCEMENTION` ranked above it by volume.

## Other Notable Candidates

| Series | Speaker / role | Parent events | Note |
|---|---|---:|---|
| `KXHOCHULMENTION` | Kathy Hochul | 34 | Tied with JD Vance by event count; lower volume. |
| `KXSURVIVORMENTION` | Mostly Jeff Probst / contestants | 33 | Semi-consistent show context, but speaker target is mixed. |
| `KXNCAAMENTION` | College football announcers / broadcast | 32 | Similar to NBA/NFL broadcast role. |
| `KXBERNIEMENTION` | Bernie Sanders | 24 | Reasonably consistent speaker, fewer events. |
| `KXMRBEASTMENTION` | MrBeast | 22 | Strong speaker consistency, but transcript acquisition may be more YouTube-specific. |
| `KXCONGRESSMENTION` | Witnesses / hearing participants | 21 | Consistent event type, but inconsistent speakers. |
| `KXNEWSOMMENTION` | Gavin Newsom | 19 | Person-dependent, potentially feasible. |
| `KXBESSENTMTPMENTION` | Scott Bessent | 15 | Person-dependent but lower count. |
| `KXHEGSETHMENTION` | Pete Hegseth | 14 | Consistent speaker and official-event surface may exist. |
| `KXFEDMENTION` | Jerome Powell | 11 | Lower count but very clean recurring event type. |

## Interpretation

The highest-frequency target overall is sports broadcast mentions, especially:

1. `KXNBAMENTION`
2. `KXNCAABMENTION`
3. `KXMLBMENTION`
4. `KXNFLMENTION`

These are attractive because they recur often. The downside is that the "speaker" is a role, not a stable individual. Word usage may be dependent on broadcast crew, teams, sport, and game context. It is probably useful for building general mention-market infrastructure, but less ideal if the modeling hypothesis is person-specific language behavior.

The strongest person-specific target is Donald Trump:

- `KXTRUMPMENTION`: 153 events
- `KXTRUMPMENTIONB`: 74 events
- `KXTRUMPSAY`: 36 events
- `KXPRESMENTION`: 12 events

Combined, Trump-related mention series appear to cover roughly 275 parent events, though some may overlap conceptually and should be deduplicated carefully. This is the best fit if the goal is to model one person's word frequencies across many contexts.

Karoline Leavitt remains viable but is not the highest-count target:

- `KXSECPRESSMENTION`: 59 parent events
- `KXLEAVITTMENTIONDURATION`: 13 duration events, not word mentions

The Leavitt pipeline is still useful because it gave us a clean recurring event/transcript framework, but the market opportunity is smaller and temporarily affected by her maternity leave.

## Recommendation

For the next data pipeline target, choose one of these paths:

1. Trump person-specific pipeline
   - Best fit for the current hypothesis that language behavior is person-dependent.
   - Highest count of person-specific recurring mention events.
   - Needs heterogeneous source acquisition: official White House pages, speeches, interviews, rallies, press events, and possibly TV/video transcripts.

2. NBA announcer broadcast-role pipeline
   - Best fit for high-frequency market volume and recurrence.
   - Less person-specific; likely requires game broadcast caption acquisition.
   - More complex event alignment because source media depends on broadcast rights and availability.

3. Powell/Fed pipeline
   - Lower count, but likely the cleanest event/transcript structure.
   - Press conferences are standardized and transcript availability is better.
   - Good low-noise testbed after Leavitt if we want a second clean official-transcript source.

My practical recommendation is Trump next if the goal is market coverage and person-specific behavior. Powell/Fed is the cleaner engineering testbed. NBA/NFL/MLB announcer markets are highest-count but may be a different modeling problem.

## Caveats

- Counts are parent `event_ticker` counts, not child market counts. This prevents one event with many word contracts from dominating the tally.
- Speaker consistency is inferred from Kalshi titles/subtitles, not verified against transcripts.
- Some Kalshi "one_off" series still contain many parent events; I treated actual parent event count as more important than the `frequency` label.
- Current/open and historical availability can shift over time as Kalshi updates API exposure.
- Broadcast-role markets are "semi-consistent" only at the role level. They are not stable individual-speaker datasets unless the broadcast crew can be identified and joined later.
