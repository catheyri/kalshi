# Tempo-reference-only validation

**Decision: retain the current default; the candidate does not pass every locked promotion requirement.** No coefficients were retuned and no post-result routing was selected.

The primary sample improves total CRPS 6.1152 → 6.0886 (paired change −0.0266, 95% CI [−0.0415, −0.0121]) and total MAE 8.7219 → 8.6610. Late-close and fresh-OT safeguards pass. The sole failed gate is the external 2027 halftime absolute-bias limit: final-total bias moves +0.0760 → −0.4601, increasing absolute bias by 0.3841 points against the locked 0.20 limit. Overall external CRPS is essentially unchanged, so this is a failed bias safeguard, not evidence of a broad accuracy collapse. The external check uses older pregame priors; the same-period result with the current combined priors remains untested.

## Isolated change

The frozen V2 event engine, foul/bonus logic, eight calibration coefficients, shot behavior, overtime rules, and efficiency-update-off policy are identical in both arms. Only the observed-training reference normalization changes: pace reference 68.91301 → 68.06794, with both hazard scales multiplied by 68.32007 / 70. The net frozen-engine event rate is about 1.19% lower. This conversion preserves the development engine's units exactly; it does not include the full V3 shot-volume/rebound/turnover recalibration.

## Locked sample and coverage

Selection, 2,048 paths per regulation state, 4,096 paths per OT state, paired game bootstrap, and all promotion rules were fixed before this evaluation. The primary sample contains 1,000 randomly selected 2026 games outside the archived primary replay samples. Sixty-four were previously seen only in diagnostic OT work; those overlaps remain disclosed instead of excluding known overtime games. The season itself has been researched before. Earlier outcome-dependent exclusion is corrected with saved inverse-retention weights; an unweighted sensitivity is included.

A separate 500-game random 2027 sample and all 112 eligible 2027 OT games use previously saved pace-v0/efficiency-v0 priors. These games had no previous live replay. This is an external transfer check with a **different pregame prior provider**, held identical across both arms; it is not a full-current-pipeline 2027 validation. Archived forecast identity, source hashes and the original two-day information lag were checked.

| Population | Selected games | Games with usable states |
|---|---:|---:|
| 2026 primary | 1000 | 996 |
| 2027 external | 500 | 499 |
| 2027 first overtime | 112 | 111 |

Keep available checkpoints rather than discarding games. No unavailable game was replaced. The primary checkpoints are H1 20/15/10/5/1 minutes, halftime, and H2 15/10/5/2/1/.5/.25 minutes; first-OT checkpoints are 4/2/1/.5/.25 minutes. Exact causal clock ticks are preferred; otherwise the first eligible group within 20 seconds is allowed (half the target time at the shortest checkpoints). Pending-free-throw states are an additional, separately scored slice and do not alter primary game weighting.

All 1,580 unique selected games reconcile FGA and FTA counts to independently identified team box scores. Ten primary states have primitive point-value inconsistencies: independently cross-checked observed score and official outcome labels remain usable. Full-game counts and future outcomes are labels only. Source/identity and coverage details are in [data_audit.json](results/data_audit.json); missing checkpoints remain a limitation, especially at 15 seconds.

## Main final-score results

Bias is prediction minus actual; lower MAE and CRPS are better. CRPS scores the entire predictive distribution in point units. Regulation checkpoints predict the final score **including future overtime**. Each game's checkpoints are averaged before population aggregation and the paired 2,500-resample game bootstrap.

| Population | Games / states | Total bias: default → tempo | Total MAE | Total CRPS | Margin CRPS |
|---|---:|---:|---:|---:|---:|
| 2026 all regulation checkpoints | 996 / 11766 | 0.8561 → 0.4155 | 8.7219 → 8.6610 | 6.1152 → 6.0886 | 4.0746 → 4.0760 |
| 2026 halftime | 992 / 992 | 1.5200 → 0.9749 | 10.4574 → 10.3818 | 7.2863 → 7.2511 | 4.9786 → 4.9752 |
| 2026 final 2 minutes, close (≤8) | 520 / 1672 | -0.6082 → -0.6629 | 5.0946 → 5.0822 | 3.5908 → 3.5930 | 1.5407 → 1.5402 |
| 2027 all regulation checkpoints | 499 / 5869 | -0.1679 → -0.6053 | 8.5357 → 8.5333 | 6.0529 → 6.0547 | 4.5144 → 4.5182 |
| 2027 halftime | 499 / 499 | 0.0760 → -0.4601 | 10.2192 → 10.2255 | 7.2195 → 7.2167 | 5.4558 → 5.4586 |
| 2026 first OT (diagnostic overlap) | 64 / 280 | -0.3006 → -0.3858 | 6.0433 → 6.0257 | 4.1767 → 4.1803 | 1.8628 → 1.8597 |
| 2027 first OT | 111 / 489 | -0.1470 → -0.2294 | 6.2117 → 6.1810 | 4.2538 → 4.2536 | 1.8442 → 1.8450 |
| Pending free throws, separate slice | 1416 / 3440 | 0.4953 → 0.2386 | 6.2916 → 6.2536 | 4.4106 → 4.3948 | 3.0215 → 3.0219 |

