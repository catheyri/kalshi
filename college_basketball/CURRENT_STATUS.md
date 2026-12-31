# College basketball: current status

Updated December 31, 2026 (Pacific time), after overtime-entry validation and the market-anchor discussion. This is the continuation point after the data build, pregame research, live simulator and shot-volume/overtime investigation. The user explicitly requested that meaningful improvements become defaults. [The default registry](modeling/defaults/registry.json) and [runtime instructions](modeling/defaults/README.md) implement that decision; older experiment reports describe their original, superseded promotion status.

## Defaults now selected

- **Pregame:** combined `p1e1u1`: richer pace with stable season effects and slow drift, conference-only efficiency correction, selected `ctx0_p0_e2` uncertainty. Across 5,752 historical 2026 score games, pace MAE improves 3.166 → 3.115, margin MAE 9.568 → 9.447, total MAE 13.203 → 13.146, and home-margin bias +1.313 → +0.320. These are historical development results; promotion follows the user's instruction, not newly claimed prospective confirmation.
- **Live:** `live_fouls_v2`, including repaired foul-event extraction, joint foul/bonus calibration and **no raw scoring-based efficiency update**. Observed score, clock, possession, shot clock, fouls, pending FTs and overtime remain active state inputs. Earlier random-sample halftime total MAE improves 10.97 → 9.97 and CRPS 7.90 → 7.01 versus V1. The later V3 audit corrects misleading OT conclusions from V2's old sampling.
- **Data:** use the three-season dataset with identity/score checks, strict and lower-weight estimated possessions, and reliable lineup stretches. Local ambiguity does not require discarding a whole game. Missing-count games are a tiny nonprimary population and do not decide promotion.

The runtime weights and selected historical forecasts are versioned, so a clean checkout can infer without the ignored training caches. Historical experiment CLIs and manifests remain frozen. The standard `modeling/defaults/predict.py` interface selects the promoted components, including streaming supplied-state live updates.

## Latest investigation and remaining candidates

The latest [overtime-entry repair study](modeling/live_ot_tactics_v1/report.md) evaluated **12,664 states**, including 800 new primary games (798 halftime), two earlier 499-game halftime cohorts and 111 reused first-OT games. The fresh sample retains 47 prior OT-diagnostic overlaps rather than excluding overtime outcomes. Exact margins distinguish down-1/2/3 shot/foul behavior; a separately tested clock extension distinguishes the final 3/7/15 seconds. Both fit only 2024–2025 events; 2026 development chose the margin repair before fresh 2027 scoring. Current combined priors stay identical across arms.

**No promotion:** selected repair + tempo changes fresh total CRPS 5.9163 → 5.9081 (delta −0.0083, CI [−0.0237,+0.0071]), and the earlier halftime bias +0.109 → −0.389 still fails the locked limit. The clock extension improves late-close total CRPS versus tempo alone by −0.0210 (CI [−0.0424,−0.0007]) and OT Brier by −0.001304 (CI [−0.002557,−0.000049]), but leaves late-close OT probability at 10.74% versus 13.70% observed. It also fails the broad improvement and earlier-bias gates. Late total MAE increases; the repair is partial, not a solved OT calibration problem. Sixteen tests and source/chronology checks pass; all runtime defaults and old experiment artifacts remain unchanged.

The user explicitly supports **different distributions by target**. Do not require a single family to win totals, margins and winners. Skew-normal regulation totals / Student-t regulation margins remain the leading marginal combination; final winner probability needs direct calibration and consistency with final-margin sign after OT. A marginal promotion should be assessed on that target, with joint-coherence checks when combining predictions.

**There is currently no market regression in default pregame predictions.** The other agent's separate market-anchor experiment adjusts the PPP difference to match the pregame market win probability while preserving pace/PPP sum, then replays halftime. Its 561-game winner Brier improves 0.13699 → 0.12580 versus market 0.12665; superiority to market and spread/total benefits are unproven. A read-only OT audit here finds predicted OT 4.90% → 4.56% against 5.53% observed and effectively unchanged OT Brier. The market-anchor × tactical/tempo interaction has not been tested. Do not describe those anchored forecasts as the default or as part of this fresh test.

