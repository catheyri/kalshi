# Stronger market anchoring and live tail calibration

**Promoted: full joint market anchoring for totals only.** Winner and margin forecasts retain their half-weight anchors. No alternative distribution is promoted. This follows a locked 1,000-game development / 800-game evaluation study, with all 1,800 games outside the previous market-prior sample. Both stages' choices were frozen before either evaluation period was scored.

The user's suggested four-minute betting cutoff defines the primary research window: pregame through at least 4:00 remaining in regulation. Two-minute states are diagnostics. No trading rule or forecast cutoff is installed. All earlier forecasts still simulate late fouls and overtime. Further very-late/OT engine development is deprioritized.

## Stronger anchoring

Weights are fractions of the fitted per-game PPP adjustment, not blends of output probabilities. Development selected 100% winner, 100% joint-total and 75% joint-margin weights. The table compares those fixed choices with the incumbent 50% weights. Lower loss is better; each game receives equal weight after averaging its available primary checkpoints.

| Target / selected weight | March–April 2026, 200 games: incumbent → candidate | November–December 2026, 600 games: incumbent → candidate | Pooled 800 games | Decision |
|---|---:|---:|---:|---|
| Winner Brier / 100% | 0.135108 → 0.135377 | 0.127470 → 0.125722 | 0.129379 → 0.128136 | Retain 50% |
| Total CRPS / 100% | 6.384486 → 6.284239 | 6.463838 → 6.423523 | 6.444000 → 6.388702 | **Promote 100%** |
| Margin CRPS / 75% | 4.309149 → 4.313851 | 4.760731 → 4.710009 | 4.647835 → 4.610970 | Retain 50% |

The total improvement is modest but repeats: pooled change **−0.05530**, game-bootstrap 95% CI **[−0.10326, −0.00920]**, week-bootstrap CI **[−0.09332, −0.01743]**. All checkpoint guardrails pass. On the 738 games with total quotes, change is −0.06113. Ordinary total-contract Brier improves 0.163202 → 0.160896. These are probability scores at historical contract thresholds, not executable live-price or profit comparisons.

Full winner anchoring has an uncertain pooled benefit: game CI [−0.003188, +0.000689], with slight March–April deterioration. The 75% margin candidate improves pooled CRPS with an interval below zero, but its March–April change is +0.00470. That is a small regression, not proof of harm, but it fails the prespecified requirement to improve in both periods. Neither gets promoted by substituting a favorable holdout result for the development selection.

![All fixed anchor weights](anchor_weights.png)

Most total gains occur early. Pregame CRPS improves **9.4074 → 9.2313**, first-half 10:00 **8.2768 → 8.1625**, and halftime **6.9248 → 6.8780**. Halftime bias moves **+0.347 → −0.244 points**. Near the cutoff, CRPS slightly worsens **4.0429 → 4.0522**, within the locked 0.10 guardrail; bias moves −0.791 → −0.952. Thus the promotion is an average early/midgame improvement, not a claim that every state improves. The two-minute diagnostic is essentially unchanged, 3.4369 → 3.4356; no new OT-state sample was used.

## Tail calibration after the selected anchors

The baseline here is the **empirical event simulator**, which already has skew, integer scores, late fouls and overtime. It is not a normal distribution. The normal, Student-t and skew-normal controls share a development-fitted underlying continuous residual mean and variance, separately by target and phase. This distinguishes bias/dispersion correction from additional shape. Legal-score rounding/truncation can make the final discrete moments differ.

The earlier 695 development games fit calibrators; the later 305 select the family. The anchor choice used all 1,000 development games, so this is an inner calibration-validation split, not a separate anchor holdout. Fixed algorithms were refit on development before evaluation. Development selected **native totals** and **Student-t margins**, retaining each target's selected anchor even when its later standalone promotion gate failed.

Primary tail Brier averages the 1%, 5% and 10% lower/upper events, at identical native-simulator thresholds for every family and on all eligible games. It does not select only games that subsequently landed in the tails.

| Pooled tail Brier, 800 games | Native selected anchor | Recalibrated normal | Student-t | Skew-normal |
|---|---:|---:|---:|---:|
| Total, full anchor | **0.0476611** | 0.0480874 | 0.0477346 | 0.0479133 |
| Margin, 75% anchor | **0.0453156** | 0.0453646 | 0.0453695 | 0.0453815 |

Native totals beat the alternatives in both evaluation periods. They also improve total tail Brier versus the old half-anchor simulator, **0.0478782 → 0.0476611**, with game CI for the change [−0.000412, −0.000025]. That gain comes from stronger anchoring, not a newly imposed distribution. The most extreme 1% events alone do not improve: Brier is 0.0106022 → 0.0106145. Do not generalize the six-threshold result to every tail severity.

