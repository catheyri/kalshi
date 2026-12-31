# Overtime-entry repair and tempo correction

**The selected repair does not pass the predeclared promotion rules.** Defaults remain unchanged. Failed checks: fresh_total_improvement, regression_repeat_halftime_bias. This experiment separates improvements to overtime-generating behavior from proof that aggregate overtime bias has been eliminated.

## Cause and implementation

The existing event engine pools an offense trailing by 1, 2 or 3 points into one margin bin, and likewise pools leads of 1–3. Historical shot choice differs sharply across those situations. In all archived 2024–2026 shots during the last 15 seconds, 77.1% of attempts down 3 were threes, versus 44.0% down 2 and 31.1% down 1. These are descriptive counts; fitted candidate tables use **2024–2025 only**. Exact-margin hazards and conversion probabilities are partially pooled toward the original parent (120 exposure-seconds and 200 shots), limited to the last 120 seconds of H2/OT. All other cells, foul/bonus rules, latent uncertainty and calibration remain unchanged.

A second gap is final-possession timing. The former last-15-second bin cannot represent waiting until close to the buzzer. The clock extension splits it into ≤3, 3–7 and 7–15 seconds, only for margins −3 through +3. Its held-out 2026 event log loss improves 0.62857 → 0.58191 in those cells. This supports the behavioral distinction, but better event likelihood need not produce a better full-game score distribution.

In the already-inspected 2026 development halftime sample, the tempo-only engine predicts 4.60% overtime against 6.45% observed, while conditional overtime points are 23.89 predicted versus 23.61 observed. The exact-margin repair raises entry probability to 4.91%; the clock extension raises it to 5.21%. The missing contribution is predominantly entry probability in that cohort. These conditional means are descriptive; predicted OT paths and observed OT games need not be the same mix of matchups.

Neither repair forces ties, caps overtime, adds score offsets or multiplies overtime probability after simulation. Each overtime still follows a legally tied completed period. Pending free throws, team fouls and repeated overtime retain the original transition rules.

## Selection and fresh validation

The first protocol reserved 800 random 2027 games outside both earlier primary cohorts. A documented pre-evaluation amendment added the clock development candidate after inspecting training timing and the first development comparison. No reserved-sample accuracy was scored before the final candidate lock. Development compared 2,944 previously inspected 2026 states; its fixed combined total/margin CRPS rule selected **full**, the full exact-margin repair. The clock extension was declared as a secondary diagnostic before fresh scoring; it cannot replace the primary candidate based on fresh ranking.

There are 12,664 evaluated states: 9,343 primary regulation checkpoints across 800 new games, pending-FT slices, two earlier 499-game halftime regression cohorts, and fixed first-OT diagnostics from 111 games. Forty-seven new-primary selections appeared in prior OT-only diagnostics. They were retained to avoid excluding overtime outcomes. The dedicated OT cohort is reused; the new sample is fresh to primary replay, **not a pristine season or entirely untouched set of games**.

All arms use current chronological richer-pace / conference-only-efficiency priors, with the existing two-day lag. All 865 newly replayed games reconcile FGA/FTA. Nineteen states have a primitive scoring-sum discrepancy; official independently crosschecked final scores remain the scoring labels. Local unusable checkpoints are skipped without discarding otherwise usable game stretches.

Use 2,048 paths per regulation state and 4,096 in first OT, with matched seeds. Metrics average checkpoints within games before 2,500 paired game-bootstrap resamples. Intervals measure game-sampling uncertainty, not training uncertainty; slices are exploratory and not multiplicity-adjusted. Diagnostic OT log loss floors simulated probabilities at half a path; the promotion rule uses OT Brier instead. Synthetic lines are common across arms, not historical market prices. Higher final-total bias means overprediction.

## Fresh primary comparison

| Model | Total CRPS | Total MAE | Margin CRPS | Halftime final-total bias | Halftime OT probability |
|---|---:|---:|---:|---:|---:|
| Current default | 5.9163 | 8.2842 | 4.4295 | +0.400 | 3.81% |
| Tempo only | 5.9084 | 8.2655 | 4.4315 | -0.144 | 3.81% |
| Margin repair only | 5.9118 | 8.2881 | 4.4268 | +0.454 | 4.06% |
| Margin repair + tempo | 5.9081 | 8.2701 | 4.4316 | -0.090 | 4.06% |
| Clock + margin + tempo | 5.9065 | 8.2742 | 4.4315 | -0.058 | 4.30% |

