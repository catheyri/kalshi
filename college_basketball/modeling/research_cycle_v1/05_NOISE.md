# 5. Observation noise, outliers and predictive distributions — completed

Context-dependent **predictive uncertainty** is worth advancing. Aggressively changing the filter's learning weights is not supported. Estimated-label residuals require further independent auditing.

## Mean forecast and update experiments

All variants retain the existing mean specification and slow drift. Huber variants reduce the precision of assimilated observations whose standardized innovations exceed 1.5 or 2.5; standardization includes latent uncertainty. Context-noise variants inflate observation variance for early games or large raw-strength mismatches.

| Update rule | 2025 MAE | 2026 MAE |
|---|---:|---:|
| Baseline, selected | **3.12831** | 3.13142 |
| Huber 1.5 | 3.13164 | 3.12952 |
| Huber 2.5 | 3.12877 | 3.12994 |
| Context variance inflation 0.5 | 3.13521 | 3.14207 |
| Context variance inflation 1 | 3.14359 | 3.15274 |

The 1.5 and 2.5 thresholds downweight 489 and 35 of 5,711 assimilated 2026 observations. Neither wins 2025 selection. The 2026 reversals are too small to justify selecting after the fact. Do not equate larger game-to-game variability with less useful information about every underlying coefficient.

## Full predictive uncertainty

Calibration uses **earlier strict forecast errors only**, including past seasons, with the same two-date lag. A 100-game variance prior starts at 16; context cells shrink toward the previously estimated global variance. The cells distinguish first-five-game status, large pregame strength mismatch and neutral venue. No current-game realized context enters calibration.

Mean forecasts are identical in this table. Selection minimizes 2025 negative log density. CRPS is a proper distribution score in possessions; lower scores are better. Continuous Gaussian/t densities approximate the half-integer target and are compared on the same measurement scale, not interpreted as exact point probabilities.

| Distribution | 2025 NLL | 2026 NLL | 2026 CRPS | 90% coverage | Early 90% coverage |
|---|---:|---:|---:|---:|---:|
| Fixed Gaussian SD 4 | 2.78693 | 2.80310 | 2.23399 | 89.99% | 85.24% |
| Past-error Gaussian variance | 2.78785 | 2.80324 | 2.23440 | 90.32% | 85.62% |
| Calibrated noise + latent variance | 2.78425 | 2.79888 | 2.23197 | 90.30% | 86.91% |
| Context Gaussian, selected | **2.78379** | **2.79795** | **2.23132** | **90.30%** | **89.60%** |
| Student t, 5 df | 2.80499 | 2.81325 | 2.23787 | 89.08% | 83.57% |
| Student t, 8 df | 2.79330 | 2.80326 | 2.23387 | 89.76% | 84.98% |

Selected minus fixed 2026 NLL is −0.00515, week-block interval −0.01174 to −0.00097. Overall 95% coverage is 94.78%. Average 90% interval width is 13.21 possessions overall and 15.27 in early games. The improvement is mostly better allocation of uncertainty, not narrower intervals everywhere. The t variants match historical variance, so heavier tails also imply a narrower center; they are not uniformly conservative.

## Label-quality audit

There are 556 estimated-label games in the 2026 model population. Matching month, conference status, neutral venue, early-game status and adjusted-strength mismatch leaves 551 estimated games in cells with at least ten strict and three estimated observations. Estimated-label bias is −0.859; strict bias standardized to that same cell mix is +0.059: a **−0.917-possession difference**.

This is an association. Unmeasured context, reconstruction error and selection into label tiers can all contribute. Matching does not supply an independent ground truth or identify a correction. No raw labels or reliability weights were changed. [label_audit.json](../results/research_cycle_v1/05_distributions/label_audit.json) preserves unmatched metrics and the twenty largest residuals with reconstruction/foul flags for follow-up. Those outliers have been ranked, not manually adjudicated.

## Disposition and follow-up

Keep the current update rule; advance context-calibrated intervals. Independently review a blinded, stratified strict/estimated sample against source evidence, oversampling special-foul and high-disagreement games but retaining sampling weights. Separate actual gameplay variability from count uncertainty before estimating source-specific variances or bias. Repeat interval coverage by season, team-history depth and market-relevant tail probabilities on new data. The current intervals are pace distributions, not total-score or betting probabilities.

Runner: [study05_noise.py](study05_noise.py). Scores: [distributions.py](distributions.py). Full artifacts: [05_observation_noise](../results/research_cycle_v1/05_observation_noise/) and [05_distributions](../results/research_cycle_v1/05_distributions/).
