# Market-prior evidence tables

Generated from frozen saved forecasts. Lower losses are better; negative paired changes favor the candidate. Primary averages give each game equal weight after averaging its available prespecified checkpoints. The 2027 season below means November–December 2026.

## Development choice (200 games)

| Prior | Winner Brier | Total CRPS | Margin CRPS |
|---|---:|---:|---:|
| model | 0.1186 | 6.4904 | 4.1721 |
| winner_half | 0.1166 | 6.4912 | 4.0790 |
| winner_full | 0.1176 | 6.4977 | 4.1118 |
| joint_half | 0.1168 | 6.4187 | 4.0770 |
| joint_full | 0.1182 | 6.4244 | 4.1203 |

Frozen target choices: `{'winner': 'winner_half', 'total': 'joint_half', 'margin': 'joint_half'}`. Half means half the fitted PPP shift, not a 50/50 probability mixture.

## Primary temporal validation

| Period | Target | Current default | Selected prior | Selected prior + repair | Full winner anchor |
|---|---|---:|---:|---:|---:|
| Mar–Apr 2026 | winner | 0.1228 | 0.1183 | 0.1178 | 0.1160 |
| Mar–Apr 2026 | total | 6.1332 | 6.0375 | 6.0310 | 6.1147 |
| Mar–Apr 2026 | margin | 4.1521 | 4.0935 | 4.0880 | 4.1207 |
| Nov–Dec 2026 | winner | 0.1120 | 0.1061 | 0.1060 | 0.1036 |
| Nov–Dec 2026 | total | 6.0402 | 5.8850 | 5.8791 | 6.0304 |
| Nov–Dec 2026 | margin | 4.3553 | 4.1028 | 4.0972 | 4.0336 |

## Paired primary changes

| Period | Target | Contrast | Change [game 95% CI] | Change [week 95% CI] |
|---|---|---|---|---|
| Mar–Apr 2026 | winner | prior_vs_default | -0.00443 [-0.00645, -0.00239] | -0.00443 [-0.00481, -0.00322] |
| Mar–Apr 2026 | winner | repair_with_prior | -0.00053 [-0.00101, -0.00006] | -0.00053 [-0.00193, -0.00022] |
| Mar–Apr 2026 | total | prior_vs_default | -0.09565 [-0.17118, -0.02115] | -0.09565 [-0.15291, -0.08284] |
| Mar–Apr 2026 | total | repair_with_prior | -0.00658 [-0.02910, +0.01706] | -0.00658 [-0.04804, +0.00952] |
| Mar–Apr 2026 | margin | prior_vs_default | -0.05861 [-0.10758, -0.00746] | -0.05861 [-0.19693, -0.02434] |
| Mar–Apr 2026 | margin | repair_with_prior | -0.00543 [-0.01369, +0.00296] | -0.00543 [-0.01206, +0.00572] |
| Nov–Dec 2026 | winner | prior_vs_default | -0.00595 [-0.00800, -0.00377] | -0.00595 [-0.00755, -0.00469] |
| Nov–Dec 2026 | winner | repair_with_prior | -0.00007 [-0.00046, +0.00031] | -0.00007 [-0.00042, +0.00026] |
| Nov–Dec 2026 | total | prior_vs_default | -0.15517 [-0.22892, -0.08785] | -0.15517 [-0.24345, -0.07635] |
| Nov–Dec 2026 | total | repair_with_prior | -0.00594 [-0.02747, +0.01664] | -0.00594 [-0.02328, +0.01267] |
| Nov–Dec 2026 | margin | prior_vs_default | -0.25243 [-0.32268, -0.18120] | -0.25243 [-0.35104, -0.18015] |
| Nov–Dec 2026 | margin | repair_with_prior | -0.00558 [-0.01262, +0.00135] | -0.00558 [-0.01146, -0.00019] |
| Pooled 700 games | winner | prior_vs_default | -0.00530 [-0.00689, -0.00371] | -0.00530 [-0.00642, -0.00452] |
| Pooled 700 games | winner | repair_with_prior | -0.00026 [-0.00057, +0.00003] | -0.00026 [-0.00060, -0.00000] |
| Pooled 700 games | total | prior_vs_default | -0.12966 [-0.18011, -0.08257] | -0.12966 [-0.20212, -0.08396] |
| Pooled 700 games | total | repair_with_prior | -0.00621 [-0.02274, +0.00948] | -0.00621 [-0.02236, +0.00679] |
| Pooled 700 games | margin | prior_vs_default | -0.16937 [-0.21669, -0.12423] | -0.16937 [-0.28321, -0.09334] |
| Pooled 700 games | margin | repair_with_prior | -0.00552 [-0.01075, -0.00026] | -0.00552 [-0.01021, -0.00024] |

## Halftime