The selected Student-t margin calibration improves March–April tail Brier by −0.000236, but worsens November–December by +0.000151 versus the same-anchor native simulator. Pooled change is +0.000054, game CI [−0.000144, +0.000270]. The complete 75%-anchor-plus-t combination improves versus the old 50% head by −0.000195, but the game interval still crosses zero. It therefore fails promotion. Ordinary spread Brier also worsens versus the selected native margin, 0.163556 → 0.165302.

Student-t provides **no demonstrated shape advantage over the matched normal**: pooled tail-Brier difference +0.00000494, game CI [−0.00000210, +0.00001157]. Its fitted margin degrees of freedom are roughly 61–80, close to normal. The development adjustment was primarily narrower uncertainty—scale factors 0.78 pregame, 0.82 in H1, 0.88 at halftime and 0.97 in H2—not materially heavier tails.

## Why attractive tail counts are not enough to promote the whole update

The count matches can be real and informative. Pregame margin extremes are a clear example: **3 observed games** across the two approximately 1% tails, versus **16.5 native expectations**, **2.7 Student-t**, and **2.2 normal**. Calibrating the spread helps those pregame counts, with little evidence that Student-t shape is the reason.

But the same fitted approach moves halftime margin expectations in the wrong direction: **21 observed extreme margins**, versus **16.7 native**, **8.2 Student-t**, and **7.6 normal**. Each phase was fitted separately; the halftime fit still did not transfer well to the reserved periods. The corresponding lower/upper observed-count bootstrap ranges are 7–20 and 3–14 games, so these small counts remain uncertain.

For pregame total extremes, native expectations are already close: **8.9 low / 7.7 high** versus **9 / 7 observed**. Skew-normal is closer than normal at some halftime total thresholds, but loses the aggregate proper-score comparison. A good count match at one threshold or phase does not establish better probabilities across all cases.

![Expected and observed extreme outcomes](tail_calibration.png)

The earlier attractive regulation-pregame tail findings remain valid evidence for that model and population. This study changes the baseline to market-conditioned, overtime-inclusive event simulations and follows forecasts throughout the game. The conclusions need not be identical. A future pregame-only margin-dispersion test is a reasonable hypothesis; these now-inspected slices cannot themselves serve as its fresh confirmation. No phase-specific rescue rule was selected after these results.

## Runtime and verification

Release `cbb-defaults-2026-12-31-strong-total-anchor` changes the supplied-price `market-live` route only: winner-half, total-full, margin-half. Without a total quote, the total head uses the full winner-only shift, while winner and margin retain half shifts. Combined pregame priors, fitted V2 weights, cached unconditioned forecasts and raw-efficiency-update-off remain unchanged.

Output schema 2 exposes separate target priors and probabilities. **`joint_reference` contains the old coherent half-anchor total/margin paths and joint cells**; it is not a joint distribution spanning the promoted total and retained margin. Old top-level joint cells are absent from the new default to avoid that implication. `heads_reconciled` remains false. Historical half-anchor golden fixtures remain tested through an explicit comparison mode.

The same fixed total prior continues after four minutes, with `within_primary_validation_window: false`; this preserves a fixed pregame anchor and does not install a betting ban or claim new post-cutoff/OT-state evidence. An eventual execution policy can reject new bets outside the selected window.

- **19 portable runtime tests pass**, including exact fitted-shift and path/distribution parity at eight frozen states across two games, missing-total fallback, initial possession mixing, quote timing/identity, unchanged old half paths, integer-line pushes and correctly labeled joint-reference cells.
- **Six study tests pass** for weight/path parity, legal marginal support, CDF/quantile agreement, matched continuous moments, future-label isolation and sample/cutoff integrity.
- A clean temporary copy of the three runtime module folders, with no ignored data directory, successfully forecasts four pregame/halftime cases.
- All 1,800 games reconcile FGA and FTA with official boxes. Ten primitive point-label discrepancies follow the existing official-score authority. Usable checkpoints are retained; the pre-cutoff window covers 726/800 evaluation games and halftime 799/800.
- No market targets fell outside the fitted winner bracket. Forty-two games flag Monte Carlo probability reversals; they remain included. Median absolute winner fitting error is 0.27 percentage points, with 95th percentile 1.10 points.

The [full tables](evidence_tables.md), [locked choices](results/all_choices_locked.json), [promotion record](results/promotion.json), [audit](results/audit.json) and [reproduction instructions](README.md) preserve the evidence. These are holdouts from the new fits within previously studied historical seasons, not pristine prospective observations. Recorded trade timestamps do not establish actual receipt times or executable bid/ask fills.
