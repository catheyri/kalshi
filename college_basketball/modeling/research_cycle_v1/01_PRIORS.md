# 1. Coach, roster and early-season priors — completed

The uniform 50% carryover remains a reasonable default. A follow-up ablation shows that most apparent roster improvement comes from the history-availability flag; direct returning-player evidence remains weak. The small coaching-transfer pilot does not justify changing the default.

## Executed comparison

All candidates retain the current team random walk (1 possession per 30 days), two-date observation lag and combined training lane. We selected on 2025 first-five-game MAE, then replayed the already-inspected 2026 season. “First five” means either team has fewer than five available earlier games. Shrinkage is a prior precision, so changing it also changes initial uncertainty.

| Candidate | 2025 early MAE | 2026 early MAE | 2026 full-season MAE |
|---|---:|---:|---:|
| Baseline: precision 5, carryover 50% | 3.5903 | 3.7162 | 3.1314 |
| Precision 1, carryover 50% | 3.6489 | 3.6466 | 3.1607 |
| Precision 5, no carryover | 3.7780 | 3.9029 | 3.1679 |
| Precision 5, full carryover | 3.6312 | 3.8250 | 3.1654 |
| Returning share × previous team effect | 3.4891 | 3.6689 | 3.1215 |
| Returning share + missing flag, selected | 3.4849 | 3.6750 | 3.1237 |

The selected roster variant improves full-season 2026 MAE by 0.0077 possessions; its week-block 95% interval is −0.0207 to +0.0030. This is suggestive, not conclusive. The 2025 early cohort has 780 games. All nine precision/carryover combinations and both roster variants are recorded in the artifacts.

“Returning share” uses the last three available, validated minute-share boxes and players previously observed at the same school in the previous season. It is unavailable before three valid observations. It is an **early-season correction, not a true preseason roster prior**. Later appearances never fill earlier missing rosters. The cross-team native player vocabulary carries no outcomes.

## Completed follow-up: roster content versus missingness

During final interpretation review, we added an explicitly post-cycle diagnostic: compare the returning-history missing flag alone with both original roster variants. This reuses already-inspected development years and is not a new confirmation sample. The original run and selection remain preserved.

| Candidate | 2025 early MAE | 2026 early MAE | 2026 full-season MAE |
|---|---:|---:|---:|
| Baseline | 3.59034 | 3.71620 | 3.13142 |
| Missing-history flag alone | 3.49031 | 3.67658 | 3.12440 |
| Returning share + flag | 3.48494 | 3.67499 | 3.12370 |
| Returning share × prior effect + flag | 3.48906 | 3.66887 | 3.12149 |

Most of the original gain survives without returning-player shares. Adding the selected share feature improves full-season 2026 MAE by only **0.00070 possessions** over the missing-only model. The flag tracks history depth, invalid boxes and the absence of prior-season membership; in the initial 2024 history season, no preceding-season roster is available. It can therefore act as a cold-start/calendar/parameterization correction. **The original aggregate gain is not convincing evidence of roster continuity driving pace.** Test history depth explicitly before expanding player-specific priors.

Runner: [study01_missingness_followup.py](study01_missingness_followup.py); preserved [follow-up artifacts](../results/research_cycle_v1/01_missingness_followup/).

## Coaching pilot and source audit

Twelve dated university announcements/preseason articles support six off-season coach moves in each evaluation season. The [source registry](coach_sources.json) records team IDs, previous school, availability date and the original university links; [retrieval audit](../results/research_cycle_v1/coach_source_audit.json) records hashes of all twelve successfully retrieved pages. These are a convenience sample, not a league census. Dated announcements establish the move; later biography results are not model features.

We replaced 0%, 50% or 100% of the receiving school's shrunken prior with the coach's previous school's shrunken pace effect. On just 27 strict early pilot games in 2025, MAE was 4.1493, 4.2214 and 4.2208 respectively: **the unchanged prior won selection**. The transfer variants looked better in the 2026 cohort (3.7265 and 3.7118 versus 3.8590), but selecting them on that reversal would be hindsight. They do not isolate a coach effect from the old roster, school or conference.

The public [SportsDataverse coach-season parser](https://github.com/sportsdataverse/sportsdataverse-py/blob/main/sportsdataverse/mbb/mbb_coach_seasons.py) is useful for discovery, but a retrospective season card cannot establish the coach responsible for every game during a midseason change. It is not an as-of coaching registry.

## Disposition and follow-up

Keep baseline carryover and shrinkage. Treat the missing-history effect as a cold-start/context hypothesis; do not credit the original improvement to roster content or choose a roster variant using the small 2026 differences. Build a complete dated coach tenure table, preseason roster/transfer/availability snapshots and returning projected minutes before attempting coach/roster-specific season-start means and uncertainty. More seasons and a representative coach-change cohort are needed to distinguish coaching persistence from old-school effects.

Reproduce with `python study01_priors.py` after preparation, using the CBB virtual environment. The runner refuses to overwrite completed experiments. Inputs, code hashes, candidate grids, selection timestamps, subgroup metrics and comparisons are in [01_priors](../results/research_cycle_v1/01_priors/) and [01_coach_pilot](../results/research_cycle_v1/01_coach_pilot/). Large prediction arrays and cached sources live under `data/modeling/research_cycle_v1/`.
