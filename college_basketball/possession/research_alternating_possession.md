# Alternating-possession evidence audit

Date: 2026-12-29. Development cohort: the 1,671 games in `v3_known_results.json` with engine hash `5a5fbebccb21`. No fresh holdout games were inspected.

## Decision

Do not use opening-jump parity plus recorded held balls as a certified possession-count constraint. These feeds do not certify that every alternating-possession use was logged. A missing administrative use can reverse the inferred winner without changing a field-goal, rebound, free-throw, or turnover box total. Agreement with a later known winner establishes parity, not completeness: two omitted uses can cancel.

Explicit local awards remain useful. Independently reported ESPN winners and NCAA named-rebound evidence avoid this global assumption. A future arrow tracker can diagnose discrepancies, but its predictions must not create exact pace certificates without stronger source coverage.

## Rule requirements

Rule 6-3 sets the initial arrow against the team obtaining initial control, not necessarily the first jumper touching the ball. Overtime starts a new jump sequence. Second-half possession belongs to the team entitled at the first-half end; changing basket direction does not itself change the entitled team. An ended alternating throw-in or specified throwing-team violation reverses the arrow. A foul before completion does not necessarily consume the opportunity.

Rule 6-4 also uses the arrow for uncertain or simultaneous out-of-bounds decisions, specified free-throw violations, lodged balls, some technical-foul situations without control, and certain dead balls or inadvertent whistles without control. Held-ball markers alone are insufficient. [2025–26 NCAA Men's Basketball Rules, printed pages 74–75, Rule 6-3 and 6-4](https://ncaa.soutronglobal.net/Public/Default/en-US/RecordView/Index/58437).

Table-crew guidance distinguishes an ended throw-in from fouls or kicked/fisted balls before completion. Those distinctions require the administration sequence. The game clock stops on the whistle and restarts on a legal inbound touch; elapsed clock between an ordinary foul and a basket therefore supports separate live phases unless another source corroborates clock error. [2025–26 NCAA Table Crew Reference Sheet, page 1](https://ncaaorg.s3.amazonaws.com/championships/sports/basketball/rules/men/2025-26PRMBB_TableCrewReferenceSheet.pdf).

## Observed coverage

| NCAA marker in known cohort | Rows |
| --- | ---: |
| Held-ball jump | 2,187 |
| Lodged-ball jump | 61 |
| Out-of-bounds jump | 16 |
| Won opening/repeated jump | 1,777 |
| Lost opening/repeated jump | 1,777 |

Neither feed has a dedicated arrow-state column. Searching NCAA descriptions and ESPN raw text found no `inadvertent`, `alternat`, `simultan`, or double-violation markers. That does not establish that those situations never occurred. Throw-in starts, completion, and interruption phases are not systematically recorded.

## Stronger evidence

Prioritize explicit independent winners, official play-by-play containing throw-in administration, scorebook notes, or video around a disputed interval. Preserve the observed award and source location. Require agreement with existing explicit winners and keep horn-time awards separate from completed throw-ins.

A narrower statistical route is implemented in `held_control_evidence.py`. A named live rebound or actual turnover corroborated by a named opposing steal establishes control. A prior made basket, completed ordinary made FT award, or explicit live Team rebound can establish entitlement after the near-instantaneous exception is excluded. The helper uses more than five seconds as a conservative engineering guard for entitlement-only anchors; the manual does not specify a five-second threshold. It limits these proofs to thirty seconds with no intervening control event or unrelated whistle, and independently solves the prior bucket from every possible incoming state.

This conditional retention proof requires exact external per-team turnover, steal, offensive-rebound, and defensive-rebound reconciliation. It does not identify winners of unresolved loose-ball recoveries. Every held marker remains in the action stream, and an explicit conflicting winner blocks the proof. The underlying distinction between actual control, entitlement, and near-instantaneous errors comes from [NCAA Basketball Statistics Manual, Section 3 Article 2 and Section 4 Articles 1–2](https://s3.amazonaws.com/fs.ncaa.org/Docs/stats/Stats_Manuals/Basketball.pdf).
