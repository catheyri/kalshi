# Tempo-reference correction with current combined priors

**The older priors did not explain the failed bias guardrail.** With current combined pace/PPP priors, the repeated cohort’s halftime bias still changes +0.109 → −0.444. A new random primary cohort improves clearly, and late/OT safeguards pass. Keep the correction experimental under the locked rules; no after-the-fact routing or retuning was introduced.

## Current priors and controlled comparison

The full_context richer-pace model uses exactly the selected slow-drift configuration, including adjusted strength, rest, calendar, repeat-opponent and lagged player-minute rotation features. The builder reproduces all 5,752 archived 2026 richer-pace forecasts with maximum absolute difference 3.4e−13, then generates 2,234 chronological 2027 forecasts. Archived old/corrected PPP predictions are routed using the existing nonneutral same-conference rule; 161 games take the correction. All as-of information retains the two-UTC-day lag.

These are the promoted **combined mean priors**. The live engine accepts pace and PPP means and does not consume the pregame score-covariance artifact; its latent uncertainty and simulation rules remain identical in both arms. No covariance or efficiency-updating change is being tested.

Every one of the 7,554 available previously evaluated 2027 states matches the previous replay exactly except for priors and study bookkeeping. A further 500 random regulation-game selections exclude the previous primary cohort, while retaining prior OT-diagnostic overlaps to avoid outcome-dependent exclusion. Seventeen such overlaps are disclosed. There are 499 usable new-primary games, 499 repeated-cohort games, and 111 usable first-OT games. In total 14,462 states were scored, including a separate pending-FT slice. All 1,063 unique selected games reconcile FGA/FTA counts.

The additional regulation sample is new to primary live replay, but the season was previously inspected and some OT diagnostics overlap. This is not a pristine-season claim. Before simulation, an initial selection that mistakenly excluded the complete OT diagnostic cohort was corrected; original files and the reason are retained in [protocol_amendment.json](protocol_amendment.json). The final sampling rule and all promotion thresholds were locked before any new accuracy scoring.

## Results with current combined priors

Final-score totals include any future overtime. CRPS measures the predictive distribution in point units; lower CRPS and MAE are better. Checkpoints are averaged within games before aggregation.

| Population | Games / states | Total bias: V2 → tempo | Total MAE | Total CRPS | Margin CRPS |
|---|---:|---:|---:|---:|---:|
| New primary, all regulation states | 499 / 5857 | 1.4853 → 1.0389 | 8.2956 → 8.2212 | 5.8055 → 5.7698 | 4.4721 → 4.4731 |
| New primary, halftime | 499 / 499 | 2.2804 → 1.7104 | 9.7799 → 9.6581 | 6.8869 → 6.8296 | 5.5054 → 5.5047 |
| New primary, close final two minutes | 212 / 657 | 0.2447 → 0.1773 | 4.2765 → 4.2479 | 2.8588 → 2.8545 | 1.4642 → 1.4687 |
| Repeated cohort, all regulation states | 499 / 5869 | -0.1487 → -0.5905 | 8.5627 → 8.5516 | 6.0619 → 6.0613 | 4.5061 → 4.5056 |
| Repeated cohort, halftime | 499 / 499 | 0.1086 → -0.4439 | 10.2329 → 10.2378 | 7.2234 → 7.2247 | 5.4388 → 5.4417 |
| First overtime | 111 / 489 | -0.1712 → -0.2565 | 6.1974 → 6.1721 | 4.2497 → 4.2525 | 1.8558 → 1.8509 |
| Pending free throws | 941 / 2247 | 0.7045 → 0.4534 | 6.4135 → 6.3850 | 4.5238 → 4.5118 | 3.1677 → 3.1697 |

| Population | Total CRPS change [95% CI] | Total MAE change [95% CI] | Margin CRPS change [95% CI] |
|---|---:|---:|---:|
| New primary, all regulation states | -0.0357 [-0.0563, -0.0152] | -0.0744 [-0.1069, -0.0416] | +0.0010 [-0.0035, +0.0055] |
| New primary, halftime | -0.0573 [-0.0882, -0.0254] | -0.1218 [-0.1732, -0.0676] | -0.0007 [-0.0166, +0.0150] |
| New primary, close final two minutes | -0.0043 [-0.0140, +0.0056] | -0.0286 [-0.0475, -0.0088] | +0.0045 [+0.0004, +0.0088] |
| Repeated cohort, all regulation states | -0.0006 [-0.0210, +0.0201] | -0.0111 [-0.0424, +0.0213] | -0.0005 [-0.0048, +0.0038] |
| Repeated cohort, halftime | +0.0013 [-0.0293, +0.0322] | +0.0048 [-0.0462, +0.0582] | +0.0030 [-0.0123, +0.0188] |
| First overtime | +0.0028 [-0.0093, +0.0158] | -0.0253 [-0.0457, -0.0043] | -0.0049 [-0.0102, +0.0003] |
| Pending free throws | -0.0120 [-0.0256, +0.0021] | -0.0285 [-0.0503, -0.0067] | +0.0020 [-0.0037, +0.0081] |

