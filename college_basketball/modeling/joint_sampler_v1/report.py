from joint_support import *
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

LABELS = {
    "normal": "Normal baseline",
    "normal_fitted": "Fitted normal",
    "student_t": "Student-t marginals",
    "skew_normal": "Skew-normal marginals",
    "hybrid": "Skew total / t margin",
    "empirical_raw": "Raw empirical pairs",
    "empirical_95": "95% empirical / 5% normal",
    "empirical_gaussian": "Empirical marginals + Gaussian copula",
    "empirical_independent": "Empirical marginals, independent",
}


def ci(v):
    return f'{v["mean"]:+.6f} [{v["ci95"][0]:+.6f}, {v["ci95"][1]:+.6f}]'


def main():
    r = read(OUT / "evaluation.json")
    lines = [
        "# Empirical joint sampler versus normal and parametric alternatives",
        "",
        "**The empirical sampler is competitive for ordinary joint total/spread probabilities, but it does not clearly beat the hybrid skew-total / Student-t-margin alternative on the tails. Defaults remain unchanged.** Its historical paired dependence adds little beyond an ordinary Gaussian copula with the same empirical marginals.",
        "",
        "## What the earlier matching counts mean",
        "",
        "The matching counts were real calibration evidence. Across 5,713 games, 25 margin outcomes fell beyond the normal model’s two 0.1% thresholds; normal expected 11.4 and Student-t expected 24.8. The week-bootstrap interval for the observed rate corresponds to roughly 16–36 events. At the upper-total 1% threshold, 78 occurred, normal expected 57.2 and skew-normal expected 78.1; the corresponding rate interval is roughly 64–92 events. These are bootstrap intervals for historical event rates, expressed as counts in this sample, not prediction intervals for the next season.",
        "",
        "Thus normal is too thin in these particular marginal tails. The uncertainty is the exact size and transferability of the correction, not whether those count matches are meaningful. A confidence interval can exclude the old event rate while the paired score interval still includes zero: plausible rates between the old and new predictions can favor a smaller adjustment. Moreover, a total or margin tail being calibrated separately does not establish their probability of occurring together.",
        "",
        "At standardized thresholds the per-game probabilities vary little, so aggregate counts capture much of the marginal calibration signal. For actual line pairs, probabilities vary with forecast scale and dependence. This study therefore also scores every game’s four possible total/spread outcomes and includes dependence controls. No model was evaluated only on games that happened to be surprising.",
        "",
        "## Locked design",
        "",
        "The donor bank contains all 5,708 eligible 2025 games. Each paired home/away residual is Cholesky-whitened by its archived pregame covariance, then the bank is recentered exactly as the existing empirical simulator. Each 2026 forecast recolors every donor row with its own covariance. Enumeration eliminates Monte Carlo error. The sampler reproduces the existing implementation under identical sampled donor indices to numerical precision.",
        "",
        "All 5,713 eligible 2026 games are scored. These seasons were inspected previously, and the hybrid marginal choice was motivated by those earlier results. This is a fixed historical comparison, not a pristine holdout. Forecast center/covariance inputs are exactly the promoted combined p1e1u1 archives. The empirical bank retains its learned scale; frozen parametric location/scale fits can also change realized moments. These inputs do not imply identical final moments across families. No betting return, current-market or live/OT conclusion is claimed.",
        "",
        "The standalone Student-t and skew-normal fits are **marginal** distributions, not complete joint models. Here they use the forecast-specific Gaussian copula in total/margin coordinates. The hybrid uses skew-normal totals and Student-t margins with that same copula. A multivariate Student-t copula with tail dependence has not been tested. The fitted-normal control distinguishes shape gains from location/scale adjustment.",
        "",
        "The raw empirical candidate preserves donor pairs. A second candidate is the predeclared 95% empirical / 5% baseline-normal mixture, which gives probability beyond a finite donor bank. Its weight was never tuned. Two further controls have **identical mixed empirical marginals** but a Gaussian copula or independence. They isolate the value of paired dependence. No observed scored outcome had exactly zero probability in the raw empirical candidate in this sample.",
        "",
        "Nine synthetic line pairs cross total offsets −15/0/+15 with margin offsets −10/0/+10 around each game’s forecast; all are rounded to half-points. Each pair has four outcomes. Tail partitions cross low/central/high total and margin at fixed normal thresholds, giving nine cells. Primary metrics are joint line log loss, the 5% nine-cell tail log loss, and marginal 5%/1% tail scores. The 1% and rarer joint partitions are diagnostics. Intervals use 2,500 paired calendar-week resamples across 23 weeks; they are exploratory and unadjusted for multiple comparisons.",
        "",
        "## Joint probability scores",
        "",
        "Log loss is lower when the model gives more probability to the outcome that actually occurs, with wrong confident forecasts penalized. Lower is better.",
        "",
        "| Model | Joint line log loss | 5% tail-grid log loss | 1% tail-grid log loss |",
        "|---|---:|---:|---:|",
    ]
    for name in NAMES:
        values = [r["joint_lines"][name]["scores"]["log_loss"]["mean"]] + [
            r["scenarios"][f"tail_{a}"]["models"][name]["scores"]["log_loss"]["mean"]
            for a in [0.05, 0.01]
        ]
        lines.append(
            "| " + LABELS[name] + " | " + " | ".join(f"{v:.6f}" for v in values) + " |"
        )
    lines += [
        "",
        "| Candidate / comparison | Joint-line log-loss change [95% CI] | 5% tail-grid change [95% CI] |",
        "|---|---:|---:|",
    ]
    for name, control in [
        ("student_t", "normal"),
        ("skew_normal", "normal"),
        ("hybrid", "normal"),
        ("empirical_raw", "normal"),
        ("empirical_95", "normal"),
        ("empirical_95", "hybrid"),
        ("empirical_95", "empirical_gaussian"),
        ("empirical_95", "empirical_independent"),
    ]:
        a = r["joint_lines"][name]["comparisons"][control]["log_loss"]
        b = r["scenarios"]["tail_0.05"]["models"][name]["comparisons"][control][
            "log_loss"
        ]
        lines.append(f"| {LABELS[name]} − {LABELS[control]} | {ci(a)} | {ci(b)} |")
    lines += [
        "",
        "The 95% empirical mixture improves ordinary joint-line log loss by 0.000659 (about 0.060%) versus normal; its interval crosses zero. It is also not clearly better than the hybrid. Skew-normal marginals have a small joint-line improvement whose interval excludes zero, but they do worse on the more extreme tail grids. At the 5% tail grid the empirical mixture is slightly worse than both normal and hybrid; at 1%, the hybrid has the best point estimate among the primary candidates. No one family wins every objective.",
        "",
        "Paired empirical dependence does not improve ordinary line scoring over a Gaussian copula with the same empirical marginals (change +0.000023). At the 1% tail grid it beats the independent-marginal control by −0.000242 [−0.000368, −0.000131], but it does not clearly beat the same-marginal Gaussian copula. This supports retaining dependence; it does not establish a need for the full paired empirical dependence structure.",
        "",
        "## When both outcomes are extreme",
        "",
        "Here “both extreme” means total is outside its central interval **and** margin is outside its central interval, in any of the four directions. The nominal level is per marginal tail, not the joint-event probability.",
        "",
        "| Per-tail threshold | Observed both-extreme games | Normal expected | Hybrid expected | Empirical mixture expected |",
        "|---|---:|---:|---:|---:|",
    ]
    for a in [0.05, 0.01, 0.001]:
        s = r["scenarios"][f"tail_{a}"]["both_extreme"]
        lines.append(
            f'| {100*a:g}% | {s["events"]} | {s["expected"]["normal"]:.3f} | {s["expected"]["hybrid"]:.3f} | {s["expected"]["empirical_95"]:.3f} |'
        )
    lines += [
        "",
        "The normal model expected about 58 simultaneous 5%-tail outcomes versus 49 observed; the empirical mixture expected 64. Matching individual tail counts would not have revealed this. At the 1% thresholds only two joint-extreme games occurred, and at 0.1% none occurred. Those samples cannot distinguish the joint-tail models reliably.",
        "",
        "## Marginal tail counts, including the empirical sampler",
        "",
        "| Tail | Observed | Normal | Student-t | Skew-normal | Hybrid | Empirical mixture |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for a in [0.01, 0.001]:
        for target in ["total_lower", "total_upper", "margin_lower", "margin_upper"]:
            s = r["marginal"][str(a)][target]
            lines.append(
                "| "
                + f"{target}, {100*a:g}%"
                + " | "
                + str(s["events"])
                + " | "
                + " | ".join(
                    f'{s["expected"][n]:.1f}'
                    for n in [
                        "normal",
                        "student_t",
                        "skew_normal",
                        "hybrid",
                        "empirical_95",
                    ]
                )
                + " |"
            )
    lines += [
        "",
        "The empirical mixture predicts approximately 6.5 lower and 15.0 upper extreme margins where 14 and 11 occur. The hybrid predicts 12.2 and 12.7. Pairing historical errors does not automatically produce the best marginal tails. Conversely, skew-normal alone predicts only 2.8 lower extreme margins; its excellent high-total calibration should not be generalized to margins.",
        "",
        "## Context checks and decision",
        "",
        "The empirical mixture’s ordinary joint-line gain is stronger in games with expected margins ≤5 (−0.000939 [−0.001629, −0.000270]) and conference home games (−0.000708 [−0.001242, −0.000123]). It worsens the point estimate for expected margins >15 (+0.001237 [−0.000308, +0.002693]). These slices were declared before evaluation but are exploratory; no post-result routing was selected. Full binary, multicategory Brier, paired controls and slice results are in [evaluation.json](results/evaluation.json).",
        "",
        "Keep the normal default for now, while treating **skew-normal total / Student-t margin as the leading tail-focused parametric candidate**. The empirical sampler remains an ordinary-line competitor, not a demonstrated joint-tail upgrade. A later-season comparison with a coherent current-prior covariance, or a separately fitted tail-dependent copula, could distinguish the candidates. Neither was silently substituted into this experiment.",
        "",
        "## Verification and reproduction",
        "",
        "Eight tests check independent numerical copula integration, boundaries, paired empirical counts/ties, coherent cell probabilities, matching-marginal controls, exact integer donor counts and proper scoring. Normal forecasts exactly match the portable defaults, and the empirical sampler is matched to its original implementation. Run `test_joint.py`, `evaluate.py`, then `report.py` using the live runtime venv with the archived inputs available. The protocol and execution lock pin inputs and code.",
        "",
        "One numerical implementation correction is recorded in [implementation_amendment.json](implementation_amendment.json): raw cell probabilities are rounded back to exact integer donor counts so roundoff cannot disguise empty cells. Maximum probability change was 8.9e−16; no model, threshold or conclusion changed. Initial sources/results were preserved. No raw observed zero-probability events were found; the probability-floor diagnostic did not drive the reported rankings.",
        "",
        "![Joint comparison](results/joint_comparison.png)",
    ]
    (HERE / "report.md").write_text("\n".join(lines) + "\n")
    fig, axes = plt.subplots(2, 2, figsize=(13, 9), constrained_layout=True)
    names = ["student_t", "skew_normal", "hybrid", "empirical_95", "empirical_gaussian"]
    for ax, key, title in [
        (axes[0, 0], "joint_lines", "Ordinary total/spread line pairs"),
        (axes[0, 1], "tail_0.05", "5% joint tail partition"),
    ]:
        group = (
            r["joint_lines"] if key == "joint_lines" else r["scenarios"][key]["models"]
        )
        vals = [group[n]["comparisons"]["normal"]["log_loss"] for n in names]
        y = np.arange(len(names))
        mean = 1000 * np.array([v["mean"] for v in vals])
        bounds = 1000 * np.array([v["ci95"] for v in vals])
        ax.errorbar(
            mean,
            y,
            xerr=np.vstack([mean - bounds[:, 0], bounds[:, 1] - mean]),
            fmt="o",
            capsize=3,
            color="#2563eb",
        )
        ax.axvline(0, color="#64748b", lw=1)
        ax.set(
            yticks=y,
            yticklabels=[LABELS[n] for n in names],
            xlabel="Log-loss change × 1,000 (lower is better)",
            title=title,
        )
        ax.invert_yaxis()
        ax.grid(axis="x", alpha=0.15)
    colors = ["#2563eb", "#9333ea", "#d97706"]
    ax = axes[1, 0]
    levels = [0.05, 0.01]
    x = np.arange(2)
    for j, n in enumerate(["normal", "hybrid", "empirical_95"]):
        ax.bar(
            x + (j - 1) * 0.22,
            [
                r["scenarios"][f"tail_{a}"]["both_extreme"]["expected"][n]
                for a in levels
            ],
            width=0.21,
            color=colors[j],
            label=LABELS[n],
        )
    ax.scatter(
        x,
        [r["scenarios"][f"tail_{a}"]["both_extreme"]["events"] for a in levels],
        c="black",
        marker="D",
        label="Observed",
        zorder=4,
    )
    ax.set(
        xticks=x,
        xticklabels=["5% each marginal tail", "1% each marginal tail"],
        ylabel="Both-extreme games",
        title="Simultaneous total and margin extremes",
    )
    ax.legend(fontsize=8)
    ax = axes[1, 1]
    x = np.arange(2)
    for j, n in enumerate(["normal", "hybrid", "empirical_95"]):
        ax.bar(
            x + (j - 1) * 0.22,
            [
                r["marginal"]["0.001"][t]["expected"][n]
                for t in ["margin_lower", "margin_upper"]
            ],
            width=0.21,
            color=colors[j],
            label=LABELS[n],
        )
    ax.scatter(x, [14, 11], c="black", marker="D", zorder=4, label="Observed")
    ax.set(
        xticks=x,
        xticklabels=["Lower margin tail", "Upper margin tail"],
        ylabel="Games beyond threshold",
        title="Normal 0.1% margin thresholds",
    )
    ax.legend(fontsize=8)
    from matplotlib.ticker import MaxNLocator

    for ax in axes[0]:
        ax.xaxis.set_major_locator(MaxNLocator(4))
    axes[1, 1].get_legend().remove()
    fig.suptitle(
        "Empirical joint sampler: modest line gains, mixed tail results\n5,713 historical regulation outcomes · frozen 2025 donor bank",
        fontsize=15,
    )
    fig.savefig(OUT / "joint_comparison.png", dpi=160)
    fig.savefig(OUT / "joint_comparison.pdf")
    plt.close(fig)


if __name__ == "__main__":
    main()
