from config import *
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def f(x, places=2):
    return "—" if x is None else f"{x:.{places}f}"


def row(label, block, name):
    m = block["models"][name]
    t, s = m["final"]["total"], m["final"]["margin"]
    return f"| {label} | {f(t['bias'])} | {f(t['mae'])} | {f(t['crps'])} | {f(s['mae'])} | {f(s['crps'])} | {f(m['fta']['mean'])} |"


def main():
    result = read(OUT / "evaluation.json")
    cal = read(OUT / "calibration.json")
    prep = read(OUT / "preparation.json")
    extract = read(OUT / "extraction.json")
    bonus = read(OUT / "bonus_validation.json")
    overtime = read(OUT / "overtime_validation.json")
    old = result["groups"]["previous_2026"]
    fresh = result["groups"]["fresh_2026"]
    h, hf = old["slices"]["halftime"], fresh["slices"]["halftime"]
    names = ["current100", "none", "candidate"]
    labels = ["Current", "Update off", "Foul repair + calibration"]
    colors = ["#9399a5", "#4078b4", "#168979"]
    plt.rcParams.update(
        {"font.size": 10, "axes.spines.top": False, "axes.spines.right": False}
    )
    fig, axs = plt.subplots(2, 2, figsize=(12, 8), layout="constrained")
    ax = axs[0, 0]
    for i, (label, block) in enumerate([("Earlier sample", h), ("Fresh sample", hf)]):
        for j, name in enumerate(names):
            estimate = block["models"][name]["total_bias_interval"]
            y = estimate["mean"]
            lo, hi = estimate["ci95"]
            x = i + (j - 1) * 0.24
            ax.errorbar(
                x,
                y,
                yerr=[[y - lo], [hi - y]],
                fmt="o",
                color=colors[j],
                capsize=4,
                label=labels[j] if i == 0 else None,
            )
    ax.axhline(0, color="black", linewidth=0.8)
    ax.set(
        xticks=[0, 1],
        xticklabels=["Earlier sample", "Fresh sample"],
        ylabel="Predicted − actual final total (points)",
        title="Halftime bias; 95% game-bootstrap intervals",
    )
    ax.legend(fontsize=8, loc="center left")
    ax = axs[0, 1]
    for i, (label, block) in enumerate([("Earlier sample", h), ("Fresh sample", hf)]):
        for j, name in enumerate(names):
            ax.bar(
                i + (j - 1) * 0.24,
                block["models"][name]["fta"]["mean"],
                width=0.22,
                color=colors[j],
            )
        actual = block["models"]["candidate"]["fta"]["actual"]
        ax.hlines(actual, i - 0.4, i + 0.4, color="black", linewidth=2)
        ax.text(i, actual + 0.35, "Actual " + f(actual, 1), ha="center", fontsize=9)
    ax.set(
        xticks=[0, 1],
        xticklabels=["Earlier sample", "Fresh sample"],
        ylabel="Remaining FTA, including overtime",
        title="Halftime free-throw generation",
    )
    ax = axs[1, 0]
    buckets = ["halftime", "1200", "300", "late_under2"]
    for name, label, color in zip(names, labels, colors):
        ax.plot(
            range(len(buckets)),
            [
                old["slices"][b]["models"][name]["final"]["total"]["crps"]
                for b in buckets
            ],
            marker="o",
            label=label,
            color=color,
        )
    ax.set(
        xticks=range(len(buckets)),
        xticklabels=["Halftime", "5–20 min", "2–5 min", "Last 2 min"],
        ylabel="Total CRPS (lower is better)",
        title="Earlier sample: distribution accuracy",
    )
    ax = axs[1, 1]
    for name, label, color in zip(names, labels, colors):
        ax.plot(
            range(len(buckets)),
            [
                fresh["slices"][b]["models"][name]["final"]["total"]["crps"]
                for b in buckets
            ],
            marker="o",
            label=label,
            color=color,
        )
    ax.set(
        xticks=range(len(buckets)),
        xticklabels=["Halftime", "5–20 min", "2–5 min", "Last 2 min"],
        ylabel="Total CRPS (lower is better)",
        title="Fresh sample: distribution accuracy",
    )
    fig.suptitle("Foul/bonus repair with efficiency updating disabled", fontsize=16)
    fig.savefig(OUT / "validation.png", dpi=170)
    fig.savefig(OUT / "validation.pdf")
    plt.close(fig)
    comparison = h["comparisons"]["none"]["total"]["crps"]
    freshcmp = hf["comparisons"]["none"]["total"]["crps"]
    sections = [
        "# Foul and bonus generation: isolated candidate",
        "",
        f"The candidate reduces the earlier sample’s halftime total bias from {f(h['models']['none']['final']['total']['bias'])} to {f(h['models']['candidate']['final']['total']['bias'])} points with the raw efficiency update off. On the separate fresh sample, halftime bias is {f(hf['models']['candidate']['final']['total']['bias'])}, versus {f(hf['models']['none']['final']['total']['bias'])} with only the update disabled. Defaults remain unchanged.",
        "",
        "![Historical foul and bonus validation](results/validation.png)",
        "",
        "## What changed",
        "",
        "The seventh-foul one-and-one, tenth-foul two-shot award, offensive-foul exception, halftime reset and overtime foul carry were already implemented correctly. The problem was upstream event generation and calibration, rather than the bonus thresholds.",
        "",
        f"The repair recovers {extract['weighted_episodes']:,.0f} weighted 2024–2025 transitions. It recognizes a matching offensive-foul/turnover pair as one decision and retains otherwise unambiguous transitions after uncertain shot clocks. Legal alternatives receive fractional weights summing to one; elapsed duration rules out impossible alternatives. Ambiguous actors, terminal actions and invalid scoring periods remain excluded locally. This adds training information without creating fake certainty about court location.",
        "",
        "Ordinary-game common-foul and shooting-foul intensities are then calibrated jointly with event speed and shot-making log odds. Four controls per half fit four observed development moments: remaining points, FTA, FGA and counted team fouls. First-half targets stop at halftime; second-half targets include overtime. There is no final-score additive correction. The calibration disables raw scoring-based efficiency updating but preserves observed score, clock, possession, shot clock, team fouls, pending penalties and state-dependent behavior.",
        "",
        "The ordinary controls taper between five and two minutes remaining and have no direct effect at two minutes or less. Repaired hazards still apply there; future overtime can also be affected. Overtime uses the existing legal five-minute periods and carried foul counts. No late-game safety claim is based on tapering alone: late states are evaluated separately below.",
        "",
        "| Control | First half | Second half / overtime |",
        "| --- | ---: | ---: |",
    ]
    for i, label in enumerate(
        [
            "Common-foul intensity multiplier",
            "Shooting-foul intensity multiplier",
            "Event-speed multiplier",
            "Shot-making logit offset",
        ]
    ):
        sections.append(
            f"| {label} | {f(cal['parameters'][i], 4)} | {f(cal['parameters'][i + 4], 4)} |"
        )
    sections += [
        "",
        "Multipliers are relative to the repaired hazard model, with the pre-existing event-speed calibration retained underneath them. Their effects combine; they are not percentage changes in realized game-level counts.",
        "",
        "## Historical validation",
        "",
        f"Calibration used only the previously selected 2025 development games, with an event model trained on 2024. All parameters were locked before any 2026 candidate simulation. Evaluation uses event training from 2024–2025. The earlier random sample contains {old['overall']['games']} usable games; the new sample retains {fresh['overall']['games']} of 500 selected games and {fresh['overall']['states']:,} usable states. The fresh selection is disjoint from both the earlier random and tied-late samples. No excluded game was replaced. A separate 423-game tied-late supplement is also evaluated.",
        "",
        "The 2026 season has been examined in other project research. The new games provide a fresh replay comparison, not a claim that the season is a pristine holdout. Each evaluated state/model uses 2,048 draws and matched seeds; earlier baselines are reused, with exact replay checks where new instrumentation is added. Slices weight games equally, and paired uncertainty resamples games rather than snapshots.",
        "",
        f"Raw NCAA FTA and FGA counts exactly match verified box totals in all {prep['audit']['2025_games']} development and {prep['audit']['2026_games']} distinct evaluation games, including the tied-late supplement. Future labels subtract causal observed counters. Raw counted foul events supply the foul labels. These labels are stripped before forecasting. Known-possession primary games carry the evaluation; no-count games receive no weight.",
        "",
        f"### Halftime: earlier sample ({h['games']} games)",
        "",
        "| Model | Total bias | Total MAE | Total CRPS | Margin MAE | Margin CRPS | Predicted FTA |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    sections += [row(label, h, name) for name, label in zip(names, labels)]
    sections += [
        "",
        f"Actual remaining FTA: **{f(h['models']['candidate']['fta']['actual'])}**. Candidate-minus-update-off total CRPS: {f(comparison['mean'], 3)}, 95% paired interval [{f(comparison['ci95'][0], 3)}, {f(comparison['ci95'][1], 3)}].",
        "",
        f"### Halftime: fresh sample ({hf['games']} games)",
        "",
        "| Model | Total bias | Total MAE | Total CRPS | Margin MAE | Margin CRPS | Predicted FTA |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    sections += [row(label, hf, name) for name, label in zip(names, labels)]
    sections += [
        "",
        f"Actual remaining FTA: **{f(hf['models']['candidate']['fta']['actual'])}**. Candidate-minus-update-off total CRPS: {f(freshcmp['mean'], 3)}, 95% paired interval [{f(freshcmp['ci95'][0], 3)}, {f(freshcmp['ci95'][1], 3)}].",
        "",
        "### Structural check at halftime",
        "",
        "| Sample / quantity | Update-off prediction | Candidate prediction | Actual |",
        "| --- | ---: | ---: | ---: |",
    ]
    for label, block in [("Earlier", h), ("Fresh", hf)]:
        for quantity in ["fta", "fga", "fouls"]:
            a, b = (
                block["models"]["none"][quantity],
                block["models"]["candidate"][quantity],
            )
            sections.append(
                f"| {label}: {quantity.upper()} | {f(a['mean'])} | {f(b['mean'])} | {f(b['actual'])} |"
            )
    residual_interval = hf["models"]["candidate"]["total_bias_interval"]["ci95"]
    sections += [
        "",
        f"The fresh sample retains a +{hf['models']['candidate']['final']['total']['bias']:.2f}-point halftime bias (95% interval [{residual_interval[0]:+.2f}, {residual_interval[1]:+.2f}]). Its predicted field-goal attempts exceed the actual average by {hf['models']['candidate']['fga']['bias']:.2f}, while foul counts are close and FTA remain slightly low. This points toward residual shot-volume calibration as a follow-up; it is not a causal decomposition of the remaining scoring error. No parameters were adjusted after seeing these validation results.",
        "",
        "### Bonus mechanism",
        "",
        "FTA types below use retrospective labels from a unique same-clock foul. Compound or unlinked awards stay unknown. Bonus-entry counts independently track whether each defense reaches its seventh and tenth counted fouls after halftime.",
        "",
        "| Sample / quantity | Update-off prediction | Candidate prediction | Classified actual |",
        "| --- | ---: | ---: | ---: |",
    ]
    bonus_notes = []
    for label, key in [("Earlier", "previous_2026"), ("Fresh", "fresh_2026")]:
        block = bonus[key]
        for predkey, actualkey in [
            ("bonus_fta", "bonus"),
            ("shooting_fta", "shooting"),
            ("and_one_fta", "and_one"),
            ("seventh_foul_entries", "seventh_foul_entries"),
            ("tenth_foul_entries", "tenth_foul_entries"),
        ]:
            sections.append(
                f"| {label}: {predkey} | {f(block['predicted']['none'][predkey])} | {f(block['predicted']['candidate'][predkey])} | {f(block['actual'][actualkey])} |"
            )
        bonus_notes.append(
            f"{label} actual special-penalty FTA average {f(block['actual']['special'])}; unclassified FTA average {f(block['actual']['unknown'])}. These attempts are included in the overall verified FTA total but excluded from the classified mechanism comparison."
        )
    for note in bonus_notes:
        sections.extend(["", note])
    sections += [
        "",
        "### Late-game and distribution checks",
        "",
        "| Sample / slice | Games | Total CRPS: update off → candidate | Margin CRPS: update off → candidate | Total bias: candidate | FTA bias: candidate |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for label, group in [("Earlier", old), ("Fresh", fresh)]:
        for key in ["1200", "300", "late_under2", "late_close", "bonus"]:
            block = group["slices"][key]
            a, b = block["models"]["none"], block["models"]["candidate"]
            sections.append(
                f"| {label}: {key} | {block['games']} | {f(a['final']['total']['crps'], 3)} → {f(b['final']['total']['crps'], 3)} | {f(a['final']['margin']['crps'], 3)} → {f(b['final']['margin']['crps'], 3)} | {f(b['final']['total']['bias'])} | {f(b['fta']['bias'])} |"
            )
    sections += [
        "",
        "The `1200` slice covers second-half states with 5–20 minutes remaining; `300` covers 2–5 minutes. Late-close means at most two minutes and a margin no larger than eight points. Bonus means at least one team has seven counted fouls.",
        "",
    ]
    for label, block in [("Earlier", h), ("Fresh", hf)]:
        a, b = block["models"]["none"], block["models"]["candidate"]
        sections.append(
            f"{label} halftime central 90% coverage: totals {100*a['final']['total']['coverage90']:.1f}% → {100*b['final']['total']['coverage90']:.1f}%; margins {100*a['final']['margin']['coverage90']:.1f}% → {100*b['final']['margin']['coverage90']:.1f}%. Total threshold Brier: {a['final']['total']['brier']:.4f} → {b['final']['total']['brier']:.4f}; margin threshold Brier: {a['final']['margin']['brier']:.4f} → {b['final']['margin']['brier']:.4f}."
        )
        sections.append("")
    t = result["tied_late"]["models"]
    sections += [
        f"Tied-late overtime frequency is {100*t['candidate']['ot_observed']:.2f}%. Forecast probability is {100*t['none']['ot_probability']:.2f}% with updating off and {100*t['candidate']['ot_probability']:.2f}% in the candidate. Overtime Brier is {t['none']['ot_brier']:.4f} → {t['candidate']['ot_brier']:.4f}. This is an aggregate calibration check, not evidence that every tied state is calibrated.",
        "",
        f"A separate already-in-overtime check retains {overtime['games']} of 320 games, including {overtime['states_over_two_minutes']} states with more than two minutes remaining. Candidate total CRPS changes by {overtime['paired']['total']['mean']:+.3f} versus update-off, with 95% interval [{overtime['paired']['total']['ci95'][0]:+.3f}, {overtime['paired']['total']['ci95'][1]:+.3f}]; margin CRPS is essentially unchanged. Total bias increases from {overtime['models']['none']['total']['bias']:+.2f} to {overtime['models']['candidate']['total']['bias']:+.2f} points. Additional-overtime probability remains too high on this sample: {100*overtime['models']['candidate']['additional_ot_probability']:.1f}% predicted versus {100*overtime['actual_additional_ot_rate']:.1f}% observed (baseline {100*overtime['models']['none']['additional_ot_probability']:.1f}%). This is a remaining calibration issue, not evidence to remove the overtime tail. These supplemental results were not used to retune the candidate.",
        "",
        "## Limits and reproducibility",
        "",
        "The candidate improves total CRPS on both halftime samples, but calibration is incomplete: fresh halftime forecasts remain high, nominal 90% intervals cover roughly 93–94% of halftime outcomes, and additional overtime remains overpredicted. Spread distributions show no clear incremental gain from the foul repair beyond disabling the efficiency update. Defaults remain unchanged.",
        "",
        "Synthetic total/spread thresholds are used for Brier scoring; no historical market odds or profitability test is implied. Calibration targets aggregate counts and points, not all team-specific foul tendencies or latent game-to-game variance. Future rare technical/flagrant penalties are not separately generated; known pending special penalties remain supported, and the aggregate ordinary-foul fit can absorb some of their small contribution. Unknown court location remains a weighted approximation.",
        "",
        "Thirty existing legal-engine tests and ten candidate verification groups pass. Candidate checks cover exact unmodified-model replay under identity controls, disabled efficiency inputs, bonus/free-throw transitions, halftime and overtime rules, extraction weight conservation, ambiguity rejection, training-season separation and fresh-sample disjointness. The candidate and results remain isolated in `live_fouls_v2`; original frozen source/data hashes and defaults are unchanged.",
        "",
        "Calibration uses 261 games with usable first-half calibration checkpoints and 268 halftime games. A validation-label fix excludes first-half buzzer fouls from second-half future-foul counts; scoring and FTA labels were unaffected. The initial 2025 fit is preserved in `calibration_before_boundary_label_fix.json`, and its parameters were rechecked against corrected targets before any 2026 candidate evaluation.",
        "",
        "Reproduce in a new experiment copy with the dedicated `data/modeling/live_v1/.venv/bin/python`: run `extract.py`, `prepare.py`, `verify.py`, `calibrate.py`, `bonus_audit.py`, `evaluate_candidate.py`, `summarize_bonus.py`, then `write_report.py`. Calibration refuses to change after evaluation. `build_kernel.py` regenerates the derivative from immutable `live_v1` source and formats it with Black. The complete calibration history, source manifest, simulation rows and slice intervals are saved alongside this report or in the matching data folder.",
        "",
    ]
    (HERE / "report.md").write_text("\n".join(sections))
    verify_frozen()
    paths = (
        list(HERE.glob("*.py"))
        + list(HERE.glob("*.json"))
        + list(OUT.glob("*.json"))
        + [
            HERE / "report.md",
            OUT / "validation.png",
            OUT / "validation.pdf",
            DATA / "states.json",
            DATA / "simulations.json",
            DATA / "bonus_labels.json",
            DATA / "overtime_simulations.json",
            HERE / "README.md",
            DATA / "added_episodes.npz",
            DATA / "development.npz",
            DATA / "frozen.npz",
        ]
    )
    write(
        OUT / "artifact_manifest.json",
        dict(
            created_at_utc=now(),
            defaults_changed=False,
            files={
                str(p.relative_to(ROOT)): sha(p)
                for p in paths
                if p.name != "artifact_manifest.json"
            },
        ),
    )


if __name__ == "__main__":
    main()
