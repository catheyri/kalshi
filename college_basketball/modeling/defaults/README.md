# Current basketball defaults

This release implements the user's December 30, 2026 request to promote meaningful improvements and consolidate the work into `main`. [registry.json](registry.json) is authoritative for current selection. Experiment reports preserve their original decisions and hashes; their earlier “defaults unchanged” or prospective promotion requirements are historical records, superseded for this release by the user's later instructions.

| Scope | Default | Evidence |
|---|---|---|
| Pregame pace | Richer context with stable season effects and slow drift | Pace MAE 3.166 → 3.115 possessions in the combined comparison |
| Pregame efficiency | Conference-only correction; v0 elsewhere | Home-margin bias +1.313 → +0.320; margin MAE 9.568 → 9.447 for the combined model |
| Pregame uncertainty | Selected `ctx0_p0_e2` | Combined average CRPS 8.068 → 8.004, better early-game interval coverage |
| Live simulation | Repaired and calibrated `live_fouls_v2`, raw efficiency update off | Earlier random halftime total bias −5.82 → +0.31; MAE 10.97 → 9.97 and CRPS 7.90 → 7.01 versus original live model |
| Supplied pregame market prices | Half winner-strength anchor for winners; full joint winner/total anchor for totals; half joint anchor for margins, using V2 | New 800-game evaluation promotes stronger totals: CRPS 6.444000 → 6.388702. Stronger winner/margin weights and tail calibration fail replication; retain their previous defaults. |

The pregame promotion rests on demonstrated historical development gains, not a new untouched prospective test. No multiweek evaluation is pending or scheduled. The V2 live evidence includes separate replay samples. Its earlier overtime-overprediction conclusion was invalidated by the [corrected V3 sampling investigation](../live_volume_ot_v3/report.md); the dated release retains that correction explicitly.

The live engine continues to use observed score, clock, possession, shot clock, bonus and pending penalties. Disabling raw efficiency updating does not remove game-state awareness. The promoted live engine already uses priors from the combined pregame model in historical replay; this release introduces no untested mathematical hybrid.

The first market-prior addition follows a [locked 200-development/700-evaluation study](../market_priors_v1/report.md), which promoted half weights. The [1,000-development/800-evaluation follow-up](../market_anchor_tails_v2/report.md) promotes a full fitted PPP adjustment for totals only: both periods improve, with pooled game/week intervals below zero and all checkpoint guardrails passing. Full winner and 75% margin weights fail temporal replication. Native total tails beat the recalibrated alternatives; Student-t margin calibration does not transfer consistently. No distribution family is changed.

Primary follow-up evaluation ends at the provisional four-minute cutoff, with two-minute diagnostics. Later forecasts still run with the same fixed pregame priors and are labeled outside that primary validation window. No betting cutoff is enforced. Very-late/OT engine research is deprioritized at the user's request. The market-aware route requires explicitly supplied, checked pregame prices; the ordinary `live` interface and cached historical `pregame` forecasts retain their behavior.

## Standard entry point

Use the dedicated live environment or install [the live runtime requirements](../live_v1/requirements.txt) in a fresh basketball environment. The pregame research environment uses NumPy 2.6; the Numba live environment uses NumPy 2.4.6. Keep those environments separate.

```bash
college_basketball/data/modeling/live_v1/.venv/bin/python college_basketball/modeling/defaults/predict.py status

college_basketball/data/modeling/live_v1/.venv/bin/python college_basketball/modeling/defaults/predict.py pregame --game-id 401813272 --draws 20000

college_basketball/data/modeling/live_v1/.venv/bin/python college_basketball/modeling/defaults/predict.py live --state college_basketball/modeling/live_v1/examples/halftime_blowout.json --draws 20000

college_basketball/data/modeling/live_v1/.venv/bin/python college_basketball/modeling/defaults/predict.py live --stdin --draws 20000
```

`live --stdin` keeps the model loaded and accepts JSONL states, weighted legal-state hypotheses, or complete observed NCAA prefixes using the existing `LiveSession` contract. Stream errors produce an explicit error record, not a silently substituted forecast. This is a supplied-state interface; an automatic live feed has not been connected.

`pregame` currently serves archived, as-of historical forecasts with continuous **regulation** score distributions. It exposes the promoted pace and PPP priors and fails explicitly for an unknown game. Current-season pregame fitting/ingestion and a unified final-market settlement forecast remain separate work. Do not interpret the cached historical artifact as a current team rating feed.

