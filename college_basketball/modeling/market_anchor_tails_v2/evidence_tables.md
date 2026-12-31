# Strong-anchor and tail-calibration evidence

Lower losses are better. Primary metrics average available pre-cutoff checkpoints within game, then games equally. The 4-minute checkpoint means the first reliable prefix between 4:20 and 4:00. All final-outcome forecasts still include late scoring and overtime.

## Development-selected anchors

| Target | 50% | 75% | 100% | Selected |
|---|---:|---:|---:|---|
| winner | 0.11989 | 0.11883 | 0.11844 | winner_100 |
| total | 6.51447 | 6.48417 | 6.47562 | joint_100 |
| margin | 4.26454 | 4.25911 | 4.27706 | joint_75 |

## Reserved evaluation: all fixed anchor weights

| Cohort | Target | 50% | 75% | 100% |
|---|---|---:|---:|---:|
| Mar–Apr 2026 (200) | winner | 0.13511 | 0.13511 | 0.13538 |
| Mar–Apr 2026 (200) | total | 6.38449 | 6.31926 | 6.28424 |
| Mar–Apr 2026 (200) | margin | 4.30915 | 4.31385 | 4.32960 |
| Nov–Dec 2026 (600) | winner | 0.12747 | 0.12603 | 0.12572 |
| Nov–Dec 2026 (600) | total | 6.46384 | 6.42989 | 6.42352 |
| Nov–Dec 2026 (600) | margin | 4.76073 | 4.71001 | 4.70722 |
| Pooled (800) | winner | 0.12938 | 0.12830 | 0.12814 |
| Pooled (800) | total | 6.44400 | 6.40223 | 6.38870 |
| Pooled (800) | margin | 4.64784 | 4.61097 | 4.61281 |

## Selected anchor versus incumbent 50%

| Cohort | Target | Change [game 95% CI] | Change [week 95% CI] |
|---|---|---|---|
| Mar–Apr 2026 (200) | winner | +0.000269 [-0.002191, +0.002968] | +0.000269 [-0.002889, +0.001021] |
| Mar–Apr 2026 (200) | total | -0.100247 [-0.180022, -0.014794] | -0.100247 [-0.188521, -0.055294] |
| Mar–Apr 2026 (200) | margin | +0.004702 [-0.023396, +0.035947] | +0.004702 [-0.033629, +0.020772] |
| Nov–Dec 2026 (600) | winner | -0.001747 [-0.004030, +0.000447] | -0.001747 [-0.003412, +0.000089] |
| Nov–Dec 2026 (600) | total | -0.040315 [-0.091527, +0.015849] | -0.040315 [-0.078562, +0.007244] |
| Nov–Dec 2026 (600) | margin | -0.050722 [-0.081381, -0.021008] | -0.050722 [-0.080144, -0.026867] |
| Pooled (800) | winner | -0.001243 [-0.003188, +0.000689] | -0.001243 [-0.002712, +0.000282] |
| Pooled (800) | total | -0.055298 [-0.103262, -0.009201] | -0.055298 [-0.093316, -0.017433] |
| Pooled (800) | margin | -0.036866 [-0.061171, -0.012345] | -0.036866 [-0.064099, -0.013055] |

## Anchor checkpoint diagnostics

