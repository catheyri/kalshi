"""Generate paired shape/late-game illustrations from the fitted research tools."""
from support import *
from simulator import Continuation
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def main():
    model = Continuation()
    base = dict(
        period=2,
        remaining=60,
        home_observed_fouls=8,
        away_observed_fouls=9,
        home_observed_fta=9,
        away_observed_fta=7,
        pregame_pace=70,
        pregame_ppp=[1.1, 1.05],
        first_half_pace=34,
        clock_group_complete=True,
        pending_free_throws=0,
        asof_day=20818,
    )
    cases = [
        ("Tied 72–72", 72, 72),
        ("Leading 75–70", 75, 70),
        ("Leading 90–60", 90, 60),
    ]
    results = {}
    fig, axes = plt.subplots(1, 3, figsize=(13, 4), constrained_layout=True)
    for ax, (label, home, away) in zip(axes, cases):
        state = {**base, "home_score": home, "away_score": away}
        r, reg, final = model.simulate(state, 50000, 20261231)
        remaining = reg.sum(axis=1) - home - away
        settlement = final.sum(axis=1) - home - away
        bins = np.arange(0, max(35, int(np.quantile(settlement, 0.995))) + 2) - 0.5
        ax.hist(
            remaining,
            bins=bins,
            weights=np.full(len(reg), 1 / len(reg)),
            alpha=0.6,
            label="Regulation",
        )
        ax.hist(
            settlement,
            bins=bins,
            weights=np.full(len(final), 1 / len(final)),
            histtype="step",
            lw=1.5,
            label="With empirical OT",
        )
        ax.set(
            title=label + " • 1:00 left",
            xlabel="Additional points, both teams",
            ylabel="Simulated probability",
        )
        ax.legend(fontsize=8)
        results[label] = {"state": state, "forecast": r}
        np.savez_compressed(
            DATA / ("scenario_" + str(home) + "_" + str(away) + ".npz"),
            regulation=reg,
            final=final,
        )
    fig.suptitle(
        "State-conditioned historical continuation • illustrative benchmark, not live prices",
        fontsize=12,
    )
    fig.savefig(RESULTS / "scenario_distributions.png", dpi=170)
    fig.savefig(RESULTS / "scenario_distributions.pdf")
    plt.close(fig)
    write(RESULTS / "scenario_examples.json", results)
    print(
        {
            k: {
                "remaining_points": sum(v["forecast"]["remaining_mean_points"]),
                "remaining_fta": sum(v["forecast"]["remaining_mean_fta"]),
                "regulation_skew": v["forecast"]["regulation"]["total"]["skew"],
                "with_ot_skew": v["forecast"]["including_overtime"]["total"]["skew"],
            }
            for k, v in results.items()
        }
    )


if __name__ == "__main__":
    main()