### Market-conditioned pregame and live forecasts

```bash
college_basketball/data/modeling/live_v1/.venv/bin/python college_basketball/modeling/defaults/predict.py market-live --state college_basketball/modeling/defaults/examples/market_live.json --draws 20000

college_basketball/data/modeling/live_v1/.venv/bin/python college_basketball/modeling/defaults/predict.py market-live --stdin --draws 20000
```

[The historical example](examples/market_live.json) supplies three objects: `pregame` (mapped game/team IDs, as-of timestamp, game day/season and original pace/PPP priors), `market` (game start, paired home/away execution probabilities and timestamps, optional over-total contract), and the observed `state`. Quote timestamps require time zones and must strictly precede recorded start minus five minutes, with age at that cutoff no more than five minutes. Prior availability must precede that cutoff. Prices use probability units 0–1; callers should provide same-timestamp quantity VWAP, not an arbitrary tied execution. The example's prior-availability timestamp is a declared historical input, not a recorded feed-receipt audit.

The first message fits and caches one pregame anchor per game. Later JSONL messages can contain just `state` with the same mapped IDs, day/season and original priors. Replacement snapshots and already-adjusted priors are rejected. Freshness refers to the frozen **pregame** cutoff; it does not mean refitting from live prices. Without a total quote, the total head uses the full winner-only shift while winner/margin retain half shifts. Invalid or stale winner quotes produce an explicit error; no market probability is invented.

For an unstarted zero-score state, `pregame_forecast: true` uses an equal mixture of the two initial possessions and requires an even draw count. Live mode respects the supplied observed possession. `total_line` and `home_handicap` are optional; a home −3.5 handicap is `-3.5`. This route currently accepts supplied states, including supported shot-clock/arrow uncertainty and known FT queues; prefix and explicit multi-state-mixture inputs remain on the existing `live` interface.

Output schema **2** uses winner-half for `winner`, joint-full for `total` and total-line probabilities, and joint-half for `home_margin` and spread probabilities. `target_priors` and `adjusted_ppp` identify each head. `heads_reconciled: false` is deliberate: these separately validated marginals do not constitute one reconciled joint score distribution.

**Joint-output migration:** the old top-level `joint_strict_over_cover` and `joint_total_margin_home_win_probability` fields are absent from the new default. `joint_reference` contains the coherent half-anchor distribution, its own total/margin summaries, line probabilities, home-win probability and joint cells. Its total differs from the promoted total head. Use it only when explicitly requesting that reference distribution; do not combine its cells with the promoted marginal probabilities. Python callers can use `MarketLiveSession(legacy_half=True)` to reproduce the old half-anchor comparison, labeled historical rather than default. No raw efficiency update, tempo/clock candidate or alternate normal/Student-t/skew distribution is activated.

`within_primary_validation_window` indicates pregame/H1/halftime or second-half states with at least 240 seconds remaining. It does not authorize or block bets. Every earlier forecast still includes the simulated finish and overtime; later-state forecasts keep their fixed priors and disclose the narrower validation scope.

Market anchoring improves the model; it has not established an edge over market prices. On the earlier 543 matched halftime games, winner Brier was 0.14470 before anchoring, 0.13938 after the selected partial anchor and 0.13676 for the market. The new stronger-total gains are concentrated pregame/H1/halftime; near four minutes, total CRPS worsens slightly (4.0429 → 4.0522), within the locked guardrail. Full winner anchoring now has a dedicated development-selected test, but its pooled interval crosses zero and March–April slightly worsens, so half remains default.

The new entry point is the default interface. Existing experiment CLIs deliberately keep their frozen behavior for reproduction. The portable `weights/` files contain fitted live parameters and selected historical forecasts, not raw datasets. They are versioned so a clean checkout can run these interfaces without the ignored research caches. Assets are checked against hashes at load time. `build_release.py` packages already evaluated results, performs no fitting, and refuses to overwrite a release.

## Experimental and not promoted

