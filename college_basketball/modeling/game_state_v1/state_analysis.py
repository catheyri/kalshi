"""Describe state-dependent event rates and build an empirical continuation benchmark."""
from support import *
from collections import defaultdict
import duckdb

SAMPLE_TIMES = [
    1200,
    900,
    600,
    300,
    240,
    225,
    210,
    195,
    180,
    165,
    150,
    135,
    120,
    105,
    90,
    75,
    60,
    45,
    30,
    15,
]
OUTCOMES = [
    "home_remaining_points",
    "away_remaining_points",
    "home_remaining_fta",
    "away_remaining_fta",
    "home_remaining_fouls",
    "away_remaining_fouls",
    "home_remaining_fga",
    "away_remaining_fga",
]


def read_windows():
    c = duckdb.connect(config={"threads": 2, "memory_limit": "2GB"})
    c.read_json(str(DATA / "windows.json"), format="array").create_view("windows")
    q = c.execute("select * from windows where period=2 and season in (2025,2026)")
    names = [d[0] for d in q.description]
    rows = [dict(zip(names, r)) for r in q.fetchall()]
    c.close()
    return rows


def features(g, pace, ppp, half1, state=True):
    r = g["remaining"]
    margin = g["home_score"] - g["away_score"]
    total = g["home_score"] + g["away_score"]
    # Fine score differences matter most near the horn. No final margin, future
    # possession count, derived intent/garbage-time flag or final lineup enters X.
    scale = max(2.0, 2 * np.sqrt(r / 60))
    base = [(pace - 70) / 6, (ppp[0] - 1.05) / 0.15, (ppp[1] - 1.05) / 0.15]
    if state:
        base += [
            margin / scale,
            abs(margin) / scale,
            (half1 - pace / 2) / 4,
            (total - pace * sum(ppp) * (1 - r / 2400)) / 20,
            g["home_observed_fouls"] / 5,
            g["away_observed_fouls"] / 5,
            g["home_observed_fta"] / 10,
            g["away_observed_fta"] / 10,
        ]
    return base


def group_name(margin):
    a = abs(margin)
    return (
        "tied"
        if a == 0
        else "1-3"
        if a <= 3
        else "4-8"
        if a <= 8
        else "9-15"
        if a <= 15
        else "16+"
    )


