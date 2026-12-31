# Partial market anchoring improves the model; the tempo/clock repair stays experimental

**Decision:** promote the development-selected partial market priors when validated pregame prices are supplied, using the existing V2 live engine. Winner probabilities use half of the fitted winner-strength shift; total and margin distributions use half of the joint winner/total shift. The standard runtime now provides this through `predict.py market-live`. The cached historical pregame interface, unconditioned live route and all fitted live weights retain their behavior.

The tempo/exact-margin/final-clock candidate did not pass its broader promotion gate. Full winner anchoring was better on the evaluation games, but replacing the development-selected half weight after seeing those outcomes would be another selection step. It remains a candidate for a separately recorded test.

## Design and scope

We selected 200 development games from November 2025–February 2026, then froze the target-specific choice before evaluating 300 games from March 1–April 4, 2026 and 400 from November 2–December 23, 2026 (the **2027 season**). These seasons have appeared in earlier research. The later groups are held out from this new fit, not pristine unseen historical data.

The [protocol](results/protocol.json) fixes selection, fitting, six primary checkpoints, bootstrap units and promotion safeguards. The [selection lock](results/selection_locked.json) records the chosen weights and source hashes. A [secondary halftime-market benchmark](results/halftime_benchmark_locked.json) was locked before development scoring and never affected selection. Winners, totals and margins were evaluated separately. Repeated states are averaged within game before games receive equal weight; confidence intervals resample games or calendar weeks.

All 900 games passed mapped-team and final-score identity checks and pregame timing checks. Winner executions are strictly before recorded start minus five minutes, at most five minutes old at that cutoff, and aggregated by quantity VWAP for tied timestamps. There are 802 usable pregame total contracts and 832 spread contracts. Missing totals use the declared winner-only fallback. All sampled games remain in the experiment.

The causal replay retained 5,684 usable states, including 898 halftimes, separate first-OT and pending-FT states. It preserved usable stretches when a particular clock checkpoint was ambiguous. Every game's full-game FGA and FTA matched the official boxes; seven raw remaining-point labels disagreed with official scoring and the replay's existing official-score labels remained authoritative. No such label enters inference. We ran 98.3 million forecast paths plus 23.3 million outcome-blind fitting paths. Every final path completed without a tie and never reduced an observed team score.

Both engines receive exactly the same priors. All per-game market fitting uses the default engine, so the repaired engine does not receive a separately optimized strength advantage. Pregame first possession is marginalized equally. Evaluation seeds are independent of fitting seeds; all arms use matched forecast seeds. Raw observed-efficiency updating remains off.

## Results that justify the partial anchors

Lower is better. These are game-weighted averages across pregame, H1 10:00, halftime, H2 10:00, H2 2:00 and H2 0:30.

| Evaluation period | Target | Previous default | Selected partial anchor | Change |
|---|---|---:|---:|---:|
| March–April 2026, 300 games | Winner Brier | 0.122768 | 0.118339 | −0.004429 |
| March–April 2026, 300 games | Total CRPS | 6.133188 | 6.037541 | −0.095647 |
| March–April 2026, 300 games | Margin CRPS | 4.152070 | 4.093457 | −0.058613 |
| November–December 2026, 400 games | Winner Brier | 0.112025 | 0.106075 | −0.005950 |
| November–December 2026, 400 games | Total CRPS | 6.040161 | 5.884992 | −0.155169 |
| November–December 2026, 400 games | Margin CRPS | 4.355261 | 4.102828 | −0.252433 |

Pooled paired changes and game-bootstrap 95% intervals are:

- Winner Brier: **−0.005298 [−0.006890, −0.003708]**, about a 4.5% loss reduction.
- Total CRPS: **−0.129660 [−0.180112, −0.082575]**, about 2.1%.
- Margin CRPS: **−0.169368 [−0.216685, −0.124234]**, about 4.0%.

The week-cluster intervals also exclude zero for all three targets. Both temporal cohorts improve, and all declared halftime/late deterioration limits pass. This evidence supports the tested partial correction without requiring a new multiweek prospective evaluation.

“Half” means halving the fitted PPP correction, not averaging model and market probabilities. Winner-only anchoring preserves pace and PPP sum. The joint anchor adds a common PPP shift to match the pregame total contract's exceedance probability, then halves both adjustments. It attributes the market total correction to PPP, not pace; that decomposition is a design choice rather than a uniquely identified market fact.

![Checkpoint comparison](checkpoint_comparison.png)

## Where it does not help much

