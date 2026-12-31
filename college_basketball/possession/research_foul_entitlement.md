# Ordinary fouls, entitlement and absent turnover records

Primary reference: [NCAA Basketball Statisticians' Manual](https://s3.amazonaws.com/fs.ncaa.org/Docs/stats/Stats_Manuals/Basketball.pdf), Section 4 Articles 1–2 and A.R. 5 (printed pp. 8–9).

Entitlement is sufficient for a statistical turnover; physical receipt of an inbound is unnecessary. An exception applies when entitlement is unclear or the error occurs approximately as entitlement begins. A.R. 5 distinguishes fouls before, after, or simultaneous with a made basket: a clearly later foul can incur a turnover. There is no general exemption lasting 25 seconds after a basket.

## Observed cases

- `401604369`, first half: King FGM at 17:28; King Jordan Akal draws ETSU Jaden Seymour's ordinary personal foul at 17:20; King shoots next at 17:07. No ETSU turnover is recorded between those actions.
- `401724929`, second half: Virginia Tech Patrick Wessler FGM at 17:21; Clemson Viktor Lakhin personal foul / VT Ben Hammond foul-drawn at 16:56; VT Ben Burnham turnover at 16:35. No Clemson turnover is recorded after the basket.

Those timelines do not establish a retained-basket interpretation. A timestamp/source omission is possible. The existing exact-count path cannot assume the fouling team never had a possession simply because its box lacks a turnover.

## Implemented inference and limits

A unique ordinary foul and identified opponent beneficiary can establish an observed award without inserting a statistical turnover. Version 3 permits a previously missing control ending only when the preceding live bucket positively establishes the fouler's ownership across all feasible incoming states. An optional held-ball or basket-retention interpretation cannot establish that ownership.

Within a clock bucket, an ordinary award cannot invent another transfer after a preceding ending. Explicit retained-ball penalties are different: the penalty itself awards possession. A narrowly evidenced live defensive rebound followed by an explicit loose-ball foul can also establish actual control before an ordinary award. Matched awarding fouls must precede their own free throws.

These rules preserve points and raw statistics but do not establish the exact missing boundary time. The complete graph still needs one count vector, and the external scoring/statistic gates still apply. Source feeds can share errors; see [the validation contract](methodology_v3.md) for the count certificate and reference-gate limits.

## V3.1 source-conflict check

Kent State–James Madison (`401574579`, 2023-11-09) was accepted by v3's conditional count ledger but fails a stronger local contradiction check. In the first half, Kent's missed shot at 11:13 is followed at 11:11 by a James Madison ordinary foul drawn by Kent and a James Madison defensive dead-ball credit. Kent shoots again at 11:05 without an intervening recorded control ending. The [home school's official play-by-play](https://kentstatesports.com/sports/mens-basketball/stats/2023/james-madison/boxscore/8571) repeats the James Madison dead-ball credit and foul at 11:11; it does not resolve the discrepancy.

NCAA Statistics Manual Section 3 Article 1(c) assigns a non-horn dead-ball rebound to the team entitled to the throw-in/free throw. The mixed records therefore cannot support a uniquely justified extra possession merely because global accounting totals balance. V3.1 excludes this narrow contradictory pattern, preserving every raw event. A recorded turnover or other live phase prevents this automatic conflict classification; competing FT/special administration also remains a separate case. Independent scorer clarification or video would be needed to resolve the example.

## V3.1 pre-freeze count-certificate counterexample

The broader certificate review found another substantive problem in Brown–Penn (`401721744`). In the first half, Penn's made three (event 57), Brown's ordinary loose-ball foul (58), and a foul drawn by the same Penn scorer (59) share 13:42. Penn shoots again at 13:34 (60). The known3 development engine's complete graph failed there, but its accounting fallback accepted Brown 33 / Penn 33 for the half.

Independent read-only probes preserved all events and statistics while exposing an omitted retained-basket interpretation, which permits a complete graph at **Brown 33 / Penn 32**. Requiring the final Brown shot (242, explicitly from a turnover) to follow Penn's turnover (244) leaves that counterexample intact. The old 33/33 certificate was therefore unsupported, rather than merely imprecise about timing.

An additional experimental kernel branch produced 34/33 by inventing an immediate opponent possession between the basket and foul. That branch was rejected: bare inbound entitlement at the same rounded clock is not independent evidence of another offensive possession. The manual's Section 4 Article 2 and A.R. 5 distinguish clearly later contact from approximately simultaneous contact, for which a statistical turnover is not charged. That exception does not itself establish a new possession. Production retains the existing requirement for independently established control before an ordinary foul can supply an extra ending; no arbitrary same-clock possession is added.

Same-player identity cannot by itself establish that a foul occurred during the shooting motion. The NCAA's [February 2023 interpretations, section I](https://ncaaorg.s3.amazonaws.com/championships/sports/basketball/rules/men/2022-23PRMBB_PostClinicInterpsandCasePlays.pdf) distinguish an airborne shooter through the return to the floor. The event feed does not record release, landing, whistle and basket-entry order. This supports retaining the source-supported nonshooting-foul phases; it does not by itself establish the actual chronology.

The development finding requires broader optional basket-retention modeling, including same-scorer and multiple-foul associations, and exclusion from conditional ledger certification until the supported phases can be evaluated. Global agreement between attempt and endpoint formulas does not establish completeness of the phase assumptions used by both.
