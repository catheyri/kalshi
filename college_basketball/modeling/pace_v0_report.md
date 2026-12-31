# First pace model: chronological evaluation

Selected on season **2025** and tested on **2026**: `combined_rotation_hflat_l5_r0.5`. Test MAE is **3.166 possessions per team**, RMSE **4.028**, over **5,157 strict-label games**. These are regulation possessions, not points or total possessions across both teams.

## Dataset and scope

The unchanged frozen v3.2 validator was applied to all **18,835 completed scheduled games** in seasons ending 2024–2026. Outputs: **16,573 strict**, **1,928 estimated**, and **334 unavailable** labels. This is automated eligibility, not independently established accuracy. Estimated labels retain the pre-existing heuristic reliability weights; they never replace strict labels.

| Season | Conference-identified games | Strict | Estimated | Unavailable |
| --- | ---: | ---: | ---: | ---: |
| 2024 | 5,726 | 4,967 | 599 | 160 |
| 2025 | 5,764 | 5,115 | 593 | 56 |
| 2026 | 5,752 | 5,157 | 556 | 39 |

The model cohort requires both ESPN conference IDs to be present. This is a documented conference-identified scope, not an independently complete NCAA division-membership crosswalk. Unmatched games remain in the dataset denominator. Overtime games use certified/estimated counts from the first two periods only. Counts are averaged across teams and can be half-integers. No possession duration or current lineup is inferred from these labels.

## Chronological design

- 2024 initializes history; 2025 chooses hyperparameters; 2026 tests locked finalists.
- Every prediction uses games with start dates at least two UTC calendar dates earlier. The intervening full-day gap protects against overnight completion; ratings, player features and baselines share the same cutoff.
- Within-season ratings update in the test year using the fixed algorithm. Previous-season priors use flat fits and the selected carryover; no 2026 result enters 2025 tuning.
- There are 60 hyperparameter combinations per feature variant/training lane, 360 total: half-life flat/14/30/60/120 days; team penalty 1/5/15/40; carryover 0/.5/1.
- Both training lanes are scored unweighted on the same strict-label games. Added estimates affect training only; their separate test errors are diagnostic.
- Among flat and decayed finalists for a lane/variant, flat is retained unless the paired validation MAE interval favors decay. The final model is then chosen by validation MAE across these candidates.
- Reconstruction researchers previously inspected samples across these seasons. This is a first locked predictive-model test, not untouched raw-data research or a live trading backtest.

## Flat versus decay

All hyperparameters below were chosen on 2025, including the decayed alternative. Negative test ΔMAE favors decay. Intervals resample complete calendar-week blocks; they do not adjust for model search, multiple comparisons, or every form of cross-week/team dependence.

| Training | Features | Flat λ / carryover | Decay days / λ / carryover | Flat val MAE | Decay val MAE | Flat test MAE | Decay test MAE | Test ΔMAE [95% interval] |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| strict | team | 5 / 0.5 | 14 / 1 / 0.5 | 3.286 | 3.200 | 3.375 | 3.195 | -0.180 [-0.235, -0.130] |
| strict | calendar | 5 / 0.5 | 30 / 1 / 0.5 | 3.167 | 3.147 | 3.196 | 3.154 | -0.041 [-0.073, -0.010] |
| strict | rotation | 5 / 0.5 | 30 / 1 / 0.5 | 3.158 | 3.143 | 3.173 | 3.141 | -0.032 [-0.065, 0.002] |
| combined | team | 5 / 0.5 | 14 / 1 / 0.5 | 3.290 | 3.196 | 3.376 | 3.183 | -0.194 [-0.249, -0.145] |
| combined | calendar | 5 / 0.5 | 30 / 1 / 0.5 | 3.162 | 3.141 | 3.187 | 3.139 | -0.047 [-0.080, -0.016] |
| combined | rotation | 5 / 0.5 | 30 / 1 / 0.5 | 3.153 | 3.136 | 3.166 | 3.127 | -0.039 [-0.072, -0.007] |

## Calendar and rotation alternatives

`team` fits two additive team pace effects and a league baseline. `calendar` adds conference-game status, season progress, neutral venue, and a pregame strength-mismatch proxy (difference in shrunk prior scoring margins). `rotation` additionally uses prior player-minute-share changes and their missingness. These are feature bundles; any improvement cannot be attributed to a single feature without another preregistered ablation.

Rotation change is total variation between a team's last three completed games' minute shares and its earlier-season shares, requiring at least three usable earlier games and usable last-three boxes. Only prior dates enter it. This measures a change in rotation, not which players inherently speed up or slow down play. It is not an on-court player-effect model.

| Comparison | Test ΔMAE | 95% week-block interval |
| --- | ---: | --- |
| strict/flat/calendar-minus-team | -0.180 | [-0.236, -0.125] |
| strict/flat/rotation-minus-calendar | -0.023 | [-0.046, -0.006] |
| strict/decay/calendar-minus-team | -0.041 | [-0.073, -0.008] |
| strict/decay/rotation-minus-calendar | -0.013 | [-0.033, 0.002] |
| combined/flat/calendar-minus-team | -0.190 | [-0.246, -0.133] |
| combined/flat/rotation-minus-calendar | -0.020 | [-0.043, -0.004] |
| combined/decay/calendar-minus-team | -0.043 | [-0.078, -0.008] |
| combined/decay/rotation-minus-calendar | -0.013 | [-0.033, 0.002] |

