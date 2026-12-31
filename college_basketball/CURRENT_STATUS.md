# College basketball: current status

Updated December 30, 2026 (Pacific time), for consolidation into `main`. This is the continuation point after the data build, pregame research, live simulator and shot-volume/overtime investigation. The user explicitly requested that meaningful improvements become defaults. [The default registry](modeling/defaults/registry.json) and [runtime instructions](modeling/defaults/README.md) implement that decision; older experiment reports describe their original, superseded promotion status.

## Defaults now selected

- **Pregame:** combined `p1e1u1`: richer pace with stable season effects and slow drift, conference-only efficiency correction, selected `ctx0_p0_e2` uncertainty. Across 5,752 historical 2026 score games, pace MAE improves 3.166 → 3.115, margin MAE 9.568 → 9.447, total MAE 13.203 → 13.146, and home-margin bias +1.313 → +0.320. These are historical development results; promotion follows the user's instruction, not newly claimed prospective confirmation.
- **Live:** `live_fouls_v2`, including repaired foul-event extraction, joint foul/bonus calibration and **no raw scoring-based efficiency update**. Observed score, clock, possession, shot clock, fouls, pending FTs and overtime remain active state inputs. Earlier random-sample halftime total MAE improves 10.97 → 9.97 and CRPS 7.90 → 7.01 versus V1. The later V3 audit corrects misleading OT conclusions from V2's old sampling.
- **Data:** use the three-season dataset with identity/score checks, strict and lower-weight estimated possessions, and reliable lineup stretches. Local ambiguity does not require discarding a whole game. Missing-count games are a tiny nonprimary population and do not decide promotion.

The runtime weights and selected historical forecasts are versioned, so a clean checkout can infer without the ignored training caches. Historical experiment CLIs and manifests remain frozen. The standard `modeling/defaults/predict.py` interface selects the promoted components, including streaming supplied-state live updates.

## Latest investigation and remaining candidates

The [shot-volume/OT investigation](modeling/live_volume_ot_v3/report.md) selected 800 new 2026 games outside both earlier random samples (794 usable at halftime), plus 100 held-out 2025 OT games (90 usable somewhere). Parameters locked before evaluation. Seventy-five of the new primary games had appeared only in prior diagnostic samples; retain that disclosure and the saved inverse-retention weights.

Two sampling errors exaggerated the previous OT warning: the earlier “fresh” draw excluded many games known to go to overtime, and the OT selector chose a state retrospectively across every future OT period. Fixed first-OT checkpoints do not support general overtime overprediction. Do not remove real ties or lower OT probabilities just to reproduce that biased evaluation.

V3 corrects a tempo-reference mismatch and jointly calibrates turnover/rebound/shot/FT components. At halftime, remaining regulation FGA bias improves +1.04 → +0.06, turnovers +1.02 → +0.26, and OREB −1.62 → −0.04. But FT attempts worsen −0.29 → −0.90, OT holdout total MAE worsens 6.29 → 6.45, and late-close total MAE worsens 5.08 → 5.11. Its full-distribution gains are uncertain. **The full V3 and the halftime-only reference ablation remain experimental.** Do not splice its individually appealing coefficients into V2 without a tested combination.

Also experimental: fully connected pace uncertainty (`ctx1_p0.5_e2`), player-quality/foul-trouble effects, richer live behavior updates, and skew-normal/Student-t/empirical pregame alternatives. Tested player features were coarse; player-quality-weighted injury/foul-out effects remain untested. Parametric distribution comparisons exist, but the empirical joint bootstrap has no comparable promotion evaluation. Failed global venue corrections and aggressive personnel/fast-slow specifications are archived comparisons, not promotion targets. The [default decision table](modeling/defaults/README.md) explains these choices.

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

The best next model investigation is conditional FT generation/conversion and repeat-OT probability at fixed causal checkpoints. The late-state coverage gaps and small OT samples remain material. Future rare technical/flagrant generation and player-specific future FT-shooter selection are not implemented, although known pending penalties are supported. New hypotheses should use development data and another separately recorded holdout; the V3 fresh sample is now evaluation history.

No historical market-profitability conclusion follows from the model-distribution tests. The archived market/trade analysis exists separately. Large raw downloads, DuckDB/SQLite databases and research caches stay in ignored `college_basketball/data/`; only compact results, provenance and the portable default artifacts are committed.
