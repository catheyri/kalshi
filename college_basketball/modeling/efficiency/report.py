"""Write a compact report from the locked experiment artifacts."""
import json

from data import HERE


def main():
    folder = HERE / "results/v0"
    selection = json.loads((folder / "selection.json").read_text())
    test = json.loads((folder / "test_results.json").read_text())
    validation = json.loads((folder / "validation_results.json").read_text())
    joined = json.loads((folder / "pace_integration.json").read_text())
    selected = selection["selected"]
    key, cfg = selected["key"], selected["config"]
    main_result = test["models"][key]
    lines = [
        "# Efficiency v0 findings",
        "",
        "Implemented from the additive-versus-log-link discussion in **Research Basketball Betting Models**. "
        "The other thread's ongoing pace work is unchanged; integration uses its already locked pace-v0 replay forecasts.",
        "",
        f"**Selected: {cfg['family']} model, {cfg['lane']} training, "
        f"{'flat weighting' if cfg['half_life'] is None else str(cfg['half_life']) + '-day half-life'}, "
        f"shrinkage {cfg['shrinkage']}, {cfg['carryover']:.0%} prior-season team carryover.** "
        f"Selected using 2025 MAE across {selection['configurations_compared']} configurations before replaying 2026.",
        "",
        "## Efficiency forecasting",
        "",
        "Errors below are **points per 100 own regulation possessions**, averaged equally over the two team observations in each strict-label game. "
        "Possessions are the target's denominator and training exposure, not known pregame inputs.",
        "",
        "| Model | 2025 validation MAE | 2026 MAE | 2026 RMSE | 2026 bias |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, result in test["baselines"].items():
        v = validation["baselines"][name]
        lines.append(
            f"| {name.replace('_', ' ')} | {v['mae']:.3f} | {result['mae']:.3f} | {result['rmse']:.3f} | {result['bias']:+.3f} |"
        )
    for finalist in selection["finalists"]:
        k = finalist["key"]
        result = test["models"][k]["strict"]
        label = k + (" **(selected)**" if k == key else "")
        lines.append(
            f"| {label} | {finalist['mae']:.3f} | {result['mae']:.3f} | {result['rmse']:.3f} | {result['bias']:+.3f} |"
        )
    ci = test["selected_minus_baselines"]["unadjusted_offense_defense"]
    simple_mae = test["baselines"]["unadjusted_offense_defense"]["mae"]
    lines += [
        "",
        f"The 2026 strict evaluation contains **{main_result['strict']['games']:,} games / {main_result['strict']['observations']:,} team observations**. "
        f"The selected model improves MAE over the raw offense/defense baseline by **{-ci['difference']:.3f} ({-ci['difference']/simple_mae:.1%})**, "
        f"with a paired week-block 95% interval of [{-ci['high']:.3f}, {-ci['low']:.3f}] for the improvement. "
        "This compares the whole model bundle: opponent adjustment, context, shrinkage, recency and preseason priors.",
        "",
        f"Estimated-label games are reported separately: {main_result['estimated']['games']:,} games, "
        f"MAE {main_result['estimated']['mae']:.3f}. Their denominator uncertainty makes this an approximate-label diagnostic. "
        f"The additive finalists activated their positivity guard {sum(v['additive_floor_uses'] for v in test['models'].values())} times.",
        "",
        "The combined additive challenger is essentially tied with the selected log-link model. "
        "It is slightly better on 2026 MAE, but the paired comparison interval includes zero; "
        "the default remains the model chosen on 2025.",
        "",
        "## Joining the pace forecast",
        "",
        f"Frozen pace model: `{joined['pace_model']}`. All rows below use exactly that same pregame pace forecast. "
        "Actual game possessions are never substituted into a score prediction.",
        "",
        "| Efficiency component | Regulation team-points MAE | Regulation-total MAE | Regulation-margin MAE | Games |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, result in joined["models"].items():
        m = result["all_reconciled_regulation_scores"]
        label = "Selected efficiency" if name == key else name.replace("_", " ")
        lines.append(
            f"| {label} | {m['team_points']['mae']:.3f} | {m['regulation_total']['mae']:.3f} | {m['regulation_home_margin']['mae']:.3f} | {m['games']:,} |"
        )
    diagnostic = main_result["diagnostics"]
    score_result = joined["models"][key]["all_reconciled_regulation_scores"]
    lines += [
        "",
        f"This retains **{joined['score_label_games_without_usable_exposure']} games without usable possession labels** for score evaluation because their regulation scores still reconcile. "
        "Overtime games remain included through their regulation scores; these are not final-score forecasts for games requiring overtime.",
        "",
        f"Calibration still needs work: predicted home margins average **{score_result['regulation_home_margin']['bias']:+.2f} points** above actual margins, "
        f"while predicted totals average {score_result['regulation_total']['bias']:+.2f} points above actual totals. "
        "No correction was fitted using these comparison outcomes. Venue and side calibration belong in the next chronologically locked experiment.",
        "",
        "The product of mean pace and mean PPP is a first approximation, not a joint score distribution. "
        f"The observed correlation between pace error and combined PPP error is {joined['pace_error_vs_combined_ppp_error_correlation_strict']:.3f}. "
        "Some dependence can arise from shared possession denominators; this cannot be interpreted as a causal pace effect.",
        "",
        f"Conditional on observed exposure, the predictive Pearson dispersion is {diagnostic['predictive_pearson_dispersion']:.3f} "
        f"and the two teams' PPP residual correlation is {diagnostic['home_away_ppp_residual_correlation']:.3f}. "
        "These are residual diagnostics, not an estimated Poisson variance or a calibrated probability model. "
        "No win probabilities or market profitability claims are produced.",
        "",
        "## Coverage, reproducibility and limits",
        "",
        "The frozen dataset provides 16,986 usable conference-affiliated games across 2024–2026 (98.52%), "
        "including 1,567 with no reliable joint lineup stretches. Team-level efficiency eligibility is independent of lineup quality. "
        "One additional game beyond the pace exclusions—401604426, Delaware State–Maryland-Eastern Shore—has period scores that do not reconcile and is retained without efficiency targets.",
        "",
        "Twelve core tests and two integration tests cover opponent adjustment on an uneven schedule, exposure scaling, shrinkage, "
        "same-day/previous-day/future leakage, season carryover, training lanes, overtime/own-team denominators, identity checks, "
        "neutral symmetry and joining forecast rather than realized pace. All pass. Source tables, experiment code, "
        "configuration, locked selection and forecast files are hashed. Full chronological forecasts remain in the ignored data directory.",
        "",
        "**2026 was already observed during pace and dataset work.** Efficiency settings were fixed using 2025 before this comparison; "
        "the season is not a project-wide untouched test. Confidence intervals do not eliminate hyperparameter-search uncertainty. "
        "Conference affiliation is inferred Division I membership. The exported model is a historical end-of-season fit, not a current-season model.",
        "",
        "## Next steps",
        "",
        "1. Evaluate upgrades on a newly locked future period; do not retune against this 2026 comparison.",
        "2. Add directional personnel and projected-rotation effects from historically available information, then consider stable team strength plus modest within-season drift.",
        "3. Calibrate the joint pace/efficiency score distribution, including overtime and shared residual dependence, before forecasting moneylines or total probabilities.",
        "4. Add possession-state efficiency only after possession-aligned state labels pass their own validation. Certified counts and partial reliable lineups do not by themselves certify those labels.",
        "",
        "See [README](README.md), [locked selection](results/v0/selection.json), [efficiency results](results/v0/test_results.json), "
        "and [pace integration](results/v0/pace_integration.json).",
        "",
    ]
    (HERE / "findings.md").write_text("\n".join(lines))
    print(HERE / "findings.md")


if __name__ == "__main__":
    main()
