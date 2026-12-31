from audit import HERE, OUT, read, np, ALPHAS
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

LABELS = {
    "normal_fixed": "Normal default",
    "normal_fitted": "Fitted normal",
    "student_t": "Student-t",
    "skew_normal": "Skew-normal",
}
COLORS = {
    "normal_fixed": "#2563eb",
    "normal_fitted": "#94a3b8",
    "student_t": "#d97706",
    "skew_normal": "#9333ea",
}


def main():
    r = read(OUT / "evaluation.json")
    fig, axes = plt.subplots(2, 2, figsize=(12, 9), constrained_layout=True)
    x = np.arange(len(ALPHAS))
    for i, target in enumerate(["total", "margin"]):
        for j, side in enumerate(["lower", "upper"]):
            ax = axes[i, j]
            rr = [r["targets"][target]["tails"][str(a)][side] for a in ALPHAS]
            obs = np.array([a["observed"]["mean"] for a in rr]) * 100
            bounds = np.array([a["observed"]["ci95"] for a in rr]) * 100
            for name in LABELS:
                ax.plot(
                    x,
                    [a["models"][name]["probability"] * 100 for a in rr],
                    label=LABELS[name],
                    color=COLORS[name],
                    lw=1.7,
                    ls="--" if name == "normal_fitted" else "-",
                )
            low = np.maximum(bounds[:, 0], 0.005)
            ax.errorbar(
                x,
                obs,
                yerr=np.vstack([obs - low, bounds[:, 1] - obs]),
                fmt="o",
                color="#111827",
                capsize=3,
                label="Observed, week-bootstrap 95% CI",
            )
            ax.set(
                yscale="log",
                ylim=(0.005, 18),
                xticks=x,
                xticklabels=[f"{100*a:g}%" for a in ALPHAS],
                xlabel="Normal-model tail threshold",
                ylabel="Games beyond threshold (%)",
                title=f"{target.title()} · {side} tail",
            )
            ax.grid(alpha=0.16)
    axes[0, 0].legend(fontsize=8, loc="lower left")
    fig.suptitle(
        "Outcome tails: heavier margins, asymmetric totals\n5,713 historical games · regulation only · frozen 2025 fits",
        fontsize=15,
    )
    fig.savefig(OUT / "tail_calibration.png", dpi=160)
    fig.savefig(OUT / "tail_calibration.pdf")
    plt.close(fig)
    lines = [
        "# Frozen distribution families: tail evaluation",
        "",
        "**Student-t is the promising margin alternative; skew-normal is the promising total alternative. Neither is promoted.** The extreme-margin calibration improvement is much larger than the overall average-density improvement suggested, but most paired score intervals still include zero. The total improvement is asymmetric rather than a general need for heavier tails.",
        "",
        "This evaluates all 5,713 eligible 2026 regulation-score games using archived combined `p1e1u1` means/covariances. The four distribution fits were already fixed using 2025 errors. These seasons have been inspected before: this is a new tail-focused analysis, not a new untouched-season validation. No empirical joint sampler was fitted or evaluated.",
        "",
        "## How the test avoids selecting its own successes",
        "",
        "Each game's normal forecast defines fixed lower and upper thresholds at nominal 10%, 5%, 2.5%, 1%, 0.5% and 0.1% tail probabilities. All families price the same thresholds. Thresholds are half-points, eliminating integer pushes. Binary Brier/log losses score **every game**, including all the times a supposedly likely extreme does not happen. Selecting only realized surprises would incorrectly reward excessively wide distributions.",
        "",
        "The primary comparisons were the 5% and 1% thresholds. Calendar-week paired bootstrap uses 2,500 resamples across 23 weeks. Intervals are exploratory and not adjusted for the multiple comparisons. A fitted-normal control separates simple scale/location adjustment from shape. Point-offset sensitivity and quantile pinball scores were also specified before scoring.",
        "",
        "At the typical forecast SD, a 1% threshold is about 37 points from the predicted total and 27 points from the predicted home margin; a 0.1% threshold is about 49 and 36 points respectively. These are deviations from the forecast, not necessarily games with low absolute scores or large absolute winning margins.",
        "",
        "## Expected versus observed tail counts",
        "",
        "Lower/upper entries count the two sides separately, out of the same 5,713 games.",
        "",
        "| Target | Nominal tail | Observed lower / upper | Normal | Fitted normal | Student-t | Skew-normal |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for target in ["total", "margin"]:
        for a in [0.05, 0.01, 0.005, 0.001]:
            z = r["targets"][target]["tails"][str(a)]
            cells = [
                target,
                f"{100*a:g}%",
                f'{z["lower"]["events"]} / {z["upper"]["events"]}',
            ]
            cells += [
                f'{z["lower"]["models"][n]["expected_events"]:.1f} / {z["upper"]["models"][n]["expected_events"]:.1f}'
                for n in LABELS
            ]
            lines.append("| " + " | ".join(cells) + " |")
    lines += [
        "",
        "Margin errors are roughly symmetric but heavy-tailed. At the 0.1% thresholds, 25 outcomes occurred versus 11.4 expected under normal and 24.8 under Student-t. Total errors have a larger upper tail: at 1%, 78 upper-tail outcomes occurred versus 57.2 expected under normal and 78.1 under skew-normal. This does not mean skew-normal fixes every tail: it still predicts 59.2 lower-tail totals where only 47 occurred.",
        "",
        "## Proper scores at the locked primary thresholds",
        "",
        "Lower is better. Binary log loss averages upper/lower events over all games. Censored log loss pools the central outcomes into one category while retaining each extreme integer outcome's probability mass; it therefore checks both tail occurrence and severity without conditioning the evaluation sample on surprises.",
        "",
        "| Target | Tail | Family | Brier | Binary log loss | Censored log loss |",
        "|---|---:|---|---:|---:|---:|",
    ]
    for target in ["total", "margin"]:
        for a in [0.05, 0.01]:
            z = r["targets"][target]["tails"][str(a)]["both_sides"]
            for n in LABELS:
                scores = z[n]["scores"]
                lines.append(
                    f'| {target} | {100*a:g}% | {LABELS[n]} | {scores["brier"]["mean"]:.6f} | {scores["log_loss"]["mean"]:.6f} | {scores["censored_log_loss"]["mean"]:.6f} |'
                )
    lines += [
        "",
        "## Paired changes for the relevant alternatives",
        "",
        "Changes are candidate minus control; negative is better. CIs resample weeks together for both models.",
        "",
        "| Target / candidate | Tail | Binary log-loss change vs normal [95% CI] | Censored change vs normal [95% CI] | Censored change vs fitted normal [95% CI] |",
        "|---|---:|---:|---:|---:|",
    ]
    fmt = lambda v: f'{v["mean"]:+.6f} [{v["ci95"][0]:+.6f}, {v["ci95"][1]:+.6f}]'
    for target, name in [("total", "skew_normal"), ("margin", "student_t")]:
        for a in [0.05, 0.01, 0.001]:
            z = r["targets"][target]["tails"][str(a)]["both_sides"][name]["comparisons"]
            lines.append(
                f'| {target} / {LABELS[name]} | {100*a:g}% | {fmt(z["normal_fixed"]["log_loss"])} | {fmt(z["normal_fixed"]["censored_log_loss"])} | {fmt(z["normal_fitted"]["censored_log_loss"])} |'
            )
    lines += [
        "",
        "Student-t reduces margin binary tail log loss by about 0.44% at the 1% thresholds and 3.16% at 0.1%; the corresponding intervals still cross zero. Its 5% censored-score improvement narrowly excludes zero before multiplicity adjustment, and survives comparison to fitted normal. The signal merits follow-up but is small in absolute scoring terms and partly based on only 25 extreme outcomes.",
        "",
        "Skew-normal reduces total binary tail log loss by about 0.45% at 1% and 2.07% at 0.1%, with intervals crossing zero. Student-t does not improve the total 1% censored score, and significantly worsens the total lower-1% quantile pinball loss in this exploratory comparison. Applying symmetric fat tails indiscriminately would be a mistake. Skew-normal makes margin tail scores worse, especially on the lower side; its 2025 skew did not transfer to 2026's nearly symmetric margin errors.",
        "",
        "Fixed point-offset sensitivity agrees with the broad direction: Student-t's margin log loss improves at ±10, ±20 and ±30 points, but their paired intervals include zero; skew-normal's total log loss improves at ±15, ±25 and ±35, also with intervals including zero. All quantile, side-specific, fitted-normal-control and sensitivity results are in [evaluation.json](results/evaluation.json).",
        "",
        "## Decision and limits",
        "",
        "Keep the normal pregame default for now. Preserve **Student-t for margins** and **skew-normal for totals** as distinct candidates; avoid a single blanket replacement family. This study does not construct a coherent joint score sampler from those two marginal preferences. The empirical joint sampler remains the next requested topic.",
        "",
        "These are pregame regulation-score marginals. They do not validate final-score markets including overtime, the live simulator's state-dependent tails, joint total/spread bets, or historical betting profitability. The live engine already produces integer-score paths with overtime rather than imposing a normal final-score distribution. The next comparison should test the empirical joint sampler against these frozen marginal benchmarks and inspect joint tail dependence; no new default is justified by merely matching the aggregate rare-event counts.",
        "",
        "## Reproduction",
        "",
        "Use the live runtime venv to run `audit.py`, `test_tail_scores.py`, then `report.py` in this folder. [protocol.json](protocol.json) locks the inputs, family parameters and score definitions. [protocol_amendments.json](protocol_amendments.json) records one implementation-only fix: NumPy boolean outcomes were explicitly converted to floats after the initial run failed before producing scores. The original locked source is preserved; no sample, metric or model was retuned.",
        "",
        "![Tail calibration](results/tail_calibration.png)",
    ]
    (HERE / "report.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
