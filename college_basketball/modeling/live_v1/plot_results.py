from common import *
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def main():
    r = read(RESULTS / "evaluation_2026.json")
    keys = ["15", "30", "60", "120", "300", "1200", "overtime"]
    labels = ["0–15s", "15–30s", "30–60s", "1–2m", "2–5m", "5–20m", "OT"]
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5), constrained_layout=True)
    for ax, target in zip(axes, ["total", "margin"]):
        for model, label in [
            ("pooled", "Pooled behavior, same rules"),
            ("state", "State-aware behavior"),
        ]:
            y = [
                r["strata"]["clock_" + k][model]["final"][target]["crps"] for k in keys
            ]
            ax.plot(labels, y, "o-", label=label)
        ax.set(
            title=f"Final {target}: distribution error",
            ylabel="CRPS (lower is better)",
            xlabel="Clock at historical snapshot",
        )
        ax.legend(fontsize=8)
        ax.grid(alpha=0.15)
        ax.tick_params(axis="x", labelsize=9, labelrotation=15)
    fig.savefig(RESULTS / "validation_by_clock.png", dpi=170)
    fig.savefig(RESULTS / "validation_by_clock.pdf")
    plt.close(fig)
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.5), constrained_layout=True)
    for ax, target in zip(axes, ["total", "margin"]):
        ax.plot([0, 1], [0, 1], color="gray", ls="--", label="Perfect calibration")
        for model, label in [
            ("pooled", "Pooled behavior"),
            ("state", "State-aware behavior"),
        ]:
            b = r["pricing_calibration"][model][target]
            ax.plot(
                [x["predicted"] for x in b],
                [x["observed"] for x in b],
                "o-",
                label=label,
            )
        ax.set(
            title=f"Late-game {target} probabilities",
            xlabel="Predicted probability",
            ylabel="Observed frequency",
            xlim=(0, 1),
            ylim=(0, 1),
        )
        ax.legend(fontsize=8)
    fig.savefig(RESULTS / "pricing_calibration.png", dpi=170)
    fig.savefig(RESULTS / "pricing_calibration.pdf")
    plt.close(fig)


if __name__ == "__main__":
    main()