def main():
    panel, _ = load_panel()
    z = np.load(ROOT / "data/modeling/combined_v1/inputs.npz")
    pace_all = z["pace_richer"]
    ppp_all = z["ppp_hybrid"]
    index = {g["game_id"]: i for i, g in enumerate(panel)}
    windows = read_windows()
    keep = [
        g
        for g in windows
        if g["game_id"] in index and primary(panel[index[g["game_id"]]])
    ]
    groups = defaultdict(list)
    for g in keep:
        if g["season"] != 2026:
            continue
        r = g["remaining"]
        band = (
            "0-1"
            if r <= 60
            else "1-2"
            if r <= 120
            else "2-4"
            if r <= 240
            else "4-5"
            if r <= 300
            else "5-10"
            if r <= 600
            else "10-20"
        )
        groups[(band, group_name(g["home_score"] - g["away_score"]))].append(g)
    summaries = []
    for (band, margin), rows in sorted(groups.items()):
        secs = sum(g["window_seconds"] for g in rows)
        points = sum(g["home_next_points"] + g["away_next_points"] for g in rows)
        fta = sum(g["home_next_fta"] + g["away_next_fta"] for g in rows)
        fga = sum(g["home_next_fga"] + g["away_next_fga"] for g in rows)
        tpa = sum(g["home_next_three_pa"] + g["away_next_three_pa"] for g in rows)
        trailing_fouls = leading_fouls = 0
        trailing_fga = leading_fga = trailing_3pa = leading_3pa = 0
        for g in rows:
            leader = "home" if g["home_score"] > g["away_score"] else "away"
            trailer = "away" if leader == "home" else "home"
            trailing_fouls += g[trailer + "_next_fouls"]
            leading_fouls += g[leader + "_next_fouls"]
            trailing_fga += g[trailer + "_next_fga"]
            leading_fga += g[leader + "_next_fga"]
            trailing_3pa += g[trailer + "_next_three_pa"]
            leading_3pa += g[leader + "_next_three_pa"]
        summaries.append(
            {
                "minutes_remaining_band": band,
                "starting_margin": margin,
                "games": len({g["game_id"] for g in rows}),
                "windows": len(rows),
                "clock_minutes": secs / 60,
                "points_per_clock_minute_both_teams": points * 60 / secs,
                "fta_per_clock_minute_both_teams": fta * 60 / secs,
                "fga_per_clock_minute_both_teams": fga * 60 / secs,
                "three_share": tpa / fga if fga else None,
                "trailing_fouls_per_minute": trailing_fouls * 60 / secs
                if margin != "tied"
                else None,
                "leading_fouls_per_minute": leading_fouls * 60 / secs
                if margin != "tied"
                else None,
                "trailing_three_share": trailing_3pa / trailing_fga
                if trailing_fga and margin != "tied"
                else None,
                "leading_three_share": leading_3pa / leading_fga
                if leading_fga and margin != "tied"
                else None,
            }
        )
    arrays = defaultdict(list)
    for g in keep:
        i = index[g["game_id"]]
        p = panel[i]
        pace = pace_all[i]
        ppp = ppp_all[i]
        if g["remaining"] not in SAMPLE_TIMES or p["half1"] is None:
            continue
        arrays["game_ids"].append(g["game_id"])
        arrays["seasons"].append(g["season"])
        arrays["days"].append(p["day"])
        arrays["remaining"].append(g["remaining"])
        arrays["x"].append(features(g, pace, ppp, p["half1"]))
        arrays["x_static"].append(features(g, pace, ppp, p["half1"], False))
        arrays["y"].append([g[k] for k in OUTCOMES])
        arrays["score"].append([g["home_score"], g["away_score"]])
        arrays["pregame_mean"].append((pace * ppp).tolist())
    np.savez_compressed(
        DATA / "state_library.npz", **{k: np.array(v) for k, v in arrays.items()}
    )
    report = {
        "created_at_utc": now(),
        "2026_primary_games_with_windows": len(
            {g["game_id"] for g in keep if g["season"] == 2026}
        ),
        "2026_full_primary_games": sum(
            primary(g) and g["season"] == 2026 for g in panel
        ),
        "groups": summaries,
        "outcome_columns": OUTCOMES,
        "state_library_sha256": sha(DATA / "state_library.npz"),
        "windows_sha256": sha(DATA / "windows.json"),
        "interpretation": "Predictive associations by state at window start. Event rates are per game-clock minute, not wall time. Shot rate is not possession pace. Fouls do not prove intentional-foul intent. No-count games have no weight here.",
        "default_changed": False,
    }
    write(RESULTS / "state_trends.json", report)
    print(
        json.dumps(
            [r for r in summaries if r["minutes_remaining_band"] in ["0-1", "2-4"]],
            indent=2,
        ),
        flush=True,
    )
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5), constrained_layout=True)
    bands = ["10-20", "5-10", "4-5", "2-4", "1-2", "0-1"]
    for margin in ["tied", "1-3", "4-8", "9-15", "16+"]:
        points = []
        ft = []
        for band in bands:
            r = next(
                x
                for x in summaries
                if x["minutes_remaining_band"] == band
                and x["starting_margin"] == margin
            )
            points.append(r["points_per_clock_minute_both_teams"])
            ft.append(r["fta_per_clock_minute_both_teams"])
        axes[0].plot(bands, points, marker="o", label=margin)
        axes[1].plot(bands, ft, marker="o", label=margin)
    for ax, title in zip(
        axes,
        ["Points per game-clock minute", "Free throws attempted per game-clock minute"],
    ):
        ax.set(
            title=title,
            xlabel="Minutes left in second half",
            ylabel="Both teams combined",
        )
        ax.legend(title="Starting lead", fontsize=8)
    fig.suptitle("2026 historical game-state behavior • usable-count games")
    fig.savefig(RESULTS / "state_trends.png", dpi=170)
    fig.savefig(RESULTS / "state_trends.pdf")
    plt.close(fig)


if __name__ == "__main__":
    main()
