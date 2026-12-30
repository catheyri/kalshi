"""Render fixed combined-model results without selecting or promoting a default."""
from dependencies import *


def main():
    r = read(RESULTS / "comparison.json")
    s = r["seasons"]["2026"]
    v = r["seasons"]["2025"]
    models = s["models"]
    b = models["p0e0u0"]["scores"]["all_scores"]
    c = models["p1e1u1"]["scores"]["all_scores"]
    ci = s["comparisons"]["p1e1u1_vs_release"]
    decision = {
        "recorded_at_utc": now(),
        "candidate": "p1e1u1",
        "baseline": "p0e0u0",
        "comparison_sha256": sha(RESULTS / "comparison.json"),
        "development_primary_loss_improved": c["mean_nll"] < b["mean_nll"],
        "development_margin_mae_improved": c["margin"]["mae"] < b["margin"]["mae"],
        "development_total_mae_improved": c["total"]["mae"] < b["total"]["mae"],
        "development_absolute_margin_bias_improved": abs(c["margin"]["bias"])
        < abs(b["margin"]["bias"]),
        "fresh_confirmation": False,
        "default_changed": False,
        "promotion_eligible": False,
        "disposition": "Retain the requested combined model as an explicit challenger. New prospective combined-model evidence is required before promotion; preserve existing protocols.",
    }
    write(RESULTS / "decision.json", decision)
    lines = [
        "# Combined model: development comparison",
        "",
        "**Implemented and tested; defaults unchanged.** The requested combination improves aggregate development accuracy and distribution scoring. It remains an explicit research challenger pending a separately registered fresh comparison.",
        "",
        "## Primary comparison",
        "",
        "The season ending 2026 contains **5,752 reconciled-score games**: 5,157 with strict exposures, 556 estimated, and 39 with unavailable exposures. Every score game is evaluated for every model. Pace and PPP diagnostics use the same 5,157 strict games. Forecasts and residual calibration obey the two-UTC-date information lag.",
        "",
        "| Metric | Released baseline | Combined candidate |",
        "|---|---:|---:|",
    ]
    for label, old, new in [
        (
            "Pace MAE, possessions",
            models["p0e0u0"]["pace_mae_strict"],
            models["p1e1u1"]["pace_mae_strict"],
        ),
        (
            "PPP MAE per 100 possessions",
            models["p0e0u0"]["ppp_mae_per100_strict"],
            models["p1e1u1"]["ppp_mae_per100_strict"],
        ),
        ("Total MAE, points", b["total"]["mae"], c["total"]["mae"]),
        ("Margin MAE, points", b["margin"]["mae"], c["margin"]["mae"]),
        ("Home-margin bias, points", b["margin"]["bias"], c["margin"]["bias"]),
        ("Total bias, points", b["total"]["bias"], c["total"]["bias"]),
        ("Average total/margin negative log density", b["mean_nll"], c["mean_nll"]),
        ("Average total/margin CRPS, points", b["mean_crps"], c["mean_crps"]),
    ]:
        lines.append(f"| {label} | {old:.5f} | {new:.5f} |")
    lines += [
        "",
        "Lower MAE, CRPS and negative log density are better; bias is predicted minus observed. The baseline uses the unchanged released flat pace and efficiency v0 means. Because the default has no distribution output, probabilistic scoring attaches the existing pooled earlier-error joint-covariance method to those means. That comparison wrapper is not a newly deployed baseline.",
        "",
        "Paired 95% calendar-week bootstrap intervals for candidate minus baseline (5,000 replicates, 23 weeks):",
        "",
        "| Difference | Estimate | 95% interval |",
        "|---|---:|---:|",
    ]
    for key, label in [
        ("nll", "Average negative log density"),
        ("crps", "Average CRPS"),
        ("total_mae", "Total MAE"),
        ("margin_mae", "Margin MAE"),
        ("margin_absolute_bias", "Absolute margin bias"),
    ]:
        d = ci[key]
        lines.append(
            f"| {label} | {d['difference']:+.5f} | [{d['low']:+.5f}, {d['high']:+.5f}] |"
        )
    lines += [
        "",
        "**These are development intervals, not fresh confirmation or search-adjusted significance.** The components and these seasons had already been examined before this combination was requested. No settings were retuned here. The 2025 secondary comparison is directionally consistent; its full metrics are retained in the result JSON.",
        "",
        "## What each component contributes",
        "",
        "| Fixed combination | 2025 distribution loss | 2026 distribution loss | 2026 total MAE | 2026 margin MAE |",
        "|---|---:|---:|---:|---:|",
    ]
    names = {
        "p0e0u0": "Released baseline + pooled variance",
        "p1e0u0": "Richer pace only",
        "p0e1u0": "Conference efficiency only",
        "p0e0u1": "Selected uncertainty only",
        "p1e1u0": "Both mean changes",
        "p1e0u1": "Richer pace + uncertainty",
        "p0e1u1": "Conference efficiency + uncertainty",
        "p1e1u1": "All three (requested)",
    }
    for key, label in names.items():
        a = models[key]["scores"]["all_scores"]
        vv = v["models"][key]["scores"]["all_scores"]
        lines.append(
            f"| {label} | {vv['mean_nll']:.6f} | {a['mean_nll']:.6f} | {a['total']['mae']:.4f} | {a['margin']['mae']:.4f} |"
        )
    lines += [
        "",
        "The full requested combination has the lowest distribution loss among these eight fixed variants in both seasons. It was designated the primary candidate before evaluation; this is not a new hyperparameter selection. Richer pace supplies most of the total-MAE gain, the conference correction supplies most of the margin-MAE and bias gain, and selected uncertainty improves distribution scoring without moving the means.",
        "",
        "The existing research distribution used original drift pace plus efficiency v0 and a small covariance adjustment to score means. Its selected-uncertainty version scores 4.064115 in 2026 versus 4.058342 for the new combination. Candidate-minus-reference loss is −0.00577, interval [−0.00947, −0.00228]. Margin MAE improves by 0.12587 points; total MAE is essentially tied (+0.00048, interval [−0.02670, +0.02520]). Thus the result is not solely an artifact of comparing against the older flat pace model.",
        "",
        "## Calibration and regressions",
        "",
        "| 2026 population | Games | Baseline total / margin 90% coverage | Combined coverage | Baseline margin MAE / bias | Combined margin MAE / bias |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for key, label in [
        ("all_scores", "All scores"),
        ("conference_home", "Conference home"),
        ("nonconference_home", "Nonconference home"),
        ("neutral", "Neutral"),
        ("first_five", "Either team before fifth prior game"),
        ("established", "Both teams at least 15 prior games"),
        ("estimated", "Estimated exposures"),
        ("unavailable_exposure", "Unavailable exposures"),
    ]:
        old = models["p0e0u0"]["scores"][key]
        new = models["p1e1u1"]["scores"][key]
        lines.append(
            f"| {label} | {old['games']} | {100*old['total']['coverage_90']:.2f}% / {100*old['margin']['coverage_90']:.2f}% | {100*new['total']['coverage_90']:.2f}% / {100*new['margin']['coverage_90']:.2f}% | {old['margin']['mae']:.3f} / {old['margin']['bias']:+.3f} | {new['margin']['mae']:.3f} / {new['margin']['bias']:+.3f} |"
        )
    lines += [
        "",
        "- Conference-home margin MAE falls from 9.003 to 8.810 and bias from +2.022 to +0.330. Conference-home total coverage falls to 89.12%, so better margins do not imply perfect total calibration.",
        "- First-five-game coverage improves substantially, but early total bias worsens from −0.740 to −1.041 points. The early subgroup contains only five week blocks; its distribution-loss interval crosses zero.",
        "- Established-team total coverage is 89.21%, below the nominal 90%. Estimated-exposure total coverage is lower still, 87.05%. Preserve these diagnostics instead of judging calibration from the aggregate alone.",
        "- The 39 unavailable-exposure games remain included. Margin MAE worsens from 9.511 to 10.077, while total MAE improves. Their distribution-loss difference is +0.00628 with a wide interval [−0.01270, +0.03316]. This sparse subgroup is unresolved, not evidence to discard those games.",
        "- Neutral-site distribution-loss improvement is uncertain: its paired interval crosses zero. All calendar-month and label-quality slices remain in the complete comparison.",
        "",
        "## Implementation and verification",
        "",
        "Each of the four mean combinations has an independent, chronologically built residual history. The selected variance model subtracts historical pregame rating covariance and adds upcoming covariance once. Routed efficiency covariance is recomputed from the corrected model’s free-parameter Hessian with the fixed venue coefficient represented as an exposure offset. Off-route efficiency PPP and covariance remain exactly v0; score means can change everywhere because pace changes, and predictive covariance can change through calibration history.",
        "",
        "Twelve new tests passed: conditional curvature versus an independent dense calculation, routing of means and covariance, future outcome/pair/residual exclusion, unchanged point means under variance changes, no double-counting, retained predictions without counts, positive covariance, simulation moments and single-week interval handling. The separate verifier reproduces all eight combinations, independently checks sampled past-only residual statistics, and checks unchanged original archives and protocols.",
        "",
        "The inherited curvature scale is a calibrated proxy. Pair-based venue estimates and previous-season prior means are conditioned on; their uncertainty is not separately propagated. Continuous Gaussian regulation scores still omit integer scores, ties, overtime, projected-lineup scenarios and market settlement. No betting-price or profitability conclusion is supported.",
        "",
        "## Disposition",
        "",
        "**Retain the complete combination as an explicit challenger; keep current defaults.** It passes the intended development comparison, with modest error gains and a meaningful reduction in historical home-margin bias. It has not passed a fresh combined-model confirmation.",
        "",
        "Preserve the existing conference-only Dec 28–Feb 7 and research-cycle Jan–March protocols. Neither automatically covers this new combination. A separately registered prospective comparison and timestamped forecast archive are required before promotion. No automation was created.",
        "",
        "See [implementation and commands](README.md), [frozen protocol](protocol.json), [complete results](results/comparison.json), [decision](results/decision.json), and [verification](results/verification.json).",
        "",
    ]
    (HERE / "report.md").write_text("\n".join(lines))
    print(HERE / "report.md")


if __name__ == "__main__":
    main()