| Checkpoint | Target | Incumbent | Selected | Selected − incumbent [game 95% CI] |
|---|---|---:|---:|---|
| pregame | winner | 0.19249 | 0.18964 | -0.002847 [-0.006841, +0.001215] |
| pregame | total | 9.40736 | 9.23130 | -0.176059 [-0.280456, -0.069123] |
| pregame | margin | 6.82752 | 6.72262 | -0.104897 [-0.167469, -0.042416] |
| p1_600 | winner | 0.17283 | 0.17094 | -0.001885 [-0.005118, +0.001657] |
| p1_600 | total | 8.27680 | 8.16247 | -0.114332 [-0.197933, -0.025736] |
| p1_600 | margin | 6.33957 | 6.29061 | -0.048968 [-0.095417, -0.001806] |
| halftime | winner | 0.14544 | 0.14368 | -0.001761 [-0.004041, +0.000651] |
| halftime | total | 6.92477 | 6.87803 | -0.046744 [-0.103157, +0.008879] |
| halftime | margin | 5.32218 | 5.27905 | -0.043124 [-0.075160, -0.011442] |
| p2_600 | winner | 0.10274 | 0.10226 | -0.000474 [-0.001969, +0.000999] |
| p2_600 | total | 5.24639 | 5.24019 | -0.006207 [-0.034720, +0.022906] |
| p2_600 | margin | 3.76366 | 3.75562 | -0.008046 [-0.025169, +0.009116] |
| p2_300 | winner | 0.07869 | 0.07940 | +0.000707 [-0.000207, +0.001578] |
| p2_300 | total | 4.30593 | 4.31342 | +0.007490 [-0.009567, +0.024770] |
| p2_300 | margin | 2.67541 | 2.67720 | +0.001793 [-0.007766, +0.011662] |
| p2_240 | winner | 0.07274 | 0.07283 | +0.000095 [-0.000790, +0.000948] |
| p2_240 | total | 4.04290 | 4.05219 | +0.009286 [-0.006562, +0.025043] |
| p2_240 | margin | 2.52420 | 2.52511 | +0.000903 [-0.007994, +0.009666] |
| p2_120 | winner | 0.05144 | 0.05174 | +0.000300 [-0.000266, +0.000880] |
| p2_120 | total | 3.43689 | 3.43563 | -0.001261 [-0.011559, +0.009725] |
| p2_120 | margin | 1.80691 | 1.80446 | -0.002451 [-0.006673, +0.002372] |

## Tail family selection on later development games

695 earlier games fit the calibrators; 305 later development games select the family. The anchor weight was selected on all 1,000 development games, so this is an inner calibration-validation split, not a new independent anchor holdout. All algorithms refit on development before evaluation.

| Target | Native | Calibrated normal | Student-t | Skew-normal | Selected |
|---|---:|---:|---:|---:|---|
| total | 0.0463627 | 0.0469910 | 0.0464136 | 0.0468366 | native |
| margin | 0.0347819 | 0.0343421 | 0.0343343 | 0.0343667 | student_t |

## Fitted residual parameters

Normal, t and skew-normal share the same underlying continuous standardized-residual mean/SD. Legal-score truncation and rounding can make their resulting discrete moments differ. Shape parameters are fitted separately by target and phase.

| Target | Phase | Residual mean | Residual SD | t df | Skew shape | Games |
|---|---|---:|---:|---:|---:|---:|
| total | pregame | -0.0818 | 0.9740 | 15.217 | 1.733 | 1000 |
| total | first_half | -0.0319 | 1.0034 | 9.889 | 1.852 | 925 |
| total | halftime | -0.0227 | 0.9924 | 7.943 | 2.249 | 993 |
| total | second_half | 0.1232 | 1.0616 | 4.799 | 3.212 | 992 |
| margin | pregame | 0.0031 | 0.7777 | 71.220 | 0.641 | 1000 |
| margin | first_half | -0.0324 | 0.8166 | 80.000 | -1.025 | 925 |
| margin | halftime | -0.0441 | 0.8794 | 80.000 | -0.088 | 993 |
| margin | second_half | -0.0312 | 0.9695 | 60.785 | -1.098 | 992 |

## Reserved evaluation: tail scores

Each probability is scored on all eligible games at shared thresholds. Native is the selected-anchor simulator; incumbent is the old 50% simulator. No model receives its own easier tail events.

