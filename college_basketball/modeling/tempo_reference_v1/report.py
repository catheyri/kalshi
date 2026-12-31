from study import *
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def interval_text(v):
    return f'{v["mean"]:+.4f} [{v["ci95"][0]:+.4f}, {v["ci95"][1]:+.4f}]'


def main():
    e = read(OUT / "evaluation.json")
    decision = read(OUT / "decision.json")
    coverage = read(OUT / "data_audit.json")["coverage"]
    groups = e["groups"]
    eligible = decision["eligible_for_promotion"]
    lines = [
        "# Tempo-reference-only validation",
        "",
        "**Decision: "
        + (
            "the candidate passes every locked promotion requirement."
            if eligible
            else "retain the current default; the candidate does not pass every locked promotion requirement."
        )
        + "** No coefficients were retuned and no post-result routing was selected.",
        "",
        "The primary sample improves total CRPS 6.1152 → 6.0886 (paired change −0.0266, 95% CI [−0.0415, −0.0121]) and total MAE 8.7219 → 8.6610. Late-close and fresh-OT safeguards pass. The sole failed gate is the external 2027 halftime absolute-bias limit: final-total bias moves +0.0760 → −0.4601, increasing absolute bias by 0.3841 points against the locked 0.20 limit. Overall external CRPS is essentially unchanged, so this is a failed bias safeguard, not evidence of a broad accuracy collapse. The external check uses older pregame priors; the same-period result with the current combined priors remains untested.",
        "",
        "## Isolated change",
        "",
        "The frozen V2 event engine, foul/bonus logic, eight calibration coefficients, shot behavior, overtime rules, and efficiency-update-off policy are identical in both arms. Only the observed-training reference normalization changes: pace reference 68.91301 → 68.06794, with both hazard scales multiplied by 68.32007 / 70. The net frozen-engine event rate is about 1.19% lower. This conversion preserves the development engine's units exactly; it does not include the full V3 shot-volume/rebound/turnover recalibration.",
        "",
        "## Locked sample and coverage",
        "",
        "Selection, 2,048 paths per regulation state, 4,096 paths per OT state, paired game bootstrap, and all promotion rules were fixed before this evaluation. The primary sample contains 1,000 randomly selected 2026 games outside the archived primary replay samples. Sixty-four were previously seen only in diagnostic OT work; those overlaps remain disclosed instead of excluding known overtime games. The season itself has been researched before. Earlier outcome-dependent exclusion is corrected with saved inverse-retention weights; an unweighted sensitivity is included.",
        "",
        "A separate 500-game random 2027 sample and all 112 eligible 2027 OT games use previously saved pace-v0/efficiency-v0 priors. These games had no previous live replay. This is an external transfer check with a **different pregame prior provider**, held identical across both arms; it is not a full-current-pipeline 2027 validation. Archived forecast identity, source hashes and the original two-day information lag were checked.",
        "",
        "| Population | Selected games | Games with usable states |",
        "|---|---:|---:|",
    ]
    for k, label in [
        ("primary", "2026 primary"),
        ("external", "2027 external"),
        ("external_ot", "2027 first overtime"),
    ]:
        c = coverage[k]
        lines.append(f'| {label} | {c["selected"]} | {c["usable"]} |')
    lines += [
        "",
        "Keep available checkpoints rather than discarding games. No unavailable game was replaced. The primary checkpoints are H1 20/15/10/5/1 minutes, halftime, and H2 15/10/5/2/1/.5/.25 minutes; first-OT checkpoints are 4/2/1/.5/.25 minutes. Exact causal clock ticks are preferred; otherwise the first eligible group within 20 seconds is allowed (half the target time at the shortest checkpoints). Pending-free-throw states are an additional, separately scored slice and do not alter primary game weighting.",
        "",
        "All 1,580 unique selected games reconcile FGA and FTA counts to independently identified team box scores. Ten primary states have primitive point-value inconsistencies: independently cross-checked observed score and official outcome labels remain usable. Full-game counts and future outcomes are labels only. Source/identity and coverage details are in [data_audit.json](results/data_audit.json); missing checkpoints remain a limitation, especially at 15 seconds.",
        "",
        "## Main final-score results",
        "",
        "Bias is prediction minus actual; lower MAE and CRPS are better. CRPS scores the entire predictive distribution in point units. Regulation checkpoints predict the final score **including future overtime**. Each game's checkpoints are averaged before population aggregation and the paired 2,500-resample game bootstrap.",
        "",
        "| Population | Games / states | Total bias: default → tempo | Total MAE | Total CRPS | Margin CRPS |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    selected = [
        ("2026 all regulation checkpoints", groups["primary_2026"]["overall"]),
        ("2026 halftime", groups["primary_2026"]["slices"]["halftime"]),
        (
            "2026 final 2 minutes, close (≤8)",
            groups["primary_2026"]["slices"]["late_close"],
        ),
        ("2027 all regulation checkpoints", groups["external_2027"]["overall"]),
        ("2027 halftime", groups["external_2027"]["slices"]["halftime"]),
        ("2026 first OT (diagnostic overlap)", groups["overtime_2026"]["overall"]),
        ("2027 first OT", groups["overtime_2027"]["overall"]),
        (
            "Pending free throws, separate slice",
            groups["pending_free_throws"]["overall"],
        ),
    ]
    for name, g in selected:
        a = g["models"]["default"]["scores"]
        b = g["models"]["tempo"]["scores"]
        cells = [name, f'{g["games"]} / {g["states"]}']
        cells += [
            f"{a[t][m]:.4f} → {b[t][m]:.4f}"
            for t, m in [
                ("total", "bias"),
                ("total", "mae"),
                ("total", "crps"),
                ("margin", "crps"),
            ]
        ]
        lines.append("| " + " | ".join(cells) + " |")
    lines += [
        "",
        "| Population | Total CRPS change [95% CI] | Total MAE change [95% CI] | Margin CRPS change [95% CI] |",
        "|---|---:|---:|---:|",
    ]
    for name, g in selected:
        cells = [name] + [
            interval_text(g["paired"][t][m])
            for t, m in [("total", "crps"), ("total", "mae"), ("margin", "crps")]
        ]
        lines.append("| " + " | ".join(cells) + " |")
    lines += [
        "",
        "## Primary checkpoint detail",
        "",
        "| Checkpoint | Games | Total CRPS default → tempo | Change [95% CI] | Total bias default → tempo |",
        "|---|---:|---:|---:|---:|",
    ]
    order = (
        [f"p1_{t}" for t in [1200, 900, 600, 300, 60]]
        + ["halftime"]
        + [f"p2_{t}" for t in [900, 600, 300, 120, 60, 30, 15]]
    )
    for k in order:
        g = groups["primary_2026"]["slices"][k]
        a = g["models"]["default"]["scores"]["total"]
        b = g["models"]["tempo"]["scores"]["total"]
        lines.append(
            f'| {k} | {g["games"]} | {a["crps"]:.4f} → {b["crps"]:.4f} | {interval_text(g["paired"]["total"]["crps"])} | {a["bias"]:+.3f} → {b["bias"]:+.3f} |'
        )
    lines += [
        "",
        "## Locked promotion checks",
        "",
        "All checks must pass; an attractive halftime result alone is insufficient.",
        "",
        "| Check | Result | Observed / requirement |",
        "|---|---|---|",
    ]
    for name, c in decision["checks"].items():
        obs = c.get("observed", "verified")
        if isinstance(obs, dict):
            obs = interval_text(obs)
        rule = c.get(
            "rule",
            f'upper ≤ {c["upper_limit"]}'
            if "upper_limit" in c
            else f'≤ {c["limit"]}'
            if "limit" in c
            else f'≥ {c["minimum"]}'
            if "minimum" in c
            else "all invariants passed",
        )
        lines.append(
            f'| {name} | {"PASS" if c["passed"] else "FAIL"} | {obs}; {rule} |'
        )
    lines += [
        "",
        "The protocol requires a primary total-CRPS gain of at least .005 points with its paired 95% interval below zero, safeguards for margin forecasts, close late-game states, external games and overtime, and no material increase in absolute halftime bias. [decision.json](results/decision.json) applies these written rules automatically. Normalized references were fixed from training seasons only.",
        "",
        "## Overtime and component diagnostics",
        "",
        "| Population | Further OT observed | Further OT predicted: default → tempo | Brier default → tempo |",
        "|---|---:|---:|---:|",
    ]
    for name in ["overtime_2026", "overtime_2027"]:
        g = groups[name]["overall"]
        a = g["models"]["default"]["ot"]
        b = g["models"]["tempo"]["ot"]
        lines.append(
            f'| {name} | {a["ot_actual"]:.3%} | {a["ot_probability"]:.3%} → {b["ot_probability"]:.3%} | {a["ot_brier"]:.6f} → {b["ot_brier"]:.6f} |'
        )
    lines += [
        "",
        "| Halftime remaining-regulation component bias | 2026 default → tempo | 2027 default → tempo |",
        "|---|---:|---:|",
    ]
    for field in ["points", "fga", "fta", "fouls", "turnovers", "oreb"]:
        cells = [field]
        for name in ["primary_2026", "external_2027"]:
            g = groups[name]["slices"]["halftime"]["models"]
            cells.append(
                f'{g["default"]["quantities_bias"]["regulation"][field]:+.3f} → {g["tempo"]["quantities_bias"]["regulation"][field]:+.3f}'
            )
        lines.append("| " + " | ".join(cells) + " |")
    lines += [
        "",
        "The external halftime decomposition is informative: remaining-regulation point bias improves +0.614 → +0.087, while the overtime-contribution bias is almost unchanged at −0.538 → −0.547. Thus the old near-zero final bias partly reflected cancellation between too many regulation points and too few expected overtime points. OT occurrence at these halftime states is predicted at 3.81% versus 6.41% observed. All 499 external halftime games have component labels, so this decomposition uses exactly the same population. It is a diagnostic of this sample, not a new OT recalibration or a reason to change the locked decision.",
        "",
        "The primary unweighted sensitivity agrees with the weighted comparison: total CRPS change −0.0255 [−0.0405, −0.0109]. Most gains are in H1 and early H2. At the 5-minute and 2-minute H2 checkpoints, total CRPS worsens slightly (+0.0155 and +0.0116); both exploratory pointwise intervals exclude zero, although the predeclared close-late aggregate stays inside its noninferiority limit. Do not describe the correction as uniformly beneficial across game time.",
        "",
        "## Verification and reproduction",
        "",
        "Mechanical checks confirm exact current-default draws, exact portable candidate draws, score/statistic conservation, unchanged development normalization, raw efficiency updating off, no outcome-label features, unique checkpoints, and first-OT selection. Six decision tests check that mean-only improvement, OT regression, poor coverage, worsening absolute bias, or mechanical failures block promotion. Seven independent tail-score tests validate the parallel distribution study.",
        "",
        "With the archived ignored data available, use the live runtime venv and run `prepare_states.py`, `verify.py`, `data_audit.py`, `evaluate.py`, `decision.py`, `test_decision.py`, then `report.py`. Selection and protocol are already locked: do not rerun `lock.py` or overwrite them. [execution_lock.json](results/execution_lock.json) pins the evaluator, states and baseline inputs; frozen V1/V2/V3 manifests are verified before and after scoring. Do not rerun a preparation/verification writer over an existing execution lock; use a separate reproduction directory or preserve the exact original artifacts.",
        "",
        "The original execution lock is preserved as `execution_lock_initial.json`. Before scoring finished, the baseline registry and live-weight JSON were relocated to byte-identical snapshots inside this study; their hashes, evaluator, states and model values did not change. This lets later catalog/default decisions coexist with the frozen baseline evidence.",
        "",
        "Game bootstrap intervals describe this historical comparison; residual dependence across teams/dates and variation in which checkpoints are usable remain limitations. This is neither an automatic live feed nor a betting-profitability evaluation. Full V3 and the empirical joint sampler remain separate candidates.",
        "",
        "![Paired tempo correction results](results/checkpoint_changes.png)",
    ]
    (HERE / "report.md").write_text("\n".join(lines) + "\n")
    fig, axes = plt.subplots(1, 2, figsize=(13, 5), constrained_layout=True)
    for ax, name, keys in [
        (axes[0], "primary_2026", order),
        (axes[1], "overtime_2027", [f"ot1_{t}" for t in [240, 120, 60, 30, 15]]),
    ]:
        for j, (target, color) in enumerate(
            [("total", "#2563eb"), ("margin", "#d97706")]
        ):
            vv = [groups[name]["slices"][k]["paired"][target]["crps"] for k in keys]
            y = np.array([v["mean"] for v in vv])
            bounds = np.array([v["ci95"] for v in vv])
            ax.errorbar(
                np.arange(len(keys)) + (j - 0.5) * 0.15,
                y,
                yerr=np.vstack([y - bounds[:, 0], bounds[:, 1] - y]),
                fmt="o",
                capsize=3,
                color=color,
                label=target.title(),
            )
        ax.axhline(0, color="#64748b", lw=1)
        ax.set(
            xticks=np.arange(len(keys)),
            xticklabels=[
                k.replace("p1_", "H1 ").replace("p2_", "H2 ").replace("ot1_", "OT ")
                for k in keys
            ],
            ylabel="CRPS change: tempo − current default",
            title="2026 primary, throughout regulation"
            if name == "primary_2026"
            else "2027 first-overtime holdout",
        )
        ax.tick_params(axis="x", rotation=65)
        ax.grid(axis="y", alpha=0.15)
        ax.legend()
    fig.suptitle(
        "Tempo-reference correction · lower is better · paired game-bootstrap 95% intervals\nCheckpoint labels give seconds remaining in the period",
        fontsize=13,
    )
    fig.savefig(OUT / "checkpoint_changes.png", dpi=160)
    fig.savefig(OUT / "checkpoint_changes.pdf")
    plt.close(fig)


if __name__ == "__main__":
    main()