Benefits are largest pregame and through midgame. At halftime, pooled winner Brier improves **0.131406 → 0.126448**, total CRPS **6.879442 → 6.780692**, and margin CRPS **5.110955 → 4.972618**.

In the final two minutes, winner and margin improvements are small. Total CRPS slightly worsens **2.820470 → 2.828277**, inside the predeclared tolerance, and total bias changes **−0.803 → −0.877 points**. The anchors improve the starting information; they do not repair late fouling, clock use or overtime-entry behavior. The runtime does not apply a retrospectively chosen late-game switch.

## Improvement over our model is not superiority to the market

On the 543 games with aligned halftime executions:

| Halftime winner forecast | Brier |
|---|---:|
| Previous simulator | 0.14470 |
| Selected partial winner anchor | 0.13938 |
| Full winner anchor, fixed comparison | 0.13664 |
| Contemporaneous market executions | 0.13676 |

Selected partial anchoring minus market is **+0.00262**, 95% interval **[−0.00116,+0.00644]**. Full anchoring is approximately level with the market here, not established as superior. At pregame, the partial models are measurably worse than the corresponding market winner, total and spread execution-price benchmarks. These results support improving the simulator's inputs; they do not establish a betting edge.

The full winner anchor also beats the selected half anchor on pooled evaluation winner Brier (**0.108890 versus 0.111331**). Development favored half (**0.116604 versus 0.117606**), so we preserve that selection. A finer weight comparison or a separately tested full-winner policy is a sensible next experiment, not a result already validated by this evaluation.

## The repair's added value is still too small and uneven

Under identical selected market priors, the tempo/exact-margin/final-clock repair changes pooled total CRPS by **−0.006212 [−0.022736,+0.009478]**. Its winner-Brier game interval also crosses zero. Margin CRPS improves by a small **−0.005520 [−0.010750,−0.000261]**, but the predeclared broad engine gate requires more than that target alone.

March–April halftime total bias worsens **−0.465 → −0.860**, an absolute-bias increase of 0.395, exceeding the 0.20 limit. November–December bias improves **+0.529 → +0.105**. The mixed transfer result is not resolved by market priors.

OT entry remains underpredicted. With selected joint priors, halftime OT probability is **4.61% versus 5.69% observed** in March–April and **3.98% versus 5.75%** in November–December. The repair raises these to 5.23% and 4.47% but does not solve the second cohort. First-OT diagnostics are small; their complete results are retained rather than overinterpreted.

## Tail and joint outcomes

Actual total/spread line scores and four-cell joint scores improve in both periods under joint-half anchoring. Tail Brier results are smaller and mixed: total-tail loss is approximately unchanged in March–April, while the November–December total and margin tails improve. This is not a new validation of Student-t, skew-normal or empirical residual distributions. Those candidates are unchanged.

All joint total/spread evaluations use one coherent set of paths. The separately selected winner head is not silently substituted into that joint distribution. The runtime explicitly returns the heads separately, the joint paths' own winner probability, and `heads_reconciled: false`.

## Runtime promotion, verification and remaining limits

The [standard runtime](../defaults/README.md#market-conditioned-pregame-and-live-forecasts) validates game/team identity, price freshness at the fixed pregame cutoff, prior availability and total direction/strike. It freezes each game's snapshot, rejects later replacement or double-applied priors, and exposes pregame and supplied-state live forecasts. Known pending FTs and supported clock/arrow uncertainty remain legal state inputs. It does not automatically ingest current ratings, market quotes or a live feed.

Six study tests and fifteen portable runtime tests passed. The new runtime reproduces the frozen study's fitted adjustments and 2,048-path forecasts exactly, including the missing-total fallback. It also ran in a temporary checkout containing only code and versioned weights, with no `data/` directory. Future-label isolation, initial-possession mixing, stale/future quote rejection, identity errors and JSONL recovery are tested.

Independent full-anchor fitting audits have median probability errors around 0.8–1.0 percentage points and 95th percentiles around 2.7–3.1 points. Twenty-five games had sampled nonmonotonic fitting reversals; none were excluded, and none had a target outside the sampled bracket. Caller timestamps are checked for consistency, not certified as actual feed-receipt times. Historical executions are not executable bid/ask quotes, and no profit or fill-quality claim follows.

Detailed [evidence tables](evidence_tables.md), [coverage](results/state_coverage.json), [audit](results/audit.json), [machine-readable comparisons](results/summary.json) and [promotion record](results/promotion.json) are retained. The frozen scoring files' `defaults_changed: false` records the evaluation stage; the separate promotion record documents the subsequent conditional runtime addition. All earlier experiment manifests and fitted live assets remain unchanged.