| Cohort | Target / metric | Incumbent 50% | Native selected | Normal | Student-t | Skew-normal |
|---|---|---:|---:|---:|---:|---:|
| Mar–Apr 2026 (200) | total / tail_brier | 0.046209 | 0.046003 | 0.046384 | 0.046071 | 0.046071 |
| Mar–Apr 2026 (200) | total / tail1_brier | 0.008833 | 0.008827 | 0.009157 | 0.009008 | 0.008862 |
| Mar–Apr 2026 (200) | total / tail_logloss | 0.184564 | 0.183717 | 0.188566 | 0.185217 | 0.183646 |
| Mar–Apr 2026 (200) | total / crps | 6.384486 | 6.284239 | 6.250453 | 6.242598 | 6.261752 |
| Mar–Apr 2026 (200) | total / line_brier | 0.174017 | 0.168449 | 0.167515 | 0.167445 | 0.167874 |
| Mar–Apr 2026 (200) | margin / tail_brier | 0.037830 | 0.037746 | 0.037511 | 0.037510 | 0.037530 |
| Mar–Apr 2026 (200) | margin / tail1_brier | 0.003085 | 0.003043 | 0.003010 | 0.003014 | 0.003024 |
| Mar–Apr 2026 (200) | margin / tail_logloss | 0.155676 | 0.155014 | 0.151604 | 0.151665 | 0.151873 |
| Mar–Apr 2026 (200) | margin / crps | 4.309149 | 4.313851 | 4.303991 | 4.304275 | 4.306919 |
| Mar–Apr 2026 (200) | margin / line_brier | 0.160045 | 0.159488 | 0.160430 | 0.160484 | 0.160462 |
| Nov–Dec 2026 (600) | total / tail_brier | 0.048435 | 0.048214 | 0.048655 | 0.048289 | 0.048527 |
| Nov–Dec 2026 (600) | total / tail1_brier | 0.011192 | 0.011210 | 0.011440 | 0.011337 | 0.011264 |
| Nov–Dec 2026 (600) | total / tail_logloss | 0.192652 | 0.191446 | 0.196166 | 0.192979 | 0.193730 |
| Nov–Dec 2026 (600) | total / crps | 6.463838 | 6.423523 | 6.466096 | 6.455763 | 6.445699 |
| Nov–Dec 2026 (600) | total / line_brier | 0.159532 | 0.158332 | 0.159422 | 0.158698 | 0.159162 |
| Nov–Dec 2026 (600) | margin / tail_brier | 0.048142 | 0.047839 | 0.047982 | 0.047990 | 0.047999 |
| Nov–Dec 2026 (600) | margin / tail1_brier | 0.009253 | 0.009238 | 0.009241 | 0.009239 | 0.009253 |
| Nov–Dec 2026 (600) | margin / tail_logloss | 0.189904 | 0.187898 | 0.189609 | 0.189526 | 0.190130 |
| Nov–Dec 2026 (600) | margin / crps | 4.760731 | 4.710009 | 4.720652 | 4.721627 | 4.723246 |
| Nov–Dec 2026 (600) | margin / line_brier | 0.167196 | 0.164923 | 0.166835 | 0.166921 | 0.167010 |
| Pooled (800) | total / tail_brier | 0.047878 | 0.047661 | 0.048087 | 0.047735 | 0.047913 |
| Pooled (800) | total / tail1_brier | 0.010602 | 0.010614 | 0.010870 | 0.010755 | 0.010663 |
| Pooled (800) | total / tail_logloss | 0.190630 | 0.189514 | 0.194266 | 0.191038 | 0.191209 |
| Pooled (800) | total / crps | 6.444000 | 6.388702 | 6.412185 | 6.402471 | 6.399712 |
| Pooled (800) | total / line_brier | 0.163202 | 0.160896 | 0.161472 | 0.160914 | 0.161369 |
| Pooled (800) | margin / tail_brier | 0.045564 | 0.045316 | 0.045365 | 0.045370 | 0.045382 |
| Pooled (800) | margin / tail1_brier | 0.007711 | 0.007689 | 0.007683 | 0.007683 | 0.007695 |
| Pooled (800) | margin / tail_logloss | 0.181347 | 0.179677 | 0.180108 | 0.180061 | 0.180565 |
| Pooled (800) | margin / crps | 4.647835 | 4.610970 | 4.616486 | 4.617289 | 4.619164 |
| Pooled (800) | margin / line_brier | 0.165397 | 0.163556 | 0.165224 | 0.165302 | 0.165362 |

## Selected tail family: paired primary changes

