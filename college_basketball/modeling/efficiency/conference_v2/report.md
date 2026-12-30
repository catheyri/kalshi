# Conference-only correction: fresh pilot

**Implemented, but not promoted. Confirmation remains pending.** The candidate applies the existing correction only to nonneutral same-conference matchups and preserves v0 everywhere else.

The 2026-12-28 through 2026-12-30 source snapshot supplies **66 in-scope completed games**, including **14 corrected games**. All 52 other PPP and score forecasts are exactly equal to v0. No games through December 27 were reused as fresh evidence.

| Population | Games | v0 margin MAE | Hybrid margin MAE | v0 bias | Hybrid bias |
|---|---:|---:|---:|---:|---:|
| All | 66 | 11.409 | 11.361 | -3.534 | -4.400 |
| Corrected conference home games | 14 | 9.890 | 9.666 | +1.864 | -2.223 |
| Unchanged games | 52 | 11.818 | 11.818 | -4.987 | -4.987 |

The corrected-game MAE point estimate improves; absolute margin bias increases. There is only one UTC calendar-week block, so a meaningful week-bootstrap interval cannot be estimated. Confidence limits are null rather than a misleading zero-width interval. This is a pilot, not confirmation of improved forecasting.

The fresh build processed 112 completed source-snapshot games, of which 66 have both conference affiliations. Possession labels are usable for 57 of the 66 in-scope games (51 strict and 6 estimated); all reconciled regulation scores remain evaluated. The build had no processing errors. There are 19 in-scope games not marked complete in the downloaded snapshot. Coverage is incomplete.

## Locked confirmation

The model and protocol were frozen at 2026-12-30T18:54:24.607309+00:00, before inspecting these new outcomes. The confirmation window is **2026-12-28 through 2027-02-07**, requiring at least **300 corrected games across 6 UTC weeks**. The calendar window, router, models, information cutoff and acceptance criteria remain unchanged after this pilot.

Promotion requires lower absolute corrected-game margin bias, no increase in corrected-game MAE, and a paired week-bootstrap MAE interval entirely below zero. Other predictions must stay exactly unchanged and aggregate margin MAE must not increase. Incomplete source coverage blocks promotion. Passing these tests only records eligibility; the runner does not automatically replace v0.

**As of 2026-12-30, the required confirmation evidence is not complete.** The available pilot does not justify changing the default. The snapshot builder and evaluator are ready for the fixed confirmation; no scheduled job was created.

See [implementation and commands](README.md), [locked protocol](protocol.json), [full comparison](results/pilot_20261230/comparison.json) and [decision](results/pilot_20261230/decision.json).
