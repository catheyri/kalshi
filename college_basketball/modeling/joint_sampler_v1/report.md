# Empirical joint sampler versus normal and parametric alternatives

**The empirical sampler is competitive for ordinary joint total/spread probabilities, but it does not clearly beat the hybrid skew-total / Student-t-margin alternative on the tails. Defaults remain unchanged.** Its historical paired dependence adds little beyond an ordinary Gaussian copula with the same empirical marginals.

## What the earlier matching counts mean

The matching counts were real calibration evidence. Across 5,713 games, 25 margin outcomes fell beyond the normal model’s two 0.1% thresholds; normal expected 11.4 and Student-t expected 24.8. The week-bootstrap interval for the observed rate corresponds to roughly 16–36 events. At the upper-total 1% threshold, 78 occurred, normal expected 57.2 and skew-normal expected 78.1; the corresponding rate interval is roughly 64–92 events. These are bootstrap intervals for historical event rates, expressed as counts in this sample, not prediction intervals for the next season.

Thus normal is too thin in these particular marginal tails. The uncertainty is the exact size and transferability of the correction, not whether those count matches are meaningful. A confidence interval can exclude the old event rate while the paired score interval still includes zero: plausible rates between the old and new predictions can favor a smaller adjustment. Moreover, a total or margin tail being calibrated separately does not establish their probability of occurring together.

At standardized thresholds the per-game probabilities vary little, so aggregate counts capture much of the marginal calibration signal. For actual line pairs, probabilities vary with forecast scale and dependence. This study therefore also scores every game’s four possible total/spread outcomes and includes dependence controls. No model was evaluated only on games that happened to be surprising.

## Locked design

The donor bank contains all 5,708 eligible 2025 games. Each paired home/away residual is Cholesky-whitened by its archived pregame covariance, then the bank is recentered exactly as the existing empirical simulator. Each 2026 forecast recolors every donor row with its own covariance. Enumeration eliminates Monte Carlo error. The sampler reproduces the existing implementation under identical sampled donor indices to numerical precision.

All 5,713 eligible 2026 games are scored. These seasons were inspected previously, and the hybrid marginal choice was motivated by those earlier results. This is a fixed historical comparison, not a pristine holdout. Forecast center/covariance inputs are exactly the promoted combined p1e1u1 archives. The empirical bank retains its learned scale; frozen parametric location/scale fits can also change realized moments. These inputs do not imply identical final moments across families. No betting return, current-market or live/OT conclusion is claimed.

The standalone Student-t and skew-normal fits are **marginal** distributions, not complete joint models. Here they use the forecast-specific Gaussian copula in total/margin coordinates. The hybrid uses skew-normal totals and Student-t margins with that same copula. A multivariate Student-t copula with tail dependence has not been tested. The fitted-normal control distinguishes shape gains from location/scale adjustment.

The raw empirical candidate preserves donor pairs. A second candidate is the predeclared 95% empirical / 5% baseline-normal mixture, which gives probability beyond a finite donor bank. Its weight was never tuned. Two further controls have **identical mixed empirical marginals** but a Gaussian copula or independence. They isolate the value of paired dependence. No observed scored outcome had exactly zero probability in the raw empirical candidate in this sample.

Nine synthetic line pairs cross total offsets −15/0/+15 with margin offsets −10/0/+10 around each game’s forecast; all are rounded to half-points. Each pair has four outcomes. Tail partitions cross low/central/high total and margin at fixed normal thresholds, giving nine cells. Primary metrics are joint line log loss, the 5% nine-cell tail log loss, and marginal 5%/1% tail scores. The 1% and rarer joint partitions are diagnostics. Intervals use 2,500 paired calendar-week resamples across 23 weeks; they are exploratory and unadjusted for multiple comparisons.

## Joint probability scores

Log loss is lower when the model gives more probability to the outcome that actually occurs, with wrong confident forecasts penalized. Lower is better.

| Model | Joint line log loss | 5% tail-grid log loss | 1% tail-grid log loss |
|---|---:|---:|---:|
| Normal baseline | 1.103052 | 0.804647 | 0.256151 |
| Fitted normal | 1.103198 | 0.804555 | 0.256231 |
| Student-t marginals | 1.102873 | 0.804501 | 0.255680 |
| Skew-normal marginals | 1.102663 | 0.804871 | 0.256565 |
| Skew total / t margin | 1.102736 | 0.804088 | 0.255024 |
| Raw empirical pairs | 1.102381 | 0.805002 | 0.255290 |
| 95% empirical / 5% normal | 1.102393 | 0.804921 | 0.255242 |
| Empirical marginals + Gaussian copula | 1.102370 | 0.804781 | 0.255326 |
| Empirical marginals, independent | 1.102766 | 0.805246 | 0.255485 |

| Candidate / comparison | Joint-line log-loss change [95% CI] | 5% tail-grid change [95% CI] |
|---|---:|---:|
| Student-t marginals − Normal baseline | -0.000179 [-0.000622, +0.000214] | -0.000146 [-0.001007, +0.000675] |
| Skew-normal marginals − Normal baseline | -0.000389 [-0.000696, -0.000069] | +0.000224 [-0.000864, +0.001268] |
| Skew total / t margin − Normal baseline | -0.000316 [-0.000823, +0.000143] | -0.000559 [-0.001580, +0.000437] |
| Raw empirical pairs − Normal baseline | -0.000671 [-0.001436, +0.000149] | +0.000355 [-0.000683, +0.001339] |
| 95% empirical / 5% normal − Normal baseline | -0.000659 [-0.001385, +0.000120] | +0.000274 [-0.000712, +0.001209] |
| 95% empirical / 5% normal − Skew total / t margin | -0.000343 [-0.001141, +0.000371] | +0.000833 [-0.000060, +0.001760] |
| 95% empirical / 5% normal − Empirical marginals + Gaussian copula | +0.000023 [-0.000049, +0.000117] | +0.000139 [-0.000491, +0.000747] |
| 95% empirical / 5% normal − Empirical marginals, independent | -0.000373 [-0.000871, +0.000039] | -0.000325 [-0.001270, +0.000612] |

