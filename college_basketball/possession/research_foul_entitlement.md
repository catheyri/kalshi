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