| Period | Target | Current default | Selected prior | Selected prior + repair |
|---|---|---:|---:|---:|
| Mar–Apr 2026 | winner | 0.1376 | 0.1334 | 0.1331 |
| Mar–Apr 2026 | total | 7.0980 | 7.0426 | 7.0391 |
| Mar–Apr 2026 | margin | 5.0068 | 4.9626 | 4.9447 |
| Nov–Dec 2026 | winner | 0.1268 | 0.1212 | 0.1209 |
| Nov–Dec 2026 | total | 6.7161 | 6.5849 | 6.5725 |
| Nov–Dec 2026 | margin | 5.1888 | 4.9801 | 4.9816 |

## Last two minutes

| Period | Target | Current default | Selected prior | Selected prior + repair |
|---|---|---:|---:|---:|
| Mar–Apr 2026 | winner | 0.0488 | 0.0486 | 0.0482 |
| Mar–Apr 2026 | total | 2.9942 | 3.0095 | 3.0139 |
| Mar–Apr 2026 | margin | 1.5295 | 1.5278 | 1.5276 |
| Nov–Dec 2026 | winner | 0.0441 | 0.0439 | 0.0437 |
| Nov–Dec 2026 | total | 2.6896 | 2.6918 | 2.6849 |
| Nov–Dec 2026 | margin | 1.4147 | 1.4128 | 1.4114 |

## Last two minutes, score margin ≤8

| Period | Target | Current default | Selected prior | Selected prior + repair |
|---|---|---:|---:|---:|
| Mar–Apr 2026 | winner | 0.0855 | 0.0851 | 0.0844 |
| Mar–Apr 2026 | total | 3.7900 | 3.8088 | 3.8134 |
| Mar–Apr 2026 | margin | 1.6937 | 1.6870 | 1.6868 |
| Nov–Dec 2026 | winner | 0.0889 | 0.0885 | 0.0883 |
| Nov–Dec 2026 | total | 3.8772 | 3.8811 | 3.8664 |
| Nov–Dec 2026 | margin | 1.7289 | 1.7220 | 1.7185 |

## Matched market benchmarks

Only rows with a valid matched execution-price benchmark enter each row. Halftime prices are from the break; no stale pregame price is treated as a live benchmark.

| Period | State / metric | Games | Market | Current default | Selected prior | Selected + repair | Selected − market [game 95% CI] |
|---|---|---:|---:|---:|---:|---:|---|
| Mar–Apr 2026 | pregame / win_brier | 300 | 0.1838 | 0.1996 | 0.1883 | 0.1871 | +0.00453 [+0.00028, +0.00837] |
| Mar–Apr 2026 | pregame / total_line_brier | 278 | 0.2501 | 0.2695 | 0.2553 | 0.2542 | +0.00521 [-0.00341, +0.01386] |
| Mar–Apr 2026 | pregame / spread_line_brier | 287 | 0.2477 | 0.2578 | 0.2497 | 0.2487 | +0.00198 [-0.00299, +0.00666] |
| Mar–Apr 2026 | halftime / win_brier | 279 | 0.1365 | 0.1413 | 0.1370 | 0.1368 | +0.00046 [-0.00478, +0.00586] |
| Nov–Dec 2026 | pregame / win_brier | 400 | 0.1531 | 0.1742 | 0.1586 | 0.1590 | +0.00554 [+0.00073, +0.00982] |
| Nov–Dec 2026 | pregame / total_line_brier | 373 | 0.2457 | 0.2714 | 0.2542 | 0.2547 | +0.00857 [+0.00115, +0.01674] |
| Nov–Dec 2026 | pregame / spread_line_brier | 385 | 0.2466 | 0.2788 | 0.2589 | 0.2578 | +0.01229 [+0.00493, +0.02000] |
| Nov–Dec 2026 | halftime / win_brier | 264 | 0.1370 | 0.1483 | 0.1419 | 0.1418 | +0.00491 [-0.00032, +0.01032] |
| Pooled | pregame / win_brier | 700 | 0.1662 | 0.1851 | 0.1713 | 0.1710 | +0.00510 [+0.00201, +0.00846] |
| Pooled | pregame / total_line_brier | 651 | 0.2476 | 0.2706 | 0.2547 | 0.2545 | +0.00713 [+0.00134, +0.01282] |
| Pooled | pregame / spread_line_brier | 672 | 0.2471 | 0.2698 | 0.2550 | 0.2539 | +0.00789 [+0.00306, +0.01304] |
| Pooled | halftime / win_brier | 543 | 0.1368 | 0.1447 | 0.1394 | 0.1392 | +0.00262 [-0.00116, +0.00644] |

## Secondary line, tail and joint scores

These are diagnostics, not evaluation-selected alternatives. Tail thresholds are shared baseline quantiles, rounded to half points. Each joint score uses one arm's coherent paths; it does not splice separately selected probability heads.

