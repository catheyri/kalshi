# Distribution shape and game-state findings

We can generate joint outcome distributions now, including non-normal empirical
alternatives. Historical evidence supports keeping a roughly Gaussian pregame
benchmark while treating late-game distributions as state-dependent, discrete
mixtures. The new code is research tooling; defaults are unchanged and no
prospective waiting period or collection automation was introduced.

## Pregame normality: a useful approximation with visible departures

The audit uses actual errors from the combined model's archived pregame forecasts,
standardized by each game's original predictive SD. The primary 2026 population
contains **5,713 games** with strict or estimated usable possession counts and
reconciled regulation scores. Missing-count games have no weight. Distribution
alternatives are fitted on 2025 and compared on 2026; both seasons were already
inspected in earlier work, so this is historical development evidence.

| Standardized 2026 errors | Total | Home margin | Normal reference |
|---|---:|---:|---:|
| Skew | 0.162 | 0.031 | 0 |
| 95% week-bootstrap skew interval | 0.101 to 0.232 | −0.023 to 0.090 | — |
| Excess kurtosis | −0.055 | 0.385 | 0 |
| 95% week-bootstrap kurtosis interval | −0.172 to 0.058 | 0.232 to 0.557 | — |
| Upper 3-SD exceedance | 0.280% | 0.298% | 0.135% |
| Lower 3-SD exceedance | 0.070% | 0.280% | 0.135% |
| Nominal 90% interval coverage | 89.32% | 90.11% | 90% |

Totals have modest right skew. Margin errors are nearly symmetric, but extreme
misses occur more often than a normal would suggest. The central fit is fairly
close; this does not establish reliable probabilities for extreme lines.

On 2026, total NLL changes from 4.21575 for the existing normal to 4.21342 for a
2025-fitted skew-normal. Margin NLL changes from 3.90167 to 3.89960 for a fitted
Student-t. These are small descriptive improvements, not a basis for replacing
all distributions with one winning family. The fitted margin t has about 16.45
degrees of freedom. The total t has about 63.79, much closer to normal.

[Normality plots](results/distribution_shape.png) ·
[Full marginal diagnostics](results/distribution_shape.json)

## Halftime: do not assume a large blowout throttle

In the 67 primary 2026 games with an absolute halftime lead of at least 30 points,
mean possessions per team were **36.36 in the first half and 36.31 in the second**.
That is descriptive, with a small extreme-margin sample; it does not establish
that an individual leading team's tactics stay unchanged. Both opponents and
clock-stopping behavior determine the eventual possession count.

| Absolute halftime lead | Games | First-half possessions | Second-half possessions |
|---|---:|---:|---:|
| 0–5 | 2,279 | 33.50 | 34.21 |
| 6–10 | 1,567 | 33.46 | 34.28 |
| 11–19 | 1,419 | 33.82 | 34.65 |
| 20–29 | 381 | 34.74 | 35.52 |
| 30+ | 67 | 36.36 | 36.31 |

The fitted halftime update uses pregame pace/PPP and observed first-half pace and
shooting surprises, with fixed margin/lead features. It predicts **second-half**
pace and efficiency rather than inserting observed first-half data into a pregame
forecast. Coefficients fit 2025 only; the table below evaluates 2026.

| Second-half target MAE | Pregame extrapolation | Halftime observations | Plus margin-state features |
|---|---:|---:|---:|
| Possessions per team | 2.166 | 2.098 | 2.098 |
| Total points | 9.520 | 8.953 | 8.953 |
| Home margin | 7.173 | 7.051 | 7.037 |

Most of the gain comes from updating on the observed first half, not a large
additional absolute-margin effect. For 30+ leads, pace MAE changes from 2.287 to
2.030, but that subgroup has only 67 games. No causal strategy interpretation or
hard-coded slowdown follows from these regressions. The plug-in point evaluation
is distinct from the empirical joint residual-draw illustration.

[Halftime metrics](results/halftime.json)

## Late-game behavior changes sharply

The three-season builder retains **632,258 cross-checked windows** from 16,588 of
17,242 in-scope games (96.2% have at least one usable window). This is 91.7% of
all 689,680 planned windows. The often-higher 99.66% figure is conditional on
periods that already passed source checks; it is not full-schedule coverage.
For 2026 modeling, 5,686 of 5,713 primary games have usable second-half windows.
A conflicting window is removed locally; a broken half does not erase its other
half. This adds score/clock checks, not a certification of possession ownership,
individual duration or real-time feed availability.

