# Joint score uncertainty with context and rating information

Implemented and evaluated December 30, 2026. This adds context-dependent pace variance and matchup-specific rating uncertainty to the joint regulation-score distribution, with an explicit subtraction to avoid counting historical rating uncertainty twice. Original point models, defaults, source data and the completed research-cycle archive remain unchanged.

**The strongest validation-selected challenger uses efficiency-rating uncertainty.** The fully connected context + pace-rating + efficiency-rating variant also improves the development comparison, but is slightly weaker. Both are implemented and available explicitly. See the [full report](report.md) and the [plan recorded before evaluation](PLAN.md).

## Main results

Using 2025 selection and the already-inspected 2026 comparison:

| Distribution | 2025 average total/margin NLL | 2026 NLL | 2026 early total 90% coverage | Early margin 90% coverage |
|---|---:|---:|---:|---:|
| Original joint distribution | 4.038311 | 4.068518 | 87.09% | 85.96% |
| Context pace variance only | 4.038203 | 4.068126 | 88.34% | 85.96% |
| Selected: efficiency-rating uncertainty | **4.035321** | **4.064115** | **89.92%** | **90.60%** |
| Fully connected challenger | 4.035703 | 4.064417 | 90.94% | 90.60% |

Lower negative log density is better. The early slice contains 883 reconciled-score games where either team has fewer than five available earlier games. Mean score forecasts are identical across all candidates. These gains come from reallocating uncertainty, not changing predicted scores or fixing their home-margin bias.

The selected model increases average early total SD from 16.36 to 17.72 points and early margin SD from 12.82 to 14.51. For teams with at least 15 earlier games, the corresponding SDs decrease from 16.02 to 15.40 and from 12.07 to 11.26. More data now changes the predictive variance through the estimated information in each matchup's ratings.

## Avoiding double-counting

The previous distribution estimated total error covariance from historical forecast errors. Those errors already included uncertainty in the fitted ratings. For each historical game we now recover the rating uncertainty **as it was before that game**, not after the season.

The new model estimates background error covariance by subtracting the historical average rating covariance from total historical error covariance, then adds the upcoming game's rating covariance once. The startup prior is also treated as a total-error prior and decomposed consistently. The context pace variance receives the same subtraction/addition treatment. If current and historical rating uncertainty are equal, the global adjustment cancels, subject to the positive-covariance safeguard.

The subtraction has been tested directly. This is nevertheless an operational uncertainty decomposition: background variance still includes gameplay randomness, measurement error and model misspecification. Curvature-derived efficiency uncertainty is a calibrated proxy, not an exact Bayesian posterior or a Poisson predictive variance.

## Implementation

- [efficiency_uncertainty.py](efficiency_uncertainty.py): pregame log-model curvature, projected through both PPP gradients, retaining cross-team parameter covariance; archived PPP means reproduced exactly to numerical tolerance.
- [calibration.py](calibration.py): lagged residual and rating-covariance sufficient statistics; context variance includes the same 2024 pace history as the original context experiment.
- [model.py](model.py): covariance subtraction, context adjustment, rating addition, score propagation and correlated Gaussian sampling.
- [run.py](run.py): 32-candidate 2025 selection, hash lock, then six distinct locked finalists on 2026.
- [inspect_prediction.py](inspect_prediction.py): inspect and simulate a saved **historical** pregame forecast, including its variance decomposition.

The selected configuration is `ctx0_p0_e2`: original pooled pace variance, zero extra pace-rating multiplier, efficiency covariance multiplier 2. The fully connected configuration is `ctx1_p0.5_e2`: context pace variance, pace-rating multiplier 0.5, efficiency multiplier 2. Scale 2 multiplies the fixed 0.02 efficiency curvature scale; it does not multiply total game variance by two.

## Run and inspect

From the repository root, with the pinned existing CBB data:

```bash
college_basketball/.venv/bin/python -m unittest discover -s college_basketball/modeling/joint_uncertainty_v1 -p 'test_*.py' -v
college_basketball/.venv/bin/python college_basketball/modeling/joint_uncertainty_v1/prepare.py
college_basketball/.venv/bin/python college_basketball/modeling/joint_uncertainty_v1/run.py --stage tune
college_basketball/.venv/bin/python college_basketball/modeling/joint_uncertainty_v1/run.py --stage compare
college_basketball/.venv/bin/python college_basketball/modeling/joint_uncertainty_v1/verify.py
```

Preparation/tuning/comparison refuse existing outputs. Reproduce in a separate checkout with the original frozen inputs and without this new experiment's output directories; preserve the completed artifacts. The archive-parity test requires preparation; all 16 tests passed after preparation, with none skipped.

Inspect the fully connected historical Georgetown–Morgan State forecast:

```bash
college_basketball/.venv/bin/python college_basketball/modeling/joint_uncertainty_v1/inspect_prediction.py \
  --game-id 401813272 --variant fully_connected --draws 20000
```

Use `--variant selected` or `--variant baseline` for the other comparisons. The interface returns continuous regulation-score distributions. It does not round scores, resolve ties, simulate overtime, price a market or claim to forecast a current-season game.

Small artifacts are in [results/joint_uncertainty_v1](../results/joint_uncertainty_v1/); larger panels, covariance arrays and decompositions are under `college_basketball/data/modeling/joint_uncertainty_v1/`. [ARTIFACT_INDEX.json](ARTIFACT_INDEX.json) records the completed files.

## Disposition

Retain the selected efficiency-uncertainty variant and the fully connected variant as explicit research challengers. Do not change the default models on these reused development seasons. The next step is a separately registered prospective comparison; the earlier research-cycle confirmation protocol was preserved unchanged.
