from context import *
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def ci(v):
    return f'{v["mean"]:+.4f} [{v["ci95"][0]:+.4f}, {v["ci95"][1]:+.4f}]'


def main():
    e = read(OUT / "evaluation.json")
    d = read(OUT / "decision.json")
    old = read(PREVIOUS / "results/evaluation.json")
    groups = e["groups"]
    lines = [
        "# Tempo-reference correction with current combined priors",
        "",
        "**The older priors did not explain the failed bias guardrail.** With current combined pace/PPP priors, the repeated cohort’s halftime bias still changes +0.109 → −0.444. A new random primary cohort improves clearly, and late/OT safeguards pass. Keep the correction experimental under the locked rules; no after-the-fact routing or retuning was introduced.",
        "",
        "## Current priors and controlled comparison",
        "",
        "The full_context richer-pace model uses exactly the selected slow-drift configuration, including adjusted strength, rest, calendar, repeat-opponent and lagged player-minute rotation features. The builder reproduces all 5,752 archived 2026 richer-pace forecasts with maximum absolute difference 3.4e−13, then generates 2,234 chronological 2027 forecasts. Archived old/corrected PPP predictions are routed using the existing nonneutral same-conference rule; 161 games take the correction. All as-of information retains the two-UTC-day lag.",
        "",
        "These are the promoted **combined mean priors**. The live engine accepts pace and PPP means and does not consume the pregame score-covariance artifact; its latent uncertainty and simulation rules remain identical in both arms. No covariance or efficiency-updating change is being tested.",
        "",
        "Every one of the 7,554 available previously evaluated 2027 states matches the previous replay exactly except for priors and study bookkeeping. A further 500 random regulation-game selections exclude the previous primary cohort, while retaining prior OT-diagnostic overlaps to avoid outcome-dependent exclusion. Seventeen such overlaps are disclosed. There are 499 usable new-primary games, 499 repeated-cohort games, and 111 usable first-OT games. In total 14,462 states were scored, including a separate pending-FT slice. All 1,063 unique selected games reconcile FGA/FTA counts.",
        "",
        "The additional regulation sample is new to primary live replay, but the season was previously inspected and some OT diagnostics overlap. This is not a pristine-season claim. Before simulation, an initial selection that mistakenly excluded the complete OT diagnostic cohort was corrected; original files and the reason are retained in [protocol_amendment.json](protocol_amendment.json). The final sampling rule and all promotion thresholds were locked before any new accuracy scoring.",
        "",
        "## Results with current combined priors",
        "",
        "Final-score totals include any future overtime. CRPS measures the predictive distribution in point units; lower CRPS and MAE are better. Checkpoints are averaged within games before aggregation.",
        "",
        "| Population | Games / states | Total bias: V2 → tempo | Total MAE | Total CRPS | Margin CRPS |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    selected = [
        ("New primary, all regulation states", groups["fresh_2027"]["overall"]),
        ("New primary, halftime", groups["fresh_2027"]["slices"]["halftime"]),
        (
            "New primary, close final two minutes",
            groups["fresh_2027"]["slices"]["late_close"],
        ),
        ("Repeated cohort, all regulation states", groups["repeat_2027"]["overall"]),
        ("Repeated cohort, halftime", groups["repeat_2027"]["slices"]["halftime"]),
        ("First overtime", groups["overtime_2027"]["overall"]),
        ("Pending free throws", groups["pending_free_throws"]["overall"]),
    ]
    for label, g in selected:
        a = g["models"]["default"]["scores"]
        b = g["models"]["tempo"]["scores"]
        cells = [label, f'{g["games"]} / {g["states"]}'] + [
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
    for label, g in selected:
        lines.append(
            "| "
            + " | ".join(
                [label]
                + [
                    ci(g["paired"][t][m])
                    for t, m in [
                        ("total", "crps"),
                        ("total", "mae"),
                        ("margin", "crps"),
                    ]
                ]
            )
            + " |"
        )
    lines += [
        "",
        "The new primary total-CRPS gain is −0.0357 [−0.0563, −0.0152], with MAE improving 8.296 → 8.221. The repeated cohort’s full-game CRPS is effectively unchanged. Close-late total CRPS improves slightly; margin CRPS worsens by +0.00455 [0.00042, 0.00881], which is within the predeclared +0.03 noninferiority limit. Passing a safeguard does not mean every metric improves. First-OT total MAE improves 6.197 → 6.172, while total CRPS is effectively unchanged.",
        "",
        "## Did changing the priors fix the earlier failure?",
        "",
        "Identical 499-game cohort and identical halftime states:",
        "",
        "| Prior provider | V2 halftime bias | Corrected halftime bias | V2 → corrected CRPS |",
        "|---|---:|---:|---:|",
    ]
    for label, g in [
        (
            "Older pace-v0 / efficiency-v0",
            old["groups"]["external_2027"]["slices"]["halftime"],
        ),
        (
            "Current richer pace / conference-only efficiency",
            groups["repeat_2027"]["slices"]["halftime"],
        ),
    ]:
        a = g["models"]["default"]["scores"]["total"]
        b = g["models"]["tempo"]["scores"]["total"]
        lines.append(
            f'| {label} | {a["bias"]:+.4f} | {b["bias"]:+.4f} | {a["crps"]:.4f} → {b["crps"]:.4f} |'
        )
    lines += [
        "",
        "The prior change barely alters this cohort’s average halftime bias. The correction raises absolute bias by 0.335 points with current priors, still above the locked 0.20 limit. This narrows the explanation: the previous failure was not an artifact of using the older prior provider.",
        "",
        "## Regulation versus overtime contribution",
        "",
        "| Halftime population / engine | Regulation point bias | OT-contribution bias | Final-total bias |",
        "|---|---:|---:|---:|",
    ]
    for label, name in [
        ("New primary", "fresh_2027"),
        ("Repeated cohort", "repeat_2027"),
    ]:
        for model in ["default", "tempo"]:
            g = groups[name]["slices"]["halftime"]["models"][model]
            final = g["scores"]["total"]["bias"]
            reg = g["quantities_bias"]["regulation"]["points"]
            lines.append(
                f"| {label} / {model} | {reg:+.3f} | {final-reg:+.3f} | {final:+.3f} |"
            )
    lines += [
        "",
        "In the repeated cohort, the correction improves regulation-point bias from +0.641 to +0.105 but leaves about −0.55 points of OT-contribution bias. The previous near-zero final bias partly relied on cancellation. The additional sample has less overtime (3.41% observed versus 6.41% in the repeated cohort) and a larger regulation bias, so lowering event volume helps more. These are descriptive differences between random cohorts, not rules for routing future games. Do not adjust OT probability just to match either realized frequency.",
        "",
        "The correction reduces remaining-regulation FGA bias in both cohorts (about +0.80 → +0.48 new; +0.70 → +0.37 repeated), but also worsens FTA bias (−0.16 → −0.44 new; −0.02 → −0.29 repeated). It does not independently repair all event-volume components.",
        "",
        "## Locked decision",
        "",
        "| Check | Result | Observed |",
        "|---|---|---|",
    ]
    for name, v in d["checks"].items():
        observed = v.get("observed", "verified")
        observed = ci(observed) if isinstance(observed, dict) else str(observed)
        lines.append(f'| {name} | {"PASS" if v["passed"] else "FAIL"} | {observed} |')
    lines += [
        "",
        "All checks except repeated-cohort halftime bias pass. **No default change.** This is a repeatable average improvement with a specific bias-stability issue, not a finding that the correction has no value. The matched current-prior experiment answers the requested prior-provider question; further changes would need a separate hypothesis and validation, not a retroactive alteration of this test’s rule.",
        "",
        "## Verification and reproduction",
        "",
        "Six promotion-rule tests passed. Historical richer-pace and adjusted-strength features reproduce to numerical precision, source/player hashes are verified, original PPP identities and chronology are preserved, all repeated causal states match, and first-OT checkpoints remain fixed to period 3. Frozen historical experiments are unchanged. State IDs, full paired scores, coverage, source hashes and the decision are saved under `results/`; large generated priors/states/rows remain under ignored `data/modeling/tempo_combined_priors_v1/`.",
        "",
        "Use the live runtime venv. Preparation order is `prepare_priors.py`, `prepare_states.py`, then run `verify.py` to lock/check the prepared execution inputs before `evaluate.py`, `decision.py`, and `report.py`. Existing protocols/results are frozen; do not rerun selection or overwrite artifacts. The new prior builder is a historical research adapter, not an unattended current-season feed.",
        "",
        "![Current-prior tempo comparison](results/tempo_combined.png)",
    ]
    (HERE / "report.md").write_text("\n".join(lines) + "\n")
    fig, axes = plt.subplots(1, 2, figsize=(12, 5), constrained_layout=True)
    gg = [
        groups["fresh_2027"]["overall"],
        groups["repeat_2027"]["overall"],
        groups["fresh_2027"]["slices"]["late_close"],
        groups["overtime_2027"]["overall"],
    ]
    labels = [
        "New 499 games",
        "Repeated 499 games",
        "New close late states",
        "111 first-OT games",
    ]
    for ax, target in zip(axes, ["total", "margin"]):
        v = [g["paired"][target]["crps"] for g in gg]
        y = np.array([x["mean"] for x in v])
        b = np.array([x["ci95"] for x in v])
        ax.errorbar(
            y,
            np.arange(4),
            xerr=np.vstack([y - b[:, 0], b[:, 1] - y]),
            fmt="o",
            capsize=3,
            color="#2563eb",
        )
        ax.axvline(0, lw=1, color="#64748b")
        ax.set(
            yticks=np.arange(4),
            yticklabels=labels,
            xlabel="CRPS change: corrected − V2",
            title=target.title(),
        )
        ax.invert_yaxis()
        ax.grid(axis="x", alpha=0.15)
    from matplotlib.ticker import MaxNLocator

    for ax in axes:
        ax.xaxis.set_major_locator(MaxNLocator(5))
    fig.suptitle(
        "Tempo correction with current combined priors\nLower is better · paired game-bootstrap 95% intervals",
        fontsize=14,
    )
    fig.savefig(OUT / "tempo_combined.png", dpi=160)
    fig.savefig(OUT / "tempo_combined.pdf")
    plt.close(fig)


if __name__ == "__main__":
    main()