| Cohort | Target | Comparator | Change [game 95% CI] | Change [week 95% CI] |
|---|---|---|---|---|
| Mar–Apr 2026 (200) | total | native | +0.000000 [+0.000000, +0.000000] | +0.000000 [+0.000000, +0.000000] |
| Mar–Apr 2026 (200) | total | normal | -0.000381 [-0.000736, +0.000010] | -0.000381 [-0.000871, -0.000081] |
| Mar–Apr 2026 (200) | total | incumbent | -0.000206 [-0.000545, +0.000138] | -0.000206 [-0.000451, -0.000079] |
| Mar–Apr 2026 (200) | margin | native | -0.000236 [-0.000595, +0.000118] | -0.000236 [-0.000691, +0.000103] |
| Mar–Apr 2026 (200) | margin | normal | -0.000002 [-0.000014, +0.000011] | -0.000002 [-0.000006, +0.000003] |
| Mar–Apr 2026 (200) | margin | incumbent | -0.000321 [-0.000714, +0.000106] | -0.000321 [-0.000916, +0.000086] |
| Nov–Dec 2026 (600) | total | native | +0.000000 [+0.000000, +0.000000] | +0.000000 [+0.000000, +0.000000] |
| Nov–Dec 2026 (600) | total | normal | -0.000442 [-0.000674, -0.000202] | -0.000442 [-0.000730, -0.000149] |
| Nov–Dec 2026 (600) | total | incumbent | -0.000221 [-0.000442, +0.000013] | -0.000221 [-0.000422, -0.000003] |
| Nov–Dec 2026 (600) | margin | native | +0.000151 [-0.000097, +0.000413] | +0.000151 [-0.000015, +0.000308] |
| Nov–Dec 2026 (600) | margin | normal | +0.000007 [-0.000001, +0.000015] | +0.000007 [+0.000000, +0.000013] |
| Nov–Dec 2026 (600) | margin | incumbent | -0.000153 [-0.000436, +0.000142] | -0.000153 [-0.000391, +0.000042] |
| Pooled (800) | total | native | +0.000000 [+0.000000, +0.000000] | +0.000000 [+0.000000, +0.000000] |
| Pooled (800) | total | normal | -0.000426 [-0.000625, -0.000216] | -0.000426 [-0.000683, -0.000194] |
| Pooled (800) | total | incumbent | -0.000217 [-0.000412, -0.000025] | -0.000217 [-0.000369, -0.000050] |
| Pooled (800) | margin | native | +0.000054 [-0.000144, +0.000270] | +0.000054 [-0.000121, +0.000213] |
| Pooled (800) | margin | normal | +0.000005 [-0.000002, +0.000012] | +0.000005 [-0.000001, +0.000011] |
| Pooled (800) | margin | incumbent | -0.000195 [-0.000410, +0.000035] | -0.000195 [-0.000398, -0.000016] |

## Approximately 1% tail counts

Counts refer to the selected-native baseline's rounded thresholds. The observed count bootstrap reflects game-sampling uncertainty, not a prediction interval for future games.

| Target / checkpoint | Tail | Observed [95% game bootstrap] | Native expected | Normal expected | t expected | Skew expected |
|---|---|---|---:|---:|---:|---:|
| total / pregame | Lower | 9 [3, 15] | 8.9 | 12.4 | 13.9 | 5.9 |
| total / pregame | Upper | 7 [2, 13] | 7.7 | 3.6 | 5.2 | 7.8 |
| total / halftime | Lower | 5 [1, 10] | 9.3 | 14.9 | 17.1 | 5.0 |
| total / halftime | Upper | 11 [5, 18] | 7.7 | 3.2 | 6.1 | 8.6 |
| total / p2_240 | Lower | 6 [2, 11] | 10.3 | 28.1 | 21.2 | 13.3 |
| total / p2_240 | Upper | 9 [4, 15] | 6.7 | 3.5 | 6.7 | 9.3 |
| margin / pregame | Lower | 2 [0, 5] | 9.0 | 1.3 | 1.6 | 1.1 |
| margin / pregame | Upper | 1 [0, 3] | 7.5 | 0.9 | 1.1 | 1.1 |
| margin / halftime | Lower | 13 [7, 20] | 9.5 | 5.0 | 5.3 | 5.0 |
| margin / halftime | Upper | 8 [3, 14] | 7.2 | 2.6 | 2.9 | 2.6 |
| margin / p2_240 | Lower | 8 [3, 14] | 10.3 | 10.5 | 10.9 | 13.3 |
| margin / p2_240 | Upper | 4 [1, 8] | 5.4 | 5.5 | 5.9 | 3.9 |

## Locked decision checks

| Stage / target | Selected | Passes? | Failed checks |
|---|---|---|---|
| Anchor / winner | winner_100 | No | test_mar_apr_2026_improves, pooled_game_interval, pooled_week_interval |
| Anchor / total | joint_100 | Yes | None |
| Anchor / margin | joint_75 | No | test_mar_apr_2026_improves |
| Tail / total | native | No | test_mar_apr_2026_improves_vs_native, replication_2027_improves_vs_native, native_game_ci95, native_week_ci95 |
| Tail / margin | student_t | No | replication_2027_improves_vs_native, native_game_ci95, native_week_ci95, incumbent_game_ci95 |

A tail calibration gain versus native does not by itself prove the non-normal shape beats an equally recalibrated normal. See the paired normal comparator. Passing research gates is separate from a runtime promotion record; marginal calibration does not establish a joint total/spread distribution or executable trading returns.
