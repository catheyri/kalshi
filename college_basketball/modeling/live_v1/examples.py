"""Illustrative states and sensitivity plots; these are not current games."""
from common import *
from simulator import LiveSimulator
import copy, time
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def main():
    model = LiveSimulator("frozen")
    base = dict(
        period=2,
        remaining=60.0,
        score=[75, 70],
        possession=0,
        shot_clock=25.0,
        team_fouls=[8, 9],
        phase="live",
        arrow=1,
        timeouts=[1, 1],
        clock_running=True,
        asof_day=20818,
        pace_prior=70.0,
        ppp_prior=[1.1, 1.05],
        team_ft_probability=[0.78, 0.72],
    )
    examples = {
        "leader_ball": base,
        "trailer_ball": {**base, "possession": 1},
        "short_shot_clock": {**base, "shot_clock": 5.0},
        "one_and_one": {
            **base,
            "score": [72, 72],
            "phase": "free_throw",
            "clock_running": False,
            "team_fouls": [8, 7],
            "pending_ft": dict(team=0, remaining=2, one_and_one=True, probability=0.78),
        },
        "two_guaranteed": {
            **base,
            "score": [72, 72],
            "phase": "free_throw",
            "clock_running": False,
            "team_fouls": [8, 10],
            "pending_ft": dict(
                team=0, remaining=2, one_and_one=False, probability=0.78
            ),
        },
        "overtime_start": {
            **base,
            "period": 3,
            "remaining": 300.0,
            "score": [75, 75],
            "shot_clock": 30.0,
            "regulation_score": [75, 75],
        },
        "halftime_blowout": {
            **base,
            "remaining": 1200.0,
            "score": [60, 30],
            "shot_clock": 30.0,
            "team_fouls": [0, 0],
            "phase": "inbound",
            "clock_running": False,
        },
    }
    reports = {}
    paths = {}
    latencies = {}
    for i, (name, state) in enumerate(examples.items()):
        t = time.perf_counter()
        result, reg, final, stats = model.simulate(
            state, 20000, 20261231 + i, total_line=155.5, home_handicap=-5
        )
        latencies[name] = time.perf_counter() - t
        reports[name] = dict(state=state, result=result)
        paths[name] = final
        write(
            HERE / "examples" / f"{name}.json",
            dict(state=state, total_line=155.5, home_handicap=-5),
        )
        np.savez_compressed(
            DATA / f"example_{name}.npz", regulation=reg, final=final, stats=stats
        )
    write(
        RESULTS / "scenario_examples.json",
        dict(created_at_utc=now(), examples=reports, latency_seconds=latencies),
    )
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5), constrained_layout=True)
    labels = {
        "leader_ball": "Leader has ball, 25s shot clock",
        "trailer_ball": "Trailer has ball, 25s shot clock",
        "short_shot_clock": "Leader has ball, 5s shot clock",
    }
    for name, label in labels.items():
        x = paths[name]
        axes[0].hist(
            x.sum(1),
            bins=np.arange(145, 207, 2),
            histtype="step",
            density=True,
            lw=1.8,
            label=label,
        )
        axes[1].hist(
            x[:, 0] - x[:, 1],
            bins=np.arange(-17.5, 25.5, 1),
            histtype="step",
            density=True,
            lw=1.8,
            label=label,
        )
    axes[0].set(
        xlabel="Final total, including overtime",
        ylabel="Probability density",
        title="75–70, one minute remaining",
    )
    axes[1].set(
        xlabel="Final home margin",
        ylabel="Probability density",
        title="Possession and shot clock change the distribution",
    )
    axes[0].legend(fontsize=8)
    axes[1].legend(fontsize=8)
    fig.savefig(RESULTS / "live_scenarios.png", dpi=170)
    fig.savefig(RESULTS / "live_scenarios.pdf")
    plt.close(fig)
    print(
        {
            k: round(v["result"]["including_overtime"]["total"]["mean"], 3)
            for k, v in reports.items()
        },
        flush=True,
    )


if __name__ == "__main__":
    main()
