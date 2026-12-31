# Shot-volume and overtime candidate

Read [report.md](report.md) for the diagnosis, fresh validation and limitations. The complete candidate is **not recommended for promotion**. Defaults remain unchanged; the comparison is against the previous V2 candidate.

This experiment fixes the evaluation's outcome-dependent game exclusions and retrospective overtime-state sampling, repairs the tempo reference, and calibrates phase-specific foul, turnover, rebound and shooting components with raw efficiency updating off. Fresh halftime shot-volume accuracy improves substantially. Fresh late-game and overtime absolute error regress slightly, so a near-zero mean overtime bias is not treated as sufficient evidence.

The supported opt-in API is `simulator_v3.TransitionSimulator`; it has the same `draws` and `simulate` state interface as the earlier live simulator. Run from this directory, or add this directory to `sys.path` in an isolated Python process. `TransitionSimulator("frozen")` uses the locked 2024–2025 event engine and 2025 calibration. `"development"` uses the 2024 event engine. The internal `VolumeSimulator` is an ablation helper; callers must explicitly supply the eight V2 parameters and the reference-repair flag.

From the repository root, reproduce the checks and report:

```bash
college_basketball/data/modeling/live_v1/.venv/bin/python college_basketball/modeling/live_volume_ot_v3/final_checks.py
college_basketball/data/modeling/live_v1/.venv/bin/python college_basketball/modeling/live_volume_ot_v3/write_report.py
```

The pipeline is `choose_sample.py` → `prepare_states.py` → instrumentation/candidate builders → diagnostics → `calibrate_components.py` → `select_overtime.py` → `evaluate_fresh.py` → checks/report. Selection and calibration scripts prevent reuse of a locked run. Keep this experiment immutable; use a new versioned directory and new holdout for future fitting. `evaluate_fresh.py` can summarize the saved simulations without refitting.

`protocol_initial.json` preserves the original checkpoint plan. Before final calibration, the protocol was refined to permit exact causal live-clock ticks and a better-identified overtime fit. Both changes and the final calibration precede fresh evaluation. `unconstrained_ot_calibration.json` is the superseded development fit, not an alternative selected on fresh results.

Code, protocol, calibration and evaluation artifacts are under this directory. Large source-state and forecast caches are under `college_basketball/data/modeling/live_volume_ot_v3/`. The manifest hashes those caches, the report, the code and the locked parameter files. The original live V1 and V2 manifests are also checked to confirm that defaults and prior results were preserved.