Observed halftime OT frequency is **5.89%**. Lower CRPS/MAE is better. The clock extension is a secondary diagnostic, irrespective of its ranking.

| Population | Games / states | Selected repair + tempo: total CRPS change [95% CI] | Margin CRPS change | OT Brier change |
|---|---:|---:|---:|---:|
| New primary, all regulation states | 800 / 9343 | -0.0083 [-0.0237, +0.0071] | +0.0021 [-0.0013, +0.0057] | -0.000214 [-0.000401, -0.000039] |
| New primary, halftime | 798 / 798 | -0.0095 [-0.0330, +0.0132] | +0.0045 [-0.0075, +0.0166] | -0.000379 [-0.000684, -0.000100] |
| New primary, close final two minutes | 343 / 1055 | -0.0081 [-0.0214, +0.0049] | -0.0015 [-0.0056, +0.0024] | -0.000732 [-0.001506, +0.000007] |
| First overtime (reused diagnostics) | 111 / 489 | +0.0017 [-0.0163, +0.0157] | -0.0013 [-0.0061, +0.0036] | +0.000000 [-0.001073, +0.000912] |
| Earlier high-OT cohort, halftime | 499 / 499 | +0.0041 [-0.0247, +0.0331] | +0.0063 [-0.0089, +0.0209] | +0.000296 [-0.000007, +0.000582] |
| Earlier low-OT cohort, halftime | 499 / 499 | -0.0541 [-0.0845, -0.0262] | -0.0003 [-0.0149, +0.0150] | -0.000168 [-0.000495, +0.000121] |

## What the repair adds beyond tempo alone

| Population / comparison | Total CRPS change [95% CI] | Margin CRPS change | OT Brier change |
|---|---:|---:|---:|
| Fresh all / combined-tempo | -0.0004 [-0.0046, +0.0038] | +0.0001 [-0.0031, +0.0034] | -0.000156 [-0.000334, +0.000009] |
| Fresh all / clock_combined-tempo | -0.0019 [-0.0069, +0.0030] | +0.0000 [-0.0034, +0.0035] | -0.000309 [-0.000638, -0.000001] |
| Fresh halftime / combined-tempo | +0.0109 [+0.0001, +0.0215] | -0.0038 [-0.0148, +0.0076] | -0.000160 [-0.000397, +0.000069] |
| Fresh halftime / clock_combined-tempo | +0.0088 [-0.0018, +0.0196] | +0.0026 [-0.0090, +0.0146] | -0.000109 [-0.000432, +0.000192] |
| Fresh late close / combined-tempo | -0.0143 [-0.0299, -0.0007] | -0.0024 [-0.0062, +0.0013] | -0.000602 [-0.001341, +0.000118] |
| Fresh late close / clock_combined-tempo | -0.0210 [-0.0424, -0.0007] | -0.0003 [-0.0050, +0.0042] | -0.001304 [-0.002557, -0.000049] |
| First overtime / combined-tempo | -0.0012 [-0.0228, +0.0172] | +0.0036 [-0.0013, +0.0087] | -0.000281 [-0.001412, +0.000734] |
| First overtime / clock_combined-tempo | -0.0032 [-0.0327, +0.0232] | +0.0084 [+0.0000, +0.0164] | -0.000637 [-0.002815, +0.001300] |

These comparisons separate the tactical repair from the previously demonstrated tempo effect. A combined-model gain alone does not establish that every component helps. Exact-margin-only and tempo-only arms are retained in the full results.

The clock extension has a real but limited late-state signal: close-late total CRPS changes 4.0727 → 4.0517 versus tempo alone, and OT Brier changes 0.097907 → 0.096603. Both paired intervals exclude zero narrowly in these exploratory comparisons. However, fresh halftime total CRPS worsens 7.0118 → 7.0207, and the full-game improvement versus default is uncertain. The selected margin repair also worsens halftime CRPS versus tempo alone despite improving late-state CRPS.

