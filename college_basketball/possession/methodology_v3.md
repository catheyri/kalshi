# Version 3 validation contract

The engine estimates game-level pace from NCAA-derived event facts. Passing automated checks means the records support a count under documented assumptions; it is not video-verified accuracy. Basketball code, data and dependencies remain separate from golf.

Inputs are original event IDs, teams, player descriptions, types/results, shot values, clocks and periods. Provider possession labels, FT-trip IDs, and-one flags, rebuilt scores and possession lengths are not reconstruction inputs. Raw Parquet files remain unchanged; repairs retain source IDs and explanations.

The complete event graph preserves every live/scoring action and every feasible control/count state. It accepts only one per-team count vector per period. Search limits fail closed. Raw event clocks remain available alongside any bounded action-clock adjustment. A representative path is not uniquely observed chronology.

## Fouls and control

Preparation groups numbered FTs, and-ones and narrowly evidenced nullified-FT lane violations. Ordinary technical FTs preserve the point of interruption; contact/flagrant penalties can also award the ball. A retained-ball award resolves control before its neutral FT administration. Matching must account for every explicit special award and recorded trip. Equal opposing penalties cancel only in a demonstrated common stoppage. Statistical technical turnovers remain in raw statistics without creating live possession endings. A narrowly identified individual technical turnover may also represent a live transfer when independent preceding control and the next opposing offense support it; both interpretations remain in the search.

A uniquely supported ordinary or retained-ball foul award can establish opponent control **at or before the award**, even without a statistical turnover row. No turnover statistic or exact missing boundary time is invented. An awarding foul must precede its own FT administration. In-flight basket retention requires the same canonical clock; a later basket after a stopped clock cannot receive that interpretation merely because it is nearby.

Named live rebounds can establish control before a subsequent foul or held ball under narrowly checked causal conditions. At a shared clock, an ordinary nonshooting foul can also precede a new throw-in and the entire miss/rebound sequence; both phases remain in the graph. These repairs additionally require external live rebound totals and turnovers to match; held retention from established control or entitlement also requires both teams' steals to match. Post-basket entitlement requires more than five elapsed seconds, avoiding the statistical exception for near-instantaneous entitlement errors. The proofs depend on complete, correctly classified statistics, not on an assumption that the held-row team is the arrow winner. Global alternating-arrow inference is not enabled because the feeds can omit other arrow-consuming situations.

Explicit defensive deadball credits can resolve an ordinary final FT miss when they cannot be intermediate-FT, special-penalty or horn annotations. FG deadball awards require a unique compatible miss and no unresolved competing FT explanation. A nearby FT is considered resolved only when a distinct live rebound precedes the FG without intervening live play.

Exact, uniquely matched ESPN event identities can corroborate a different clock. Repeated events require unambiguous anchors; no fuzzy matching or provider possession labels are used. Explicit shot-value descriptions can correct contradictory structured metadata, preserving both versions.

The scoring/foul phase constraint requires both sources to place a uniquely matched basket before that team's ordinary foul, plus ESPN's complete subsequent opponent FT sequence and matching NCAA attempts/results. NCAA FT rows can be entered out of administration order. The abbreviated `cross_source_scoring_foul_phase` evidence text should be read with this distinction: it does not require NCAA's FT row order to reproduce the entire ESPN phase order.

## Count certificates

When preparation is unambiguous but complete chronology fails, each period can use a complete graph or two event-accounting identities: ordinary attempts/live turnovers minus offensive rebounds, and ordinary made endings/live turnovers/opposing defensive rebounds. Compound and-one/lane awards count once. Technical and retained FT administrations do not add ordinary terminal attempts.

Explicit miss/foul/deadball resolutions, retained baskets and unfinished period control require additional accounting. The ledger preserves alternative adjustments and control correlations, rejects ambiguous count vectors, and prevents reusing a source miss. Box/provider possession estimates cannot select a result.

Certificates additionally require both teams' original live offensive and defensive rebound totals to match external boxes. They certify scalar counts only. Legacy diagnostic possession rows **must never be used as reconstructed timelines**, even when the game passes the pace gate. Exports distinguish game eligibility from row eligibility and diagnostic status.

The graph and ledger share preparation and some control rules. Agreement is corroboration, not fully independent ground truth. Calibration and targeted counterexample review are reported separately.

## External gates

Every approved game must conserve points, match both teams' scoring to the box and completed-game schedule, reconcile FGA/FGM/3PA/3PM/FTA/FTM/turnovers, and pass identity, period, duration-accounting and per-period balance checks. Missing references remain failures in evaluation denominators.

Archived reference errors can be reconciled against a separately cached, content-verified ESPN summary with exact game/team/date/final-score identity and complete athlete/core-stat checks. A turnover reference correction needs the actual athlete sum and explicit team-turnover component; an aggregate already including the team component is never incremented. Original totals, source conflicts, certificates and input hashes remain in the report. This changes a reference, not the NCAA event facts or possession count.

Provider possession totals and `FGA - OREB + TO + 0.475 * FTA` are diagnostics, not targets. Version 3 requires provider period and scored-point completeness. Agreement within two possessions per 40 with at least one complete provider passes; other disagreement remains a warning. All complete providers differing by more than two, or the box approximation differing by more than five, withholds the game.

Reference-only blockers can be overridden only when a complete graph and the separate ledger agree exactly on both team counts and both teams' live rebounds match the box. Score, core-stat, preparation and count-ambiguity failures cannot be overridden. **These reference gates differ from version 2**, which required agreement with every available provider; coverage gains must not be attributed solely to parser repairs.

A narrowly supported unadministered ordinary technical marker requires every actual FT trip in that period to have a unique supporting award, no associated unresolved turnover, and exact external FTA/FTM/scoring reconciliation. An associated individual turnover additionally needs an explicit corroborated-live or independently supported live/statistical interpretation proof and a complete count-invariant event graph; the ledger abstains. Missing control proof stays blocked. The administration warning remains, and no missing FT is invented. Contact/flagrant markers do not qualify.

## Output limits

`pace_per_40 = 40 * mean(team possession counts) / game_minutes`, with 20-minute halves and five-minute overtimes. Failed games have null approved pace. Duration coverage checks accounting, not shot-clock timing. Lineups and exact possession durations need separate validation.

Season, special-foul and overtime coverage expose remaining selection bias. Feeds may share scorer errors. Unresolved cases need stronger evidence or reconstruction rules; a coverage target does not justify choosing a convenient count.