- **Full V3 shot-volume/OT calibration:** FGA/turnover/OREB matching improves, but late and OT total MAE worsen and FT underprediction remains. Do not promote isolated coefficients as an untested combination.
- **Observed-tempo-reference-only repair:** [current-combined-prior validation](../tempo_combined_priors_v1/report.md) improves fresh 2027 total CRPS 5.8055 → 5.7698 and passes late/OT safeguards. On identical repeated-cohort states, halftime bias still shifts +0.109 → −0.444, failing the locked absolute-bias limit. The older pregame priors did not explain that failure; no post-result routing or retuning was applied.
- **Exact-margin and final-clock OT repair:** [fresh 800-game validation](../live_ot_tactics_v1/report.md) identifies distinct down-1/2/3 shot choices and final-possession timing. The combined exact-margin repair improves total CRPS 5.9163 → 5.9081 with an interval crossing zero; the earlier halftime bias still changes +0.109 → −0.389. The clock extension improves close-late OT Brier and CRPS versus tempo alone, but also fails the overall-improvement and earlier-bias gates. Both remain experimental.
- **Stronger winner/margin anchors and market plus tempo/clock:** full total anchoring passed the [new dedicated test](../market_anchor_tails_v2/report.md) and is promoted. Full winner anchoring remains uncertain; 75% margin improves pooled CRPS but slightly worsens March–April and fails the locked repeat-period gate. The earlier tempo/clock addition still fails its broad engine gate and is not activated.
- **Fully connected pace uncertainty (`ctx1_p0.5_e2`):** the simpler selected uncertainty variant won validation.
- **Player/foul-trouble and richer live behavior features:** tested coarse features have small or inconsistent scoring gains. Player-quality-weighted injury/foul-out effects have not been tested.
- **Distribution alternatives:** [joint sampler comparison](../joint_sampler_v1/report.md) is complete. Student-t margin and skew-normal total calibration improvements are real in the inspected tails. The empirical sampler is competitive on ordinary joint total/spread lines but does not clearly beat that hybrid in the tails, and adds little beyond a Gaussian copula with identical empirical marginals. Only two games occupy both 1% tails. The cached regulation-pregame normal remains unchanged; target-specific marginal promotion does not require the same family to win every target. These older results concern regulation pregame outcomes; the separate final/live follow-up is below.
- **Market-conditioned live tail calibration:** the [new final-outcome study](../market_anchor_tails_v2/report.md) favors native simulator totals over recalibrated normal, Student-t and skew-normal. Student-t margins improve March–April but worsen November–December versus the same-anchor native simulator. Their fitted shape is near normal; narrower pregame tails look promising, but halftime calibration does not transfer. No retrospective phase-specific rule is promoted.

**Rejected at the user's request:** weak, shared and phase-centered live efficiency updates. They showed no consistent meaningful advantage over update-off and are no longer active candidates. The original frozen code and results remain historical evidence only; do not restart this line of work without a new request. Raw efficiency updating stays off by default.

### Target-specific distribution policy

The user explicitly supports choosing distributions separately by prediction target. A total-distribution improvement need not wait for the same family to win margin or moneyline tests. Skew-normal regulation totals and Student-t regulation margins remain the leading marginal combination; the existing hybrid already implements that distinction. Evaluate and promote each target on its own calibration and proper scores, while checking consistency when combining them into joint score outcomes.

Win probability is a separate binary target and needs direct Brier/log-loss and calibration tests, including favorite/underdog slices. It must account for the winner of regulation ties and agree with the sign of the final-margin distribution. Regulation-tail calibration alone does not establish final moneyline calibration. A separately calibrated win head is allowed, but any reconciliation with score paths must itself be tested. Final-market totals likewise need overtime-inclusive validation; the archived marginal tail studies concern regulation outcomes.

Failed fast/slow interactions, aggressive personnel-driven drift, global efficiency correction and obsolete positive raw-efficiency updates remain archived comparisons, not active default candidates. Their presence on `main` is not an endorsement.

## Verification

```bash
college_basketball/data/modeling/live_v1/.venv/bin/python -m unittest discover -s college_basketball/modeling/defaults -p 'test_*.py'
```

The release checks compare packaged live paths with V2 under identical seeds, reproduce all packaged pregame means/covariances, verify model selection and disabled updating, and exercise fresh-checkout inference. See [verification.json](verification.json). Raw datasets and training caches remain local under ignored `college_basketball/data/`; source hashes are retained for rebuilding and auditing.

The original market addition retains its portable golden-path fixtures and [historical verification record](market_verification.json). The stronger-total release has **19 passing runtime tests**, with eight additional frozen-state oracles, target-specific fallback, integer pushes and reference-joint coherence checks. A clean temporary copy forecasts without ignored data. See [strong_total_verification.json](strong_total_verification.json). Fitted live weights are unchanged; per-game market adjustments are recomputed only from the supplied pregame packet.
