# Basketball betting models: pace, efficiency, and conditional simulation

Researched and saved December 29, 2026. Scope: men's college basketball first, with transferable NBA/WNBA methodology. These are public articles and podcast transcripts inspected during the research, not independently verified bettor performance records. Podcast timestamps below come from the published transcripts; episodes are embedded on the linked pages.

The implementation proposal is in [the pace-based model plan](../modeling/pace_model_plan.md). Existing data provenance and limitations remain in the [collection documentation](../data_collection/README.md) and [possession validation](../possession/evaluations/v2_0_0/validation_report.md).

## Recommended starting order

1. Circles Off #125, 18:43–21:32: a bettor's pace/offense/defense framework.
2. Circles Off #48, 25:37–28:30: college basketball possession simulation and component validation.
3. Pomeroy's two average-possession-length articles: distinguish offensive and defensive pace.
4. Pomeroy's extreme-total example: investigate interactions and model misspecification.
5. Torvik's FAQ and Inpredictable's possession-start research: implementable efficiency and state features.

## Sources and what to take from them

### R1. Kirk Evans — Circles Off #125

[Betting on Professional Basketball with Models](https://www.betstamp.com/education/circles-off-episode-125-betting-on-professional-basketball-with), October 27, 2023. NBA/WNBA; podcast/video and transcript.

- **18:43:** Evans describes offensive rating, defensive rating, and pace as the basic inputs to basketball pricing.
- **20:40:** Minutes and injury information are examples of situations requiring judgment beyond an automated projection.
- **44:41:** Shooting is important but noisy; the discussion connects it to rebounding, turnovers, and free throws.
- **48:53:** Distinguishes making statistical projections from competing against a betting market.

Relevance: the clearest match to the original recollection about sharp bettors using pace. Supports a modular starting architecture, not a claim that those three averages alone create an edge. It does not disclose a complete model or reproducible profitability study.

### R2. Telemachus — Circles Off #48

[Episode 48: $2K to $250K in Two Years from Sports Betting](https://www.betstamp.com/education/circles-off-episode-48-2k-to-250k-in-two-years-from-sports-betti), March 18, 2022. College basketball; podcast/video and transcript.

- **25:37–26:09:** Evaluating backtests, forecasting error, and opening versus closing markets.
- **27:02–28:30:** Possession-by-possession simulation and validation of components such as offensive rebounds. Two component errors can offset one another, so correcting a component can initially worsen aggregate results.
- **29:38:** Discusses differing performance against opening and closing prices.

Relevance: directly connects college basketball betting to the simulation architecture we can build from our event archive. Component validation should accompany score and probability validation. Reported betting results and bankroll growth are the guest's claims; they are not evidence that our implementation will be profitable.

### R3. Ken Pomeroy — Behold average possession length

[Article](https://kenpom.com/blog/behold-average-possession-length/), July 23, 2013. College basketball; free research article.

A team's aggregate tempo mixes how quickly it attacks with how long its opponents possess the ball. Pomeroy separates offensive and defensive average possession length, examines continuity across seasons, and discusses event-data quality. Offensive possession length was more persistent in this analysis. His definition covers the entire possession, including offensive-rebound continuations.

Relevance: estimate offensive and defensive timing tendencies separately once timing is validated. Do not substitute first-shot time for full-possession duration, or assume ten complete lineup fields prove the underlying event sequence is correct.

### R4. Ken Pomeroy — Offense vs. Defense: average possession length

[Article](https://kenpom.com/blog/offense-vs.-defense-average-possession-length/), July 20, 2015. College basketball; empirical research.

Pomeroy attributes roughly 86% of the variance in predicted possession length to offense in his historical model. Pressing West Virginia illustrates an exception: quick defensive possessions can coexist with a relatively slower offense. This study concerns the 2010–2015 seasons, before the subsequent men's shot-clock change.

Relevance: evidence for an asymmetric offense/defense timing model, rather than a narrative that one team simply controls an entire game's tempo. Re-estimate effects on our data; 86% is neither a universal blend weight nor the fraction of all observed game-to-game randomness explained.

### R5. Ken Pomeroy — No game should be expected to have less than 100 points

[Article](https://kenpom.com/blog/no-game-should-be-expected-to-have-less-than-100-points/), December 4, 2019. College basketball totals; free article.

Pomeroy investigates his projected total of 98 for Virginia–Purdue against a sportsbook total of 103. He considers limits to extreme tempo projections, transition after misses, early-season regression, and how leads alter shooting urgency and late fouling.

Relevance: audit extreme forecasts and dependencies between pace, efficiency, and game state. Treat the title as a historically situated diagnosis, not a permanent hard floor on predicted totals. This is a worked modeling critique, not a controlled betting-return experiment.

### R6. Bart Torvik — T-Rank FAQ

[Methodology](https://adamcwisports.blogspot.com/p/every-possession-counts.html), undated evolving page, accessed December 29, 2026. College basketball; free article.

Explains opponent- and venue-adjusted offensive/defensive efficiency with equations and worked examples. Ratings must be calculated iteratively because changing one team's strength changes the interpretation of opponents' results. The page also explains converting efficiencies into an overall rating.

Relevance: a concrete efficiency baseline. Any historical recreation must use only games available at the prediction date; fitting the entire season and calling the resulting ratings pregame features would leak future results. The FAQ documents its own approach, not the exact current KenPom algorithm.

### R7. Michael Beuoy / Inpredictable — Detailed Per Possession Statistics Now Available

[Article](https://www.inpredictable.com/2015/04/detailed-per-possession-statistics-now.html?m=0), April 5, 2015. NBA; free research article.

Separates offensive and defensive pace/efficiency by possession origin: made basket, defensive rebound, or turnover. Historical league averages differ meaningfully across those starts. The article notes that its turnover category combines live- and dead-ball turnovers and that technical free throws are excluded from its possession subdivision.

Relevance: possession start type can affect both duration and scoring, motivating joint modeling. Re-estimate for college basketball, distinguish turnover types where evidence supports it, and explicitly preserve technical scoring in our own simulation. Do not import NBA constants or its scoring exclusions blindly.

### R8. Alex Bartlett — Circles Off #155

[WNBA Betting with Alex Bartlett](https://www.betstamp.com/education/circles-off-episode-155-review-wnba-betting-with-alex-bartlett), May 24, 2024. WNBA; podcast/video and transcript.

- **27:15:** Offensive rating, defensive rating, possession count, and projected minutes form the basic structure.
- **28:50:** Player-level modeling and gathering information about player availability and condition.
- **33:04:** Four factors and lineup changes; discussion of position-dependent defensive impact.

Relevance: a second practitioner description of the same framework, plus a bridge to player-conditioned models. League-specific player effects and claims about market reactions require independent college-basketball tests.

### R9. Rufus Peabody / Unabated — Building NCAA Basketball Power Rankings and a Bracket Simulator

[Article](https://unabated.com/post/building-a-march-madness-bracket-simulator), listed March 6, 2026 on Unabated's CBB page. College basketball; free article.

Discusses combining public ratings, converting projected margins to win probabilities, and simulating changing team-strength uncertainty across tournament rounds. Highlights that large apparent futures edges may merely propagate errors in individual-game ratings. Provides historical distribution/logistic approximations, while acknowledging that variance can depend on the total and spread.

Relevance: distinguishes an expected score from a probability distribution suitable for winner or threshold contracts. Refit/calibrate distributions on our chronological training data rather than copying published constants. This is a framework, not a complete possession model.

### R10. Ken Pomeroy — 2016 preseason ratings

[Article](https://kenpom.com/blog/2016-preseason-ratings/), October 27, 2015. College basketball; free methodology article.

Pomeroy reports that head-coach history was more useful for his preseason tempo predictions than program history. He used regression toward the mean when a new coach lacked a head-coaching record.

Relevance: a candidate hierarchical prior for coaching changes. Our seven bulk datasets do not supply an audited coach-history table, so this is an extension requiring additional data. Its historical efficacy must be retested under current roster turnover.

### R11. VSiN — An efficient road to basketball handicapping success

[Tutorial](https://vsin.com/how-to-bet/tutorial-an-efficient-road-to-basketball-handicapping-success/). NBA and college basketball; public introductory article.

Introduces possession-based evaluation and points readers toward offensive/defensive efficiency and opponent-adjusted college tempo. Useful as a plain-language bridge between analytics and betting, but less detailed than the research above.

Relevance: orientation for collaborators new to the project. Box-score possession formulas are approximations; NBA and college free-throw multipliers should not be treated as interchangeable exact counts.

## Synthesis and proposed experiments

These are our research proposals, not findings established by the sources:

| Hypothesis | Proposed comparison |
| --- | --- |
| Opponent-adjusted pace improves on raw team averages | Rolling league mean vs rolling team averages vs regularized two-team pace effects |
| Offensive and defensive timing contain distinct signal | Aggregate pace baseline vs separately validated offensive/defensive duration effects |
| Duration and scoring are dependent | Independent duration/points draws vs shared state and correlated game effects |
| Endgame strategy changes the distribution | Constant-rate forecast vs clock/score/foul-conditioned transitions |
| Players improve forecasts beyond team strength | Team/state model vs regularized player effects on identical eligible games/stints |
| Better basketball forecasts can produce better prices | Calibrated forecasts vs timestamp-matched market prices, only after quote data exists |

The core distinction is between **how many opportunities occur**, **what happens during an opportunity**, and **how the current state changes both**. A scalar pace/PPP model is a diagnostic benchmark. The intended model is a conditional simulation whose pace and PPP summaries emerge from simulated game paths.

Older research informs architecture, not current coefficients. None of these sources alone establishes a tradable edge. See the [implementation and evaluation plan](../modeling/pace_model_plan.md) for the specific data gates and experiments.