The new primary total-CRPS gain is −0.0357 [−0.0563, −0.0152], with MAE improving 8.296 → 8.221. The repeated cohort’s full-game CRPS is effectively unchanged. Close-late total CRPS improves slightly; margin CRPS worsens by +0.00455 [0.00042, 0.00881], which is within the predeclared +0.03 noninferiority limit. Passing a safeguard does not mean every metric improves. First-OT total MAE improves 6.197 → 6.172, while total CRPS is effectively unchanged.

## Did changing the priors fix the earlier failure?

Identical 499-game cohort and identical halftime states:

| Prior provider | V2 halftime bias | Corrected halftime bias | V2 → corrected CRPS |
|---|---:|---:|---:|
| Older pace-v0 / efficiency-v0 | +0.0760 | -0.4601 | 7.2195 → 7.2167 |
| Current richer pace / conference-only efficiency | +0.1086 | -0.4439 | 7.2234 → 7.2247 |

The prior change barely alters this cohort’s average halftime bias. The correction raises absolute bias by 0.335 points with current priors, still above the locked 0.20 limit. This narrows the explanation: the previous failure was not an artifact of using the older prior provider.

## Regulation versus overtime contribution

| Halftime population / engine | Regulation point bias | OT-contribution bias | Final-total bias |
|---|---:|---:|---:|
| New primary / default | +2.069 | +0.212 | +2.280 |
| New primary / tempo | +1.515 | +0.196 | +1.710 |
| Repeated cohort / default | +0.641 | -0.532 | +0.109 |
| Repeated cohort / tempo | +0.105 | -0.549 | -0.444 |

In the repeated cohort, the correction improves regulation-point bias from +0.641 to +0.105 but leaves about −0.55 points of OT-contribution bias. The previous near-zero final bias partly relied on cancellation. The additional sample has less overtime (3.41% observed versus 6.41% in the repeated cohort) and a larger regulation bias, so lowering event volume helps more. These are descriptive differences between random cohorts, not rules for routing future games. Do not adjust OT probability just to match either realized frequency.

The correction reduces remaining-regulation FGA bias in both cohorts (about +0.80 → +0.48 new; +0.70 → +0.37 repeated), but also worsens FTA bias (−0.16 → −0.44 new; −0.02 → −0.29 repeated). It does not independently repair all event-volume components.

## Locked decision

| Check | Result | Observed |
|---|---|---|
| primary_total_improvement | PASS | -0.0357 [-0.0563, -0.0152] |
| primary_margin | PASS | +0.0010 [-0.0035, +0.0055] |
| late_close_total | PASS | -0.0043 [-0.0140, +0.0056] |
| late_close_margin | PASS | +0.0045 [+0.0004, +0.0088] |
| overtime_total | PASS | +0.0028 [-0.0093, +0.0158] |
| overtime_margin | PASS | -0.0049 [-0.0102, +0.0003] |
| overtime_total_mae | PASS | -0.0253 [-0.0457, -0.0043] |
| external_total | PASS | -0.0006 [-0.0210, +0.0201] |
| external_margin | PASS | -0.0005 [-0.0048, +0.0038] |
| late_close_games | PASS | 212 |
| overtime_games | PASS | 111 |
| fresh_games | PASS | 499 |
| overtime_brier | PASS | 0.0002808380860824127 |
| fresh_2027_halftime_bias | PASS | -0.5700160085796595 |
| repeat_2027_halftime_bias | FAIL | 0.33533962456162325 |
| mechanical_verification | PASS | verified |

All checks except repeated-cohort halftime bias pass. **No default change.** This is a repeatable average improvement with a specific bias-stability issue, not a finding that the correction has no value. The matched current-prior experiment answers the requested prior-provider question; further changes would need a separate hypothesis and validation, not a retroactive alteration of this test’s rule.

## Verification and reproduction

Six promotion-rule tests passed. Historical richer-pace and adjusted-strength features reproduce to numerical precision, source/player hashes are verified, original PPP identities and chronology are preserved, all repeated causal states match, and first-OT checkpoints remain fixed to period 3. Frozen historical experiments are unchanged. State IDs, full paired scores, coverage, source hashes and the decision are saved under `results/`; large generated priors/states/rows remain under ignored `data/modeling/tempo_combined_priors_v1/`.

Use the live runtime venv. Preparation order is `prepare_priors.py`, `prepare_states.py`, then run `verify.py` to lock/check the prepared execution inputs before `evaluate.py`, `decision.py`, and `report.py`. Existing protocols/results are frozen; do not rerun selection or overwrite artifacts. The new prior builder is a historical research adapter, not an unattended current-season feed.

![Current-prior tempo comparison](results/tempo_combined.png)