Mean absolute error tells a different part of the story: close-late total MAE rises 5.659 → 5.712, and first-OT total MAE rises 6.172 → 6.259. Moving more mass into the OT tail can improve probability scores and reduce signed bias without improving the forecast mean's absolute error. These changes were not hidden by the promotion safeguards. A late-state-only application or recalibration after the behavioral repair would be a separate hypothesis; no post-result routing was introduced here.

## Entry probability versus overtime scoring

At halftime, final-total bias is the sum of regulation-point bias and OT-contribution bias. These components use official score labels on the identical cohort; raw event-component labels have occasional local gaps and are not used to change the denominator. “Points per entry” includes any subsequent overtime periods. Ratios below are aggregate expected points divided by aggregate entry probability, and observed OT points divided by observed OT frequency.

| Cohort / model | OT predicted / observed | Points per entry: predicted / observed | Regulation bias | OT-contribution bias | Final bias |
|---|---:|---:|---:|---:|---:|
| New sample / Current default | 3.81% / 5.89% | 23.84 / 25.38 | +0.986 | -0.586 | +0.400 |
| New sample / Tempo only | 3.81% / 5.89% | 23.65 / 25.38 | +0.450 | -0.593 | -0.144 |
| New sample / Margin repair + tempo | 4.06% / 5.89% | 23.74 / 25.38 | +0.440 | -0.531 | -0.090 |
| New sample / Clock + margin + tempo | 4.30% / 5.89% | 23.91 / 25.38 | +0.409 | -0.467 | -0.058 |
| Earlier high-OT cohort / Current default | 3.84% / 6.41% | 23.81 / 22.56 | +0.641 | -0.532 | +0.109 |
| Earlier high-OT cohort / Tempo only | 3.79% / 6.41% | 23.69 / 22.56 | +0.105 | -0.549 | -0.444 |
| Earlier high-OT cohort / Margin repair + tempo | 4.08% / 6.41% | 23.82 / 22.56 | +0.087 | -0.476 | -0.389 |
| Earlier high-OT cohort / Clock + margin + tempo | 4.34% / 6.41% | 23.92 / 22.56 | +0.078 | -0.408 | -0.331 |
| Earlier low-OT cohort / Current default | 3.88% / 3.41% | 23.80 / 20.88 | +2.069 | +0.212 | +2.280 |
| Earlier low-OT cohort / Tempo only | 3.83% / 3.41% | 23.71 / 20.88 | +1.515 | +0.196 | +1.710 |
| Earlier low-OT cohort / Margin repair + tempo | 4.12% / 3.41% | 24.03 / 20.88 | +1.503 | +0.278 | +1.782 |
| Earlier low-OT cohort / Clock + margin + tempo | 4.36% / 3.41% | 23.92 / 20.88 | +1.475 | +0.332 | +1.808 |

The earlier near-zero final bias depended partly on regulation and OT errors canceling. Repairing one component does not guarantee the aggregate becomes more accurate in every random cohort. The promotion rule continues to test final totals; it was not relaxed after inspecting these results. Full OT calibration and contribution-bias bootstrap intervals are saved in `results/evaluation.json`.

## Different distributions for different targets

Target-specific distributions are explicitly supported as a research direction. The current evidence favors testing skew-normal **regulation totals** and Student-t **regulation margins** as separate marginal choices. The previously evaluated hybrid already does this; a shared family is not required.

Win probability needs a separate scoring objective: calibration, Brier/log loss and favorite/underdog slices. It must agree with the probability that the **final** margin is positive. The earlier tail study used regulation outcomes; a regulation tie needs an overtime winner, so its margin CDF alone is not a final moneyline model. A separately calibrated win head can be useful, but it should be reconciled with the final-margin distribution before one coherent score sampler prices spreads and joint events. Extreme-margin calibration does not automatically improve the near-zero probability relevant to winners.

Final totals also include OT and should be checked separately from regulation totals. This study changes legal event behavior only; it does not apply a fitted pregame tail family to live conditional outcomes or change any distribution default.

## Market anchoring is a separate prior intervention