The previous [tempo correction with current combined priors](modeling/tempo_combined_priors_v1/report.md) scored **14,462 states** from a new 499-game primary cohort, the repeated 499-game 2027 cohort, and 111 first-OT games. Historical richer-pace forecasts reproduce across all 5,752 2026 games to 3.4e−13, then extend chronologically to 2,234 2027 games with conference-only efficiency routing. All 7,554 repeated causal states match the previous experiment except for priors/bookkeeping. Fresh total CRPS improves 5.8055 → 5.7698 (change −0.0357, CI [−0.0563, −0.0152]); MAE improves 8.2956 → 8.2212. Late/OT safeguards pass. **No promotion:** repeated-cohort halftime bias still changes +0.1086 → −0.4439, failing the locked 0.20 absolute-bias increase limit. Older priors did not explain the failure. The prior [reference-only experiment](modeling/tempo_reference_v1/report.md) also showed primary improvement with that same transfer-cohort bias issue.

On the repeated cohort, the current-prior correction improves regulation-point bias +0.641 → +0.105 while leaving roughly −0.55 of OT-contribution bias. Original near-zero final bias partly reflected cancellation. The fresh cohort has a larger regulation bias and less observed overtime, so the correction helps more. Do not create retrospective routing from those differences. The new prior builder is a historical mean-prior research adapter; the live engine does not consume the pregame covariance artifact. No runtime default, live uncertainty, or raw efficiency update changed.

The [empirical joint sampler comparison](modeling/joint_sampler_v1/report.md) is **completed**, using all 5,708 paired 2025 donor errors and 5,713 eligible 2026 games. It includes normal, fitted-normal, Student-t, skew-normal, hybrid skew-total/t-margin, raw empirical, a fixed 95% empirical/5% normal mixture, and same-marginal Gaussian/independence controls. The empirical mixture modestly improves ordinary joint-line log loss (−0.000659, CI [−0.001385,+0.000120]) but is slightly worse than the hybrid on 5% tail partitions. Its paired dependence adds little beyond a Gaussian copula with identical empirical marginals. **No distribution promotion.** Treat the hybrid as the leading tail-focused parametric candidate, not a proven universal replacement. Parametric joint candidates here use Gaussian copulas; multivariate Student-t copulas were not tested.

The earlier [tail-count findings](modeling/tail_distribution_v1/report.md) were meaningful calibration evidence: 25 extreme margins occurred versus 11.4 normal and 24.8 Student-t expectations; the observed-rate bootstrap interval corresponds to roughly 16–36 games. High total 1% counts were 78 versus 57.2 normal and 78.1 skew-normal, with a rate interval equivalent to roughly 64–92 games. Do not dismiss these as merely cosmetic count matches. The uncertainty is exact correction size, transferability and joint dependence: only two games had both outcomes beyond their 1% thresholds. These are previously inspected regulation pregame outcomes, not live/OT or betting-profit evidence.

The [shot-volume/OT investigation](modeling/live_volume_ot_v3/report.md) selected 800 new 2026 games outside both earlier random samples (794 usable at halftime), plus 100 held-out 2025 OT games (90 usable somewhere). Parameters locked before evaluation. Seventy-five of the new primary games had appeared only in prior diagnostic samples; retain that disclosure and the saved inverse-retention weights.

Two sampling errors exaggerated the previous OT warning: the earlier “fresh” draw excluded many games known to go to overtime, and the OT selector chose a state retrospectively across every future OT period. Fixed first-OT checkpoints do not support general overtime overprediction. Do not remove real ties or lower OT probabilities just to reproduce that biased evaluation.

V3 corrects a tempo-reference mismatch and jointly calibrates turnover/rebound/shot/FT components. At halftime, remaining regulation FGA bias improves +1.04 → +0.06, turnovers +1.02 → +0.26, and OREB −1.62 → −0.04. But FT attempts worsen −0.29 → −0.90, OT holdout total MAE worsens 6.29 → 6.45, and late-close total MAE worsens 5.08 → 5.11. Its full-distribution gains are uncertain. **Full V3 remains experimental; the reference-only candidate now has the separate full-game evidence and failed promotion gate described above.** Do not splice its individually appealing coefficients into V2 without a tested combination.