| Population | Total CRPS change [95% CI] | Total MAE change [95% CI] | Margin CRPS change [95% CI] |
|---|---:|---:|---:|
| 2026 all regulation checkpoints | -0.0266 [-0.0415, -0.0121] | -0.0609 [-0.0843, -0.0382] | +0.0014 [-0.0018, +0.0046] |
| 2026 halftime | -0.0352 [-0.0578, -0.0135] | -0.0755 [-0.1130, -0.0387] | -0.0033 [-0.0138, +0.0075] |
| 2026 final 2 minutes, close (≤8) | +0.0022 [-0.0035, +0.0081] | -0.0124 [-0.0230, -0.0019] | -0.0005 [-0.0028, +0.0018] |
| 2027 all regulation checkpoints | +0.0018 [-0.0195, +0.0227] | -0.0024 [-0.0336, +0.0287] | +0.0038 [-0.0009, +0.0088] |
| 2027 halftime | -0.0028 [-0.0337, +0.0291] | +0.0063 [-0.0425, +0.0586] | +0.0028 [-0.0124, +0.0178] |
| 2026 first OT (diagnostic overlap) | +0.0036 [-0.0123, +0.0213] | -0.0175 [-0.0452, +0.0097] | -0.0031 [-0.0081, +0.0018] |
| 2027 first OT | -0.0002 [-0.0116, +0.0114] | -0.0307 [-0.0524, -0.0110] | +0.0008 [-0.0035, +0.0053] |
| Pending free throws, separate slice | -0.0158 [-0.0267, -0.0052] | -0.0380 [-0.0561, -0.0200] | +0.0004 [-0.0049, +0.0059] |

## Primary checkpoint detail

| Checkpoint | Games | Total CRPS default → tempo | Change [95% CI] | Total bias default → tempo |
|---|---:|---:|---:|---:|
| p1_1200 | 996 | 10.0511 → 9.9597 | -0.0913 [-0.1303, -0.0532] | +3.116 → +2.098 |
| p1_900 | 919 | 9.4317 → 9.3660 | -0.0657 [-0.1015, -0.0288] | +2.104 → +1.212 |
| p1_600 | 924 | 8.7507 → 8.6920 | -0.0587 [-0.0935, -0.0284] | +2.065 → +1.271 |
| p1_300 | 912 | 7.9899 → 7.9443 | -0.0456 [-0.0750, -0.0170] | +1.876 → +1.201 |
| p1_60 | 924 | 7.4140 → 7.3781 | -0.0359 [-0.0599, -0.0118] | +1.508 → +0.946 |
| halftime | 992 | 7.2863 → 7.2511 | -0.0352 [-0.0578, -0.0135] | +1.520 → +0.975 |
| p2_900 | 920 | 6.4896 → 6.4707 | -0.0190 [-0.0378, -0.0007] | +0.793 → +0.380 |
| p2_600 | 911 | 5.2463 → 5.2501 | +0.0038 [-0.0093, +0.0172] | +0.212 → -0.069 |
| p2_300 | 916 | 4.3799 → 4.3954 | +0.0155 [+0.0066, +0.0242] | -1.111 → -1.257 |
| p2_120 | 896 | 3.3850 → 3.3967 | +0.0116 [+0.0049, +0.0187] | -0.999 → -1.073 |
| p2_60 | 916 | 2.8158 → 2.8182 | +0.0024 [-0.0038, +0.0086] | -0.491 → -0.530 |
| p2_30 | 883 | 2.2926 → 2.2969 | +0.0043 [-0.0007, +0.0091] | -0.500 → -0.525 |
| p2_15 | 657 | 1.8688 → 1.8660 | -0.0027 [-0.0084, +0.0027] | -0.255 → -0.269 |

## Locked promotion checks

All checks must pass; an attractive halftime result alone is insufficient.