Player-box audit: 37,617 usable team-game minute-share distributions. Exclusions: `{'ambiguous_player_identity': 39, 'team_minute_sum_mismatch': 4}`. Printed minute totals have tolerance for rounding, and correct minute totals do not prove correct identities or retrospective availability. No coaching-history dataset is present.

## Baselines and selected-model slices

| Model | Test MAE | Test RMSE | Bias |
| --- | ---: | ---: | ---: |
| league | 4.044 | 5.049 | 1.169 |
| unadjusted_team_average | 3.591 | 4.506 | 1.191 |
| selected | 3.166 | 4.028 | 0.038 |

The league benchmark updates its mean from earlier strict games; the raw-team benchmark averages each team's shrunk prior observed pace without opponent adjustment. Neither uses current-game outcomes.

| Slice | Games | MAE | Bias |
| --- | ---: | ---: | ---: |
| conference: conference | 3283 | 3.031 | -0.010 |
| conference: nonconference | 1874 | 3.404 | 0.122 |
| month: 01 | 1375 | 3.023 | 0.264 |
| month: 02 | 1211 | 2.988 | -0.088 |
| month: 03 | 587 | 3.075 | -0.349 |
| month: 04 | 13 | 3.491 | -2.355 |
| month: 11 | 1113 | 3.602 | 0.380 |
| month: 12 | 858 | 3.138 | -0.286 |
| experience: 0-4 | 779 | 3.726 | 0.355 |
| experience: 15+ | 2891 | 3.027 | -0.000 |
| experience: 5-14 | 1487 | 3.144 | -0.053 |
| rotation: high (>=.20) | 499 | 2.906 | 0.004 |
| rotation: low (<.20) | 3692 | 3.076 | -0.070 |
| rotation: unavailable | 966 | 3.643 | 0.472 |
| mismatch: high (>=10 points) | 913 | 3.205 | -0.065 |
| mismatch: low (<10 points) | 4244 | 3.158 | 0.061 |
| special_fouls: ordinary | 3539 | 3.125 | 0.218 |
| special_fouls: special | 1618 | 3.256 | -0.354 |
| overtime: OT | 281 | 3.121 | 1.353 |
| overtime: regulation | 4876 | 3.169 | -0.037 |

## Schedule-change diagnostics

These are descriptive averages over the test cohort, not causal decomposition. Teams, dates, game states and eligibility differ between the groups; even opponent-adjusted effects evolve as additional evidence arrives.

| Group | Observed pace | Predicted pace | Baseline | Team effects sum | Context effect | Actual minus predicted |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| conference | 67.218 | 67.208 | 69.369 | -0.034 | -2.127 | 0.010 |
| nonconference | 69.438 | 69.560 | 69.380 | 0.047 | 0.133 | -0.122 |

Among 1090 team-seasons with at least five strict games in each period, raw January–April pace minus November–December pace averaged -1.783; median absolute team change was 2.028. This raw change combines schedule, strategy, personnel, noise and selection. It does not establish within-team form changes.

## What this can and cannot establish

- A flat-weight model is a serious structural alternative. Even if a 120-day half-life helps, that does not establish rapid changes in form: an observation 120 days old still retains half its weight.
- Conference/calendar and lagged-rotation comparisons test prediction, not the causal reason pace changes. A weak rotation-change proxy result does not rule out directional player effects.
- The half-life/shrinkage/carryover grid is finite; settings on its edges are not proven global optima. Do not change this model after looking at the 2026 scores and call the same season a fresh test.
- Missing labels and conference IDs can create selection bias. The approximate-label lane is a sensitivity test, not a correction for all missingness.
- No reliable coach identifiers, possession-duration labels, or possession-aligned player effects were added. Published research motivates coach priors and separate offensive/defensive timing, but neither is tested by this first model.
- Output is an expected regulation possession count. It is not a calibrated full score distribution, a live feed, an injury-aware current-season forecast, or evidence of betting profitability.

Pomeroy reports the usefulness of head-coach history for preseason tempo in his [2015 methodology](https://kenpom.com/blog/2016-preseason-ratings/), and documents offensive possession-length persistence in [his 2013 study](https://kenpom.com/blog/behold-average-possession-length/). Those historical findings support the user's structural hypothesis but do not settle our empirical comparison.

## Reproduction and evidence

See [modeling README](README.md) for commands and prediction usage. Saved evidence: [configuration](configs/pace_v0.json), [run manifest](results/pace_v0/run_manifest.json), [validation grid](results/pace_v0/validation_grid.json), [locked selection](results/pace_v0/selection.json), [test results](results/pace_v0/test_results.json), [exported model](results/pace_v0/model.json), and [data audit](results/pace_v0/data_audit.json). Large labels and per-game predictions remain under ignored `data/modeling/pace_v0/`.

Source attribution: SportsDataverse NCAA-derived/ESPN-derived archives and ESPN player-box releases. All raw input files, reconstruction engine/validator and reference caches were hash-verified; no possession reconstruction code or original raw data was changed.