The current default pregame model has **no market-price regression or blend**. Its regularization is toward statistical team/population priors. The other agent's [market-anchor experiment](../../kalshi/analysis/edge_research/LIVE_FINDINGS.md) instead changes home/away PPP in opposite directions, preserving their sum and pace, until pregame simulated win probability approximately matches the observed pregame market probability. Its reported winner-Brier gain is a separate finding, not a change already present in these priors.

After the user supplied that experiment during this run, a read-only audit of its saved forecasts found 31 OT games among 561 (5.53%). Predicted OT probability changes 4.90% → 4.56%; OT Brier changes 0.051219 → 0.051168, paired change -0.000051 [-0.000277, +0.000196]. Anchoring improves winner prediction in that experiment, but does not demonstrate an OT repair. The sample is previously inspected 2026 market overlap, separate from the fresh 2027 test here. No current-run priors, parameters or selection changed in response. A market-anchor × tactical/tempo interaction remains untested.

## Promotion checks and verification

| Check | Result | Observed |
|---|---|---|
| fresh_total_improvement | FAIL | {'mean': -0.00829134700316322, 'ci95': [-0.02368623205572009, 0.007075791762794256], 'games': 800} |
| fresh_margin | PASS | {'mean': 0.0021024308681598857, 'ci95': [-0.0013388402061295418, 0.0057093039882374005], 'games': 800} |
| incremental_total | PASS | {'mean': -0.0003871144451426739, 'ci95': [-0.004640430311612617, 0.0037751862584442593], 'games': 800} |
| incremental_margin | PASS | {'mean': 0.0001350371119096823, 'ci95': [-0.003076134303432524, 0.0033951321881812552], 'games': 800} |
| incremental_ot_brier | PASS | -0.0001559508348565901 |
| late_total | PASS | {'mean': -0.008075174078186005, 'ci95': [-0.02143864497122426, 0.004903096229967514], 'games': 343} |
| late_margin | PASS | {'mean': -0.0014996300980926604, 'ci95': [-0.005608958758927875, 0.002402702088316631], 'games': 343} |
| overtime_total | PASS | {'mean': 0.0016745370340060905, 'ci95': [-0.016265340606058325, 0.015729218477959394], 'games': 111} |
| overtime_margin | PASS | {'mean': -0.0013210727735324668, 'ci95': [-0.006105927854507893, 0.003647553453126828], 'games': 111} |
| overtime_total_mae | PASS | {'mean': 0.020295160883539793, 'ci95': [-0.0031492756794880804, 0.04333539991407423], 'games': 111} |
| overtime_brier | PASS | 5.552360603400159e-08 |
| fresh_games | PASS | 800 |
| late_games | PASS | 343 |
| overtime_games | PASS | 111 |
| fresh_halftime_bias | PASS | -0.3097826352991854 |
| regression_repeat_halftime_bias | FAIL | 0.28036346129759515 |
| regression_fresh_halftime_bias | PASS | -0.49884436842434887 |
| mechanics | PASS | verified |
| development_eligible | PASS | verified |

The secondary clock extension also fails numerical gates: fresh_total_improvement, regression_repeat_halftime_bias. It remains a diagnostic arm; the locked development choice was not switched after fresh results. Full checks are in `results/secondary_decision.json`.

Sixteen tests cover exact parent replay identity, clock/margin lookup boundaries, localized fitted changes, legal completed paths, score conservation, repeated-OT rules future-label isolation, scoring/decomposition identity, and rejection of candidates that fail critical promotion safeguards. Verification checks immutable prior experiments, 2024–2025-only fitting, current-prior identities, fresh/previous-primary disjointness and all locked execution hashes. Large derived replay/fit files remain under ignored `data/modeling/live_ot_tactics_v1/`; source, protocols, compact results and plots are retained in this folder.

Reproduction order: `lock.py`, `fit.py`, `build_kernel.py`, `prepare_states.py`, `develop.py`, documented clock amendment, `clock_fit.py`, `develop_clock.py`, candidate lock, `verify.py`, `run_evaluation.py`, `decision.py`, `report.py`. Existing protocols and evidence are frozen; do not overwrite them. The amendment and candidate lock are part of the run, not optional post-result decisions.

![Historical validation](results/validation.png)