Also experimental: fully connected pace uncertainty (`ctx1_p0.5_e2`), player-quality/foul-trouble effects, richer live behavior updates, and skew-normal/Student-t/empirical pregame alternatives. Tested player features were coarse; player-quality-weighted injury/foul-out effects remain untested. Parametric marginal, tail and empirical joint comparisons now exist; no joint candidate has yet earned default promotion. Failed global venue corrections and aggressive personnel/fast-slow specifications are archived comparisons, not promotion targets. The [default decision table](modeling/defaults/README.md) explains these choices.

The user subsequently **rejected weak/shared/phase-centered live efficiency updates** because they showed essentially no advantage. They are removed from the active candidate list. Preserve their frozen results for audit, but do not spend more effort on them without a new request; raw efficiency updating remains off.

## What is implemented

| Area | Implementation / evidence |
|---|---|
| APIs, bulk archives and scraping | [Source survey](research/data_sources.md), [collectors](data_collection/README.md) |
| Possessions, ambiguous events and penalties | [Reconstruction](possession/README.md), [estimated counts](possession/approximate/README.md) |
| On-floor players and minutes checks | [Lineups](lineups/README.md); reliable retrospective stretches are separate from live as-of features |
| Full three-season identities and coverage | [Dataset](dataset/README.md), [coverage](dataset/coverage_report.md) |
| Pregame pace/efficiency/distributions | [Combined report](modeling/combined_v1/report.md), [research handoff](modeling/CONSOLIDATED_STATUS.md) |
| Integer-score live paths, bonus, shot clock, OT | [Live engine](modeling/live_v1/README.md), [foul repair](modeling/live_fouls_v2/report.md) |
| Early efficiency and live behavior evidence | [Persistence](modeling/efficiency_persistence_v1/report.md), [follow-up](modeling/live_update_research_v1/report.md) |
| Market/trade collection and EDA | [Kalshi archive](kalshi/README.md), [EDA](kalshi/analysis/findings.md) |

## User decisions that must survive handoff

Keep all basketball code, dependencies and data independent of golf. Keep usable games and stretches rather than silently losing most of the population. Preserve known-player pending FT probabilities and legal state uncertainty. Do not use postgame lineups or outcomes as live features.

The user canceled the multiweek prospective evaluation and timestamped pregame-forecast project. Do not restart it or treat old saved prospective protocols as an active obligation. Their immutable historical files remain for audit only. No new automation or collection schedule was created by this consolidation.

Main now preserves both defaults and experimental evidence. Presence on main does not automatically select an experimental model; the registry controls that. Previously inspected seasons and samples remain inspected. Do not reuse them under the label “fresh.”

## Practical limits and next work

The pregame interface serves archived historical forecasts. It cannot yet price an arbitrary current-season matchup from a maintained as-of team-state store. Live inference accepts supplied states or prefixes; there is no automatically connected live provider. Those operational adapters remain necessary before unattended betting use.

The requested empirical joint and current-combined-prior tempo comparisons are complete. Remaining research questions include target-specific marginal/winner calibration, a separately fitted tail-dependent copula, the still-incomplete OT-entry repair, and market anchoring combined with the tactical/tempo changes. Conditional FT generation/conversion and repeat-OT probability remain separate live-model questions. The late-state coverage gaps and small OT samples remain material. Future rare technical/flagrant generation and player-specific future FT-shooter selection are not implemented, although known pending penalties are supported. New hypotheses should use development data and another separately recorded holdout; the V3 fresh sample is now evaluation history.

No historical market-profitability conclusion follows from the model-distribution tests. The archived market/trade analysis exists separately. Large raw downloads, DuckDB/SQLite databases and research caches stay in ignored `college_basketball/data/`; only compact results, provenance and the portable default artifacts are committed.
