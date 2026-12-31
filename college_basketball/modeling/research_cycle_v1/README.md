# Completed CBB pace research cycle

All seven initial investigations are complete: supported experiments ran sequentially, findings and follow-up work are recorded, and unsupported duration/preseason-data subquestions have explicit feasibility dispositions. No original model was replaced. The original source contracts and dataset hashes are unchanged.

Start with the [research plan](RESEARCH_PLAN.md). Detailed findings:

| Study | Result | Disposition |
|---|---|---|
| [1. Coach and roster priors](01_PRIORS.md) | 50% carryover remains sensible. Most apparent roster gain comes from the history-availability flag; the 12-coach pilot does not win validation. | Keep prior; isolate cold-start context; collect dated preseason information. |
| [2. Calendar, schedule and opponent quality](02_CONTEXT.md) | Selected context model improves 2026 MAE from 3.1314 to 3.1151. Removing drift worsens it to 3.1456. | Strongest mean-forecast challenger; keep slow drift. |
| [3. Fast/slow interactions](03_MATCHUPS.md) | Selected nonlinear rule fails to improve 2026 overall MAE. | Retain additive team effects. |
| [4. Personnel and conditional drift](04_PERSONNEL.md) | Directional player shifts improve about 0.0037 possessions; aggressive rotation-triggered drift is worse. | Weak evidence; prioritize expected availability/minutes data. |
| [5. Noise and distributions](05_NOISE.md) | Context-calibrated 90% intervals improve early coverage from 85.24% to 89.60%. Estimated labels show a matched residual discrepancy. | Advance uncertainty calibration; independently audit labels. |
| [6. Halves and timing](06_TIMING.md) | Separate halves do not win the full-game comparison; retrospective halftime information helps. No duration/state labels are certified. | Keep whole-game pregame model; build timing certificate before duration fitting. |
| [7. Joint pace/PPP scores](07_JOINT_SCORES.md) | Dependence improves distribution scores modestly; margin bias remains. | Retain joint component and direct-score challengers for new confirmation. |

## What the results say about pace stability

Slow team adaptation remains useful after separating richer calendar and matchup context. The strongest tested context candidate still selects a one-possession monthly random-walk SD. This supports a largely stable team tendency with modest adjustment; it does **not** identify a causal coaching change or mean that 30-day exponential forgetting is the right physical model.

Better context and uncertainty calibration are more promising here than unrestricted player effects or elaborate fast/slow rules. The selected context model's development MAE gain is 0.0163 possessions, not a dramatic forecasting breakthrough. It also has lower observed 2026 MAE than the old 30-day challenger (3.1267), but no fresh superiority claim follows from that comparison.

## Evidence limits and next work

2024 supplies history, 2025 selects candidates, and 2026 is an **already-inspected development comparison**. Numerous correlated candidates were examined. Per-study week-block intervals are descriptive and do not correct for the whole research search. Effects should not be summed across independently tested variants; we have not established that a combined bundle preserves their gains.

Priorities:

1. Run the [reserved prospective protocol](PROSPECTIVE_PROTOCOL.md) after certifying current-season ingestion and recording forecasts before tipoff. It is saved, not scheduled or executed.
2. Independently adjudicate a stratified strict/estimated count sample. The roughly 0.9-possession matched residual difference warrants investigation, not an automatic label correction.
3. Build a target-specific duration/ownership certificate and an as-of lineup/availability layer. The completed audit admits no duration model yet.
4. Collect a complete dated coach-tenure directory and true preseason projected minutes. The current roster experiment begins only after prior games reveal players.
5. Coordinate score-distribution work with efficiency bias research and eventually add overtime/settlement and timestamped market evaluation. No betting edge was established here.

## Artifacts and verification

Small manifests, locked selections, candidate metrics, subgroup results, diagnostic samples and audits are under [results/research_cycle_v1](../results/research_cycle_v1/). The 77 MB local research archive under `college_basketball/data/modeling/research_cycle_v1/` contains the frozen enriched panel, player deltas, per-game prediction arrays and cached university sources. Each study records input/code hashes; [ARTIFACT_INDEX.json](ARTIFACT_INDEX.json) inventories the completed cycle.

Validation passed **37 tests**: 15 original pace tests, 9 drift tests and 13 new research tests. They cover temporal exclusion, baseline equivalence, team symmetry, OU transitions, outlier influence, player-feature timing, Gaussian calibration, quantile-score accuracy and product-score moments checked against an independent simulation. A separate verification reproduced the original drift and 30-day forecast metrics and the selected context forecasts, checked 73 recorded study source hashes, checked all twelve coach-page caches, and verified unchanged original inputs. See [verification.json](../results/research_cycle_v1/verification.json).

Run read-only verification from the repository root:

```bash
college_basketball/.venv/bin/python college_basketball/modeling/research_cycle_v1/verify.py
college_basketball/.venv/bin/python -m unittest discover -s college_basketball/modeling/research_cycle_v1 -p 'test_*.py'
```

For a clean reconstruction, use an isolated checkout with the pinned original inputs and no existing **new-cycle** output directories. Run `prepare.py`, then studies 01–05, `study06_timing_initial.py`, `study06_timing.py`, and `study07_joint.py`, using the CBB environment. Run `study01_missingness_followup.py` last to reproduce the documented interpretation check. Run `cache_coach_sources.py` after preparation if the source audit and caches have not been copied from the archive. Preserve this completed archive: runners refuse to overwrite it. Coach source retrieval is optional for re-verification when the hashed page caches are already present. The half-study amended runner writes `06_halves_v2`; its retained initial runner documents a selection-record timing correction, with identical forecasts.

[STATUS.json](STATUS.json) records completion and distinguishes future prerequisites from work completed in this cycle. Existing release prediction CLIs and model artifacts remain unchanged; these are research challengers rather than an automatically deployed model.