The 95% empirical mixture improves ordinary joint-line log loss by 0.000659 (about 0.060%) versus normal; its interval crosses zero. It is also not clearly better than the hybrid. Skew-normal marginals have a small joint-line improvement whose interval excludes zero, but they do worse on the more extreme tail grids. At the 5% tail grid the empirical mixture is slightly worse than both normal and hybrid; at 1%, the hybrid has the best point estimate among the primary candidates. No one family wins every objective.

Paired empirical dependence does not improve ordinary line scoring over a Gaussian copula with the same empirical marginals (change +0.000023). At the 1% tail grid it beats the independent-marginal control by −0.000242 [−0.000368, −0.000131], but it does not clearly beat the same-marginal Gaussian copula. This supports retaining dependence; it does not establish a need for the full paired empirical dependence structure.

## When both outcomes are extreme

Here “both extreme” means total is outside its central interval **and** margin is outside its central interval, in any of the four directions. The nominal level is per marginal tail, not the joint-event probability.

| Per-tail threshold | Observed both-extreme games | Normal expected | Hybrid expected | Empirical mixture expected |
|---|---:|---:|---:|---:|
| 5% | 49 | 58.130 | 61.849 | 64.138 |
| 1% | 2 | 2.414 | 3.448 | 1.546 |
| 0.1% | 0 | 0.027 | 0.080 | 0.001 |

The normal model expected about 58 simultaneous 5%-tail outcomes versus 49 observed; the empirical mixture expected 64. Matching individual tail counts would not have revealed this. At the 1% thresholds only two joint-extreme games occurred, and at 0.1% none occurred. Those samples cannot distinguish the joint-tail models reliably.

## Marginal tail counts, including the empirical sampler

| Tail | Observed | Normal | Student-t | Skew-normal | Hybrid | Empirical mixture |
|---|---:|---:|---:|---:|---:|---:|
| total_lower, 1% | 47 | 57.2 | 71.5 | 59.2 | 59.2 | 60.3 |
| total_upper, 1% | 78 | 57.2 | 70.7 | 78.1 | 78.1 | 80.4 |
| margin_lower, 1% | 70 | 57.2 | 67.1 | 40.3 | 67.1 | 60.3 |
| margin_upper, 1% | 74 | 57.1 | 69.7 | 76.2 | 69.7 | 83.9 |
| total_lower, 0.1% | 2 | 5.7 | 9.5 | 5.6 | 5.6 | 4.9 |
| total_upper, 0.1% | 11 | 5.7 | 9.4 | 10.8 | 10.8 | 12.2 |
| margin_lower, 0.1% | 14 | 5.7 | 12.2 | 2.8 | 12.2 | 6.5 |
| margin_upper, 0.1% | 11 | 5.7 | 12.7 | 10.9 | 12.7 | 15.0 |

The empirical mixture predicts approximately 6.5 lower and 15.0 upper extreme margins where 14 and 11 occur. The hybrid predicts 12.2 and 12.7. Pairing historical errors does not automatically produce the best marginal tails. Conversely, skew-normal alone predicts only 2.8 lower extreme margins; its excellent high-total calibration should not be generalized to margins.

## Context checks and decision

The empirical mixture’s ordinary joint-line gain is stronger in games with expected margins ≤5 (−0.000939 [−0.001629, −0.000270]) and conference home games (−0.000708 [−0.001242, −0.000123]). It worsens the point estimate for expected margins >15 (+0.001237 [−0.000308, +0.002693]). These slices were declared before evaluation but are exploratory; no post-result routing was selected. Full binary, multicategory Brier, paired controls and slice results are in [evaluation.json](results/evaluation.json).

Keep the normal default for now, while treating **skew-normal total / Student-t margin as the leading tail-focused parametric candidate**. The empirical sampler remains an ordinary-line competitor, not a demonstrated joint-tail upgrade. A later-season comparison with a coherent current-prior covariance, or a separately fitted tail-dependent copula, could distinguish the candidates. Neither was silently substituted into this experiment.

## Verification and reproduction

Eight tests check independent numerical copula integration, boundaries, paired empirical counts/ties, coherent cell probabilities, matching-marginal controls, exact integer donor counts and proper scoring. Normal forecasts exactly match the portable defaults, and the empirical sampler is matched to its original implementation. Run `test_joint.py`, `evaluate.py`, then `report.py` using the live runtime venv with the archived inputs available. The protocol and execution lock pin inputs and code.

One numerical implementation correction is recorded in [implementation_amendment.json](implementation_amendment.json): raw cell probabilities are rounded back to exact integer donor counts so roundoff cannot disguise empty cells. Maximum probability change was 8.9e−16; no model, threshold or conclusion changed. Initial sources/results were preserved. No raw observed zero-probability events were found; the probability-floor diagnostic did not drive the reported rankings.

![Joint comparison](results/joint_comparison.png)