| Period | Metric | Current default | Winner half | Joint half | Repair + joint half |
|---|---|---:|---:|---:|---:|
| Mar–Apr 2026 | total_line_brier | 0.17082 | 0.17003 | 0.16630 | 0.16595 |
| Mar–Apr 2026 | spread_line_brier | 0.16142 | 0.15776 | 0.15822 | 0.15774 |
| Mar–Apr 2026 | total_tail_brier | 0.05721 | 0.05718 | 0.05724 | 0.05732 |
| Mar–Apr 2026 | margin_tail_brier | 0.04734 | 0.04726 | 0.04727 | 0.04721 |
| Mar–Apr 2026 | joint_brier | 0.52064 | 0.51690 | 0.51310 | 0.51206 |
| Nov–Dec 2026 | total_line_brier | 0.15334 | 0.15274 | 0.14753 | 0.14744 |
| Nov–Dec 2026 | spread_line_brier | 0.16576 | 0.15810 | 0.15818 | 0.15764 |
| Nov–Dec 2026 | total_tail_brier | 0.05624 | 0.05626 | 0.05578 | 0.05569 |
| Nov–Dec 2026 | margin_tail_brier | 0.04704 | 0.04616 | 0.04621 | 0.04614 |
| Nov–Dec 2026 | joint_brier | 0.50714 | 0.49835 | 0.49323 | 0.49213 |

## Halftime bias and overtime

Total bias is predicted minus actual. OT below is the probability of entering any future overtime, not conditional OT scoring. This table uses the total-selected joint-half prior consistently.

| Period | Metric | Current default | Joint half | Repair + joint half |
|---|---|---:|---:|---:|
| Mar–Apr 2026 | total_bias | 0.61121 | -0.46489 | -0.85985 |
| Mar–Apr 2026 | ot_probability | 0.04825 | 0.04610 | 0.05232 |
| Mar–Apr 2026 | ot_outcome | 0.05686 | 0.05686 | 0.05686 |
| Mar–Apr 2026 | ot_brier | 0.05271 | 0.05255 | 0.05248 |
| Nov–Dec 2026 | total_bias | 0.97225 | 0.52914 | 0.10538 |
| Nov–Dec 2026 | ot_probability | 0.04174 | 0.03976 | 0.04467 |
| Nov–Dec 2026 | ot_outcome | 0.05750 | 0.05750 | 0.05750 |
| Nov–Dec 2026 | ot_brier | 0.05367 | 0.05365 | 0.05342 |

## Locked decision checks

| Target / comparison | Passes all declared checks? | Failed checks |
|---|---|---|
| winner/prior_vs_default | Yes | None |
| winner/repair_with_prior | No | pooled_game_interval |
| winner/combined_vs_default | Yes | None |
| total/prior_vs_default | Yes | None |
| total/repair_with_prior | No | pooled_game_interval, pooled_week_interval |
| total/combined_vs_default | Yes | None |
| margin/prior_vs_default | Yes | None |
| margin/repair_with_prior | Yes | None |
| margin/combined_vs_default | Yes | None |
| engine_overall | No | winner, total, test_mar_apr_2026_absolute_halftime_bias |

## Independent anchoring error

All evaluated pregame draws use a seed independent of fitting. Joint-full independent audits are available on development only because the frozen evaluation chose joint-half. Individual price-fitting errors and bracket/monotonicity flags never remove a game.

| Period | Anchor / target | Games | Median absolute probability error | 95th percentile | Maximum |
|---|---|---:|---:|---:|---:|
| development | default__winner_full/winner | 200 | 0.83 pp | 2.93 pp | 4.71 pp |
| development | default__joint_full/winner | 200 | 0.86 pp | 2.52 pp | 4.35 pp |
| development | default__joint_full/total | 151 | 1.03 pp | 3.05 pp | 4.34 pp |
| test_mar_apr_2026 | default__winner_full/winner | 300 | 0.93 pp | 3.14 pp | 5.39 pp |
| replication_2027 | default__winner_full/winner | 400 | 0.79 pp | 2.74 pp | 4.38 pp |

900 games; 5,684 states; 98,312,192 evaluation/development simulation paths and 23,277,568 fitting paths. Outside-bracket games: 0. Games with sampled >3pp nonmonotonic fitting reversals: 25. These are Monte Carlo fitting flags, not outcome-based exclusions.

For checkpoint-level numbers, first-OT/pending-FT diagnostics, availability-restricted sensitivity, calibration and every paired interval, see [summary.json](results/summary.json), [audit.json](results/audit.json) and [state_coverage.json](results/state_coverage.json). Historical execution prices and recorded event timestamps do not establish executable returns or feed latency. Reused historical seasons and sparse overtime states limit confirmation strength.