The following rates are from 2026 windows in the **last minute**, grouped by lead
at the start of each 15-second window. Rates combine both teams and use elapsed
game-clock time, not wall time. These are conditional associations; a game can
move between lead groups as it unfolds.

| Starting lead | Games contributing | Points / clock minute | FTA / clock minute |
|---|---:|---:|---:|
| Tied | 423 | 3.44 | 1.38 |
| 1–3 | 1,621 | 6.14 | 4.12 |
| 4–8 | 1,986 | **9.85** | **7.24** |
| 9–15 | 1,888 | 6.43 | 3.65 |
| 16+ | 1,876 | 3.79 | 1.31 |

For a 4–8 point lead with 2–4 minutes left, the comparable rates are 3.68 points
and 1.43 FTA per clock minute. In the final minute, trailing-team foul events
rise to 3.08 per minute versus 0.91 for the leader. The trailing team's three-point
share is 56.2%, versus 21.7% for the leader. That pattern is consistent with
chasing and deliberate fouling, but the source does not independently label intent.

This explains why “the leader slows down” cannot be translated directly into
“remaining totals fall.” Using more time on ordinary offense and scoring more
points during clock-stopped free throws can occur in the same game.

[Behavior plots](results/state_trends.png) · [All rate groups](results/state_trends.json) ·
[Source/coverage audit](results/window_audit.json)

## A running conditional-distribution benchmark

The new continuation simulator samples remaining integer scoring, free-throw and
foul outcomes from 2025 games matched on the current clock, pregame pace/PPP,
current score, first-half pace surprise and already-observed foul/FTA activity.
No final outcome or provider intentional-foul label enters the matching features.
It returns correlated total/margin samples and support diagnostics. It can be
called again with an updated state; it is not connected to an automated live feed.

Here is the 2026 historical replay. The comparator uses the same clock and
pregame context but omits the observed game-state features. This comparison
isolates the additional state information rather than giving the candidate a
richer distribution family alone.

| Time remaining | Games | Remaining-total MAE: comparator → state | Total CRPS: comparator → state |
|---|---:|---:|---:|
| Halftime | 5,655 | 9.145 → 9.234 | 6.481 → 6.551 |
| 5:00 | 5,683 | 5.114 → 5.035 | 3.634 → 3.578 |
| 2:00 | 5,682 | 3.892 → 3.590 | 2.761 → 2.554 |
| 1:00 | 5,683 | **3.222 → 2.831** | **2.269 → 1.994** |
| 0:30 | 5,683 | 2.463 → 2.054 | 1.684 → 1.406 |
| 0:15 | 5,684 | 1.748 → 1.453 | 1.109 → 0.909 |

At 1:00, the paired week-bootstrap 95% interval for total CRPS change is
−0.308 to −0.246. Remaining-margin improvements are much smaller. At 0:15,
margin MAE actually worsens from 0.942 to 1.016 even though margin CRPS improves.
The matching approach **underperforms at halftime**. Do not promote it as a
universal replacement for the separately fitted halftime update or assume all
live spread estimates improve. Integer central intervals overcover near the horn;
nominal 90% coverage around 93–97% is not exact calibration.

A 75–70 hypothetical state with 1:00 left produces a right-skewed regulation
remainder distribution. Adding an illustrative empirical overtime branch for
regulation ties creates a separate long right tail. These distributions are
visibly different from a single bell curve.

[Replay metrics and intervals](results/state_replay.json) ·
[Illustrative distributions](results/scenario_distributions.png) ·
[Simulation summaries](results/scenario_examples.json)

## What remains before a complete live simulator

The benchmark learns the outcome consequences of fouling but does not execute
an explicit foul policy and legal possession sequence. It cannot yet price a
pending one-and-one, identify the ball's owner or shot-clock age, or condition on
timeouts and individual shooters. It deliberately returns **no fine-clock
possession count**; shot attempts are not substituted for possessions. The current
checkpoint interface supports selected clocks, rejects pending free throws, and
must not be described as a completed event-by-event live betting engine.

The next implementation should learn coupled duration and event hazards, with
separate ordinary offense, protecting/chasing and foul-cycle behavior. It needs
explicit bonus/FT, rebound, turnover, possession-retention, clock-reset and overtime
transitions. Preserve uncertainty on ambiguous stretches and replay causal event
prefixes against historical outcomes. The [implementation notes](README.md) describe
those inputs and transitions. Historical testing can continue immediately using
the existing seasons; no multiweek prospective waiting requirement is imposed.
