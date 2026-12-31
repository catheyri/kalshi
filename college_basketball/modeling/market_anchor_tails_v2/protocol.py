from experiment import *


def lock(markets):
    assert not (OUT/"protocol.json").exists()
    dev=sorted([r for r in markets if r["split"]=="development"],key=lambda r:r["start_ts"])
    boundary=str(dev[int(.7*len(dev))]["kalshi_game_date"])
    partition={r["game_id"]:("fit" if str(r["kalshi_game_date"])<boundary else "validation") for r in dev}
    write(OUT/"tail_development_partition.json",dict(boundary=boundary,partition=partition))
    (OUT/"baseline_registry.json").write_bytes((ROOT/"modeling/defaults/registry.json").read_bytes())
    write(OUT/"protocol.json",dict(locked_utc=now(),seed=SEED,
        purpose="Stronger PPP market anchors first, then final-outcome marginal tail calibration; no late-game engine work.",
        sample={"development":1000,"test_mar_apr_2026":200,"replication_2027":600},
        exclusions="All 900 previous market_priors_v1 games; outcome-independent IDs. Earlier seasons/research remain previously inspected.",
        cutoff="Provisional research scope: regulation forecasts at >=240 seconds remaining in H2, plus pregame/H1/halftime. No runtime betting cutoff is installed. Every forecast still simulates the entire finish and overtime.",
        checkpoints=PRIMARY,diagnostics=DIAGNOSTICS,
        input_policy="Same m5 VWAP, identity, official-score and timing checks as previous study. Same combined priors, V2 engine, disabled raw-efficiency update, and outcome-blind per-game fitting algorithm. Missing total uses winner anchor.",
        anchor_variants=VARIANTS,
        anchor_selection="Winner chooses winner_50/75/100 by Brier; total and margin independently choose joint_50/75/100 by CRPS on development. Game-weighted primary checkpoints. Ties prefer lower weight. Freeze before either holdout is scored.",
        anchor_promotion="Improvement in both temporal cohorts and pooled paired game/week 95% intervals below zero versus current target-specific 50% default; no >0.002 winner Brier or >0.10 CRPS deterioration at any primary checkpoint in either cohort. Post-cutoff diagnostics do not gate promotion. No choosing a different holdout winner.",
        tail_order="Use the development-selected anchor for each target regardless of later promotion decision. Tail fitting and family selection are frozen before any new holdout accuracy is scored; then report anchor results followed by tail results on the same reserved holdouts.",
        tail_partition=boundary,
        tail_candidates=["native_simulator","calibrated_normal","matched_moment_student_t","matched_moment_skew_normal"],
        tail_fit="Per target and phase (pregame/H1/halftime/H2): fit mean and SD of standardized simulator residuals with equal game weight. Normal uses that center/scale. Student-t and skew-normal match those same underlying continuous moments, fitting only shape by weighted likelihood. df bounded 2.2..80; skew shape -12..12. Fit earlier chronological 70%, select family on later 30%, then refit the selected algorithm and all fixed controls on all development. No outcome-driven new bins.",
        tail_support="Integer total >= observed total; final integer margin excludes zero. Parametric CDFs use half-point continuity boundaries, truncate below observed total, and remove the zero-margin atom. They are marginal probability calibrators, not newly claimed coherent joint score paths.",
        tail_primary="Average Brier across shared native selected-anchor 1/5/10 and 90/95/99 percentile thresholds, rounded to half points; same thresholds/outcomes for every family. Equal games after averaging checkpoints.",
        tail_secondary="1% tails separately, proper binary log loss with common Monte Carlo-resolution clipping, nominal tail calibration counts, ordinary actual pregame total/spread contracts, approximate CRPS from 512 deterministic marginal quantiles, and margin-implied final winner. Separate target/phase reports. No live comparison to stale pregame prices.",
        tail_promotion="Selected family must improve tail Brier in both temporal cohorts and pooled paired game/week 95% CI below zero versus selected-anchor native. Ordinary line Brier cannot worsen >0.002 and approximate CRPS >0.10 in either cohort; checkpoint tail Brier deterioration <=0.005. Margin-implied win Brier deterioration <=0.002. Shape-specific advantage requires a separate paired comparison versus calibrated normal; otherwise attribute gains to location/scale, not tails. Any production change also must beat incumbent 50% native head as a complete combination.",
        inference="2000 paired game and calendar-week bootstrap replicates. Uniform random game sampling; retain usable checkpoints. Calibration count uncertainties cluster by game. No multiweek prospective wait or automated betting.",
        hashes={"markets":sha(DATA/"markets.json"),"pregame_inputs":sha(DATA/"pregame_inputs.json"),"selection":sha(OUT/"selection.json"),"partition":sha(OUT/"tail_development_partition.json"),"baseline_registry":sha(OUT/"baseline_registry.json")}))

