# Interpretation of the stable-plus-drift experiment

The new model captured most of the original decay model's predictive benefit while assigning adaptation explicitly to team deviations. It improved on flat weights and was very close to the 30-day model on the follow-up 2026 comparison. See [the full report](report.md) and [implementation](README.md).

This note was written after evaluation. The configuration and selection were locked beforehand, and neither the old model nor the new selection was changed after seeing these results. Because 2026 had already informed the proposal, these results are follow-up evidence rather than a fresh holdout test.

## Selected model

- Constant latent season effects for teams, the league baseline and calendar/rotation coefficients; only their estimates update as evidence arrives.
- Additional team deviations initialized at zero, with **one possession of prior innovation standard deviation over 30 days**. This permits movement; it does not force a one-possession change each month.
- Team shrinkage **5** and prior-season carryover **50%**.
- The same combined training lane, context features, validated targets and conservative observation cutoff as the original comparison.

All four training/feature combinations selected the same drift standard deviation, shrinkage and carryover. For the selected family, 2025 validation MAE was 3.153 with no drift, 3.138 at monthly SD 0.5, **3.128 at SD 1**, and 3.163 at SD 2. A limited drift allowance improved validation performance, while the larger allowance worsened it. The stable prior parameters did not need to change across these best candidates.

## Accuracy

On the same **5,157 strict-label games** in the season ending 2026:

| Model | MAE, possessions per team |
| --- | ---: |
| Original flat weights | 3.166 |
| Stable season effects plus drift | **3.131** |
| Original 30-day decay | 3.127 |

The new model improved on flat weights by **0.035 possessions**, about **1.1%**, with a week-block improvement interval of **0.022–0.049**. Compared with 30-day decay, its error was **0.005 possessions higher**, with an interval for the difference of **−0.023 to +0.033**. That does not establish a meaningful accuracy advantage for either adaptive model. The original 30-day version remains the slightly better numerical result on this comparison.

## Does the movement look modest?

Across the 365 teams with at least ten strict comparison-season games, median absolute changes in the estimated drift component between the December–March checkpoints ranged from **0.284 to 0.509 possessions**. By late March, the median absolute deviation from the fitted stable team component was **0.800 possessions**, and the 90th percentile was **1.888**. Both teams' deviations together contributed an average absolute **0.677 possessions** to strict-game forecasts.

These scales are consistent with meaningful but usually modest within-season adjustments. They remain model estimates: posterior movement combines new information about a team, genuine changes if present, and residual effects missing from the calendar/personnel model. They do not prove a coaching or player-development mechanism. The April checkpoint spans only eleven days and includes many teams whose seasons have ended; its small change should not be interpreted as a full month of unusually stable play.

The monthly SD of one is not a half-life. The model retains all eligible observations, and the static/calendar coefficients have no process variance. It also does not force deviations back toward zero: it permits persistent changes until the deviation resets at the next season boundary. The degree of drift is conditional on the chosen observation-noise scale and priors.

## Practical implication

Keep this as the structural candidate for subsequent work, alongside the 30-day benchmark. It gives us a stable season component and a separately inspectable team adjustment with nearly the same measured accuracy. Its formulation also gives a natural place to test whether roster, availability or coaching changes explain those adjustments.

The original artifact remains intact. The new historical artifact is saved separately, as of **2026-04-09**. Before promoting a current-season model, freeze a new evaluation window and compare both adaptive approaches using dated inputs. The next analysis should distinguish team-specific drift from missing calendar effects and make player changes directional, without choosing those changes on this already-inspected 2026 comparison.

## Verification

All **24 tests passed**, including the nine added state-model checks. At zero drift the filter reproduces the flat regression; with drift it matches an independently calculated batch Gaussian posterior. Both original benchmark forecasts reproduced their saved metrics to numerical precision. The exported model loaded through the existing prediction CLI. Existing v0 source/input hashes and new run/selection hashes were checked.