| Check | Result | Observed / requirement |
|---|---|---|
| primary_total_improvement | PASS | -0.0266 [-0.0415, -0.0121]; mean <= -0.005 and 95% upper < 0 |
| primary_margin | PASS | +0.0014 [-0.0018, +0.0046]; upper ≤ 0.03 |
| late_close_total | PASS | +0.0022 [-0.0035, +0.0081]; upper ≤ 0.05 |
| late_close_margin | PASS | -0.0005 [-0.0028, +0.0018]; upper ≤ 0.03 |
| overtime_total | PASS | -0.0002 [-0.0116, +0.0114]; upper ≤ 0.05 |
| overtime_margin | PASS | +0.0008 [-0.0035, +0.0053]; upper ≤ 0.05 |
| overtime_total_mae | PASS | -0.0307 [-0.0524, -0.0110]; upper ≤ 0.1 |
| external_total | PASS | +0.0018 [-0.0195, +0.0227]; upper ≤ 0.05 |
| external_margin | PASS | +0.0038 [-0.0009, +0.0088]; upper ≤ 0.03 |
| late_close_games | PASS | 520; ≥ 200 |
| overtime_games | PASS | 111; ≥ 80 |
| external_games | PASS | 499; ≥ 400 |
| overtime_brier | PASS | -0.0001261537139480179; ≤ 0.002 |
| primary_2026_halftime_bias | PASS | -0.5450860939276072; ≤ 0.2 |
| external_2027_halftime_bias | FAIL | 0.3841031672720441; ≤ 0.2 |
| mechanical_verification | PASS | verified; all invariants passed |

The protocol requires a primary total-CRPS gain of at least .005 points with its paired 95% interval below zero, safeguards for margin forecasts, close late-game states, external games and overtime, and no material increase in absolute halftime bias. [decision.json](results/decision.json) applies these written rules automatically. Normalized references were fixed from training seasons only.

## Overtime and component diagnostics

| Population | Further OT observed | Further OT predicted: default → tempo | Brier default → tempo |
|---|---:|---:|---:|
| overtime_2026 | 12.748% | 13.956% → 13.927% | 0.105722 → 0.105791 |
| overtime_2027 | 17.117% | 14.275% → 14.224% | 0.120466 → 0.120340 |

| Halftime remaining-regulation component bias | 2026 default → tempo | 2027 default → tempo |
|---|---:|---:|
| points | +1.814 → +1.275 | +0.614 → +0.087 |
| fga | +0.732 → +0.407 | +0.685 → +0.360 |
| fta | -0.452 → -0.721 | -0.039 → -0.309 |
| fouls | +0.196 → +0.041 | +0.106 → -0.053 |
| turnovers | +1.261 → +1.234 | +0.392 → +0.363 |
| oreb | -1.737 → -1.793 | -2.131 → -2.191 |

The external halftime decomposition is informative: remaining-regulation point bias improves +0.614 → +0.087, while the overtime-contribution bias is almost unchanged at −0.538 → −0.547. Thus the old near-zero final bias partly reflected cancellation between too many regulation points and too few expected overtime points. OT occurrence at these halftime states is predicted at 3.81% versus 6.41% observed. All 499 external halftime games have component labels, so this decomposition uses exactly the same population. It is a diagnostic of this sample, not a new OT recalibration or a reason to change the locked decision.

The primary unweighted sensitivity agrees with the weighted comparison: total CRPS change −0.0255 [−0.0405, −0.0109]. Most gains are in H1 and early H2. At the 5-minute and 2-minute H2 checkpoints, total CRPS worsens slightly (+0.0155 and +0.0116); both exploratory pointwise intervals exclude zero, although the predeclared close-late aggregate stays inside its noninferiority limit. Do not describe the correction as uniformly beneficial across game time.

## Verification and reproduction

Mechanical checks confirm exact current-default draws, exact portable candidate draws, score/statistic conservation, unchanged development normalization, raw efficiency updating off, no outcome-label features, unique checkpoints, and first-OT selection. Six decision tests check that mean-only improvement, OT regression, poor coverage, worsening absolute bias, or mechanical failures block promotion. Seven independent tail-score tests validate the parallel distribution study.

With the archived ignored data available, use the live runtime venv and run `prepare_states.py`, `verify.py`, `data_audit.py`, `evaluate.py`, `decision.py`, `test_decision.py`, then `report.py`. Selection and protocol are already locked: do not rerun `lock.py` or overwrite them. [execution_lock.json](results/execution_lock.json) pins the evaluator, states and baseline inputs; frozen V1/V2/V3 manifests are verified before and after scoring. Do not rerun a preparation/verification writer over an existing execution lock; use a separate reproduction directory or preserve the exact original artifacts.

The original execution lock is preserved as `execution_lock_initial.json`. Before scoring finished, the baseline registry and live-weight JSON were relocated to byte-identical snapshots inside this study; their hashes, evaluator, states and model values did not change. This lets later catalog/default decisions coexist with the frozen baseline evidence.

Game bootstrap intervals describe this historical comparison; residual dependence across teams/dates and variation in which checkpoints are usable remain limitations. This is neither an automatic live feed nor a betting-profitability evaluation. Full V3 and the empirical joint sampler remain separate candidates.

![Paired tempo correction results](results/checkpoint_changes.png)
