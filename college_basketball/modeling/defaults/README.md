# Current basketball defaults

This release implements the user's December 30, 2026 request to promote meaningful improvements and consolidate the work into `main`. [registry.json](registry.json) is authoritative for current selection. Experiment reports preserve their original decisions and hashes; their earlier “defaults unchanged” or prospective promotion requirements are historical records, superseded for this release by the user's later instructions.

| Scope | Default | Evidence |
|---|---|---|
| Pregame pace | Richer context with stable season effects and slow drift | Pace MAE 3.166 → 3.115 possessions in the combined comparison |
| Pregame efficiency | Conference-only correction; v0 elsewhere | Home-margin bias +1.313 → +0.320; margin MAE 9.568 → 9.447 for the combined model |
| Pregame uncertainty | Selected `ctx0_p0_e2` | Combined average CRPS 8.068 → 8.004, better early-game interval coverage |
| Live simulation | Repaired and calibrated `live_fouls_v2`, raw efficiency update off | Earlier random halftime total bias −5.82 → +0.31; MAE 10.97 → 9.97 and CRPS 7.90 → 7.01 versus original live model |

The pregame promotion rests on demonstrated historical development gains, not a new untouched prospective test. No multiweek evaluation is pending or scheduled. The V2 live evidence includes separate replay samples. Its earlier overtime-overprediction conclusion was invalidated by the [corrected V3 sampling investigation](../live_volume_ot_v3/report.md); the dated release retains that correction explicitly.

The live engine continues to use observed score, clock, possession, shot clock, bonus and pending penalties. Disabling raw efficiency updating does not remove game-state awareness. The promoted live engine already uses priors from the combined pregame model in historical replay; this release introduces no untested mathematical hybrid.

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

The new entry point is the default interface. Existing experiment CLIs deliberately keep their frozen behavior for reproduction. The portable `weights/` files contain fitted live parameters and selected historical forecasts, not raw datasets. They are versioned so a clean checkout can run these interfaces without the ignored research caches. Assets are checked against hashes at load time. `build_release.py` packages already evaluated results, performs no fitting, and refuses to overwrite a release.

## Experimental and not promoted

- **Full V3 shot-volume/OT calibration:** FGA/turnover/OREB matching improves, but late and OT total MAE worsen and FT underprediction remains. Do not promote isolated coefficients as an untested combination.
- **Observed-tempo-reference-only repair:** [current-combined-prior validation](../tempo_combined_priors_v1/report.md) improves fresh 2027 total CRPS 5.8055 → 5.7698 and passes late/OT safeguards. On identical repeated-cohort states, halftime bias still shifts +0.109 → −0.444, failing the locked absolute-bias limit. The older pregame priors did not explain that failure; no post-result routing or retuning was applied.
- **Exact-margin and final-clock OT repair:** [fresh 800-game validation](../live_ot_tactics_v1/report.md) identifies distinct down-1/2/3 shot choices and final-possession timing. The combined exact-margin repair improves total CRPS 5.9163 → 5.9081 with an interval crossing zero; the earlier halftime bias still changes +0.109 → −0.389. The clock extension improves close-late OT Brier and CRPS versus tempo alone, but also fails the overall-improvement and earlier-bias gates. Both remain experimental.
- **Fully connected pace uncertainty (`ctx1_p0.5_e2`):** the simpler selected uncertainty variant won validation.
- **Player/foul-trouble and richer live behavior features:** tested coarse features have small or inconsistent scoring gains. Player-quality-weighted injury/foul-out effects have not been tested.
- **Distribution alternatives:** [joint sampler comparison](../joint_sampler_v1/report.md) is complete. Student-t margin and skew-normal total calibration improvements are real in the inspected tails. The empirical sampler is competitive on ordinary joint total/spread lines but does not clearly beat that hybrid in the tails, and adds little beyond a Gaussian copula with identical empirical marginals. Only two games occupy both 1% tails; keep the normal pregame default pending stronger transferable joint evidence. These are regulation pregame tests, not live/OT tail validation.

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
