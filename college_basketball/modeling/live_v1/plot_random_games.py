"""Chronological full-game replay plots from a selection saved before replay.

Uses the frozen model without changing it. Final labels only annotate the plot
and close it once the final horn is observed. Forecast inputs contain priors and
raw event-prefix observations only.
"""
from common import *
from replay import Prefix, groups, espn_prefix, clock
from simulator import LiveSimulator
from collections import Counter
from zoneinfo import ZoneInfo
import argparse, time, duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator


def elapsed(period, remaining):
    return (
        (period - 1) * 1200 - remaining + 1200
        if period <= 2
        else 2400 + (period - 3) * 300 + 300 - remaining
    )


def rows_for(c, path, gid, ncaa):
    c.read_parquet(str(path)).create_view("source", replace=True)
    if ncaa:
        sql = """select game_play_number,period,clock,home,away,event_team,event_type,
            event_description,event_result,shot_value,player_1_id from source
            where cast(espn_game_id as varchar)=? order by game_play_number"""
    else:
        sql = """select period_number,clock_display_value,team_id,scoring_play,score_value,text
            from source where cast(game_id as varchar)=? order by game_play_number"""
    q = c.execute(sql, [gid])
    names = [x[0] for x in q.description]
    return [dict(zip(names, v)) for v in q.fetchall()]


def replay_game(g, nrows, erows, reverse, model, selection):
    gid = g["game_id"]
    predictions = []
    skipped = Counter()
    cross = espn_prefix(erows, g["home_id"], g["away_id"])
    if cross is None:
        raise ValueError(
            f"{gid}: ESPN scoring facts cannot be reconciled; do not silently resample"
        )
    draws = int(selection["draws_per_snapshot"])
    seed = (int(gid) + selection["selection_seed"]) % (2**31 - 1)
    common = dict(
        day=g["day"],
        season=g["season"],
        pace_prior=g["pace_prior"],
        ppp_prior=g["ppp_prior"],
        team_ids=[g["home_id"], g["away_id"]],
    )
    assert g["day"] > model.bundle["training_latest_day"] + 1

    # Unknown opening tip is marginalized, not learned from the future first play.
    opening = []
    for owner in [0, 1]:
        s = dict(
            period=1,
            remaining=1200.0,
            score=[0, 0],
            possession=owner,
            shot_clock=30.0,
            team_fouls=[0, 0],
            phase="live",
            arrow=1 - owner,
            timeouts=[4, 4],
            clock_running=True,
            **common,
        )
        _, final, _ = model.draws(s, draws // 2, seed + owner)
        opening.append(final.sum(axis=1))
    v = np.concatenate(opening)
    predictions.append(
        dict(
            elapsed_seconds=0.0,
            period=1,
            remaining=1200.0,
            kind="pregame_tip_mixture",
            mean=float(v.mean()),
            mc_standard_error=float(v.std(ddof=1) / np.sqrt(len(v))),
            q05=float(np.quantile(v, 0.05)),
            q95=float(np.quantile(v, 0.95)),
            seed=seed,
            score=[0, 0],
        )
    )
    p = Prefix(g["season"])
    last_success = 0.0
    previous_period = None
    previous_elapsed = 0.0

    def attempt(s, t, kind, event_id=None):
        nonlocal last_success
        item = dict(
            elapsed_seconds=float(t),
            period=s["period"] if s else p.period,
            remaining=s["remaining"] if s else p.remaining,
            kind=kind,
            event_id=event_id,
            score=list(p.score),
        )
        if s is None:
            reason = "Unresolved possession or rebound phase"
            skipped[reason] += 1
            predictions.append({**item, "mean": None, "reason": reason})
            return
        state = {**s, **common}
        if state.get("pending_ft", {}):
            f = state["pending_ft"]
            if f.get("player") is not None:
                state["shooter"] = (
                    str(common["team_ids"][f["team"]]) + ":" + f["player"]
                )
        if cross(state["period"], state["remaining"], True) != state["score"]:
            reason = "NCAA/ESPN prefix-score disagreement"
            skipped[reason] += 1
            predictions.append({**item, "mean": None, "reason": reason})
            return
        try:
            _, final, _ = model.draws(state, draws, seed)
        except ValueError as e:
            reason = str(e)
            skipped[reason] += 1
            predictions.append({**item, "mean": None, "reason": reason})
            return
        totals = final.sum(axis=1)
        predictions.append(
            {
                **item,
                "mean": float(totals.mean()),
                "mc_standard_error": float(totals.std(ddof=1) / np.sqrt(draws)),
                "q05": float(np.quantile(totals, 0.05)),
                "q95": float(np.quantile(totals, 0.95)),
                "seed": seed,
                "state": state,
            }
        )
        last_success = t

    def observed_horn(period):
        # This boundary occurs after all observed events in this period, never
        # while predicting an earlier instant. The horn resolves loose control.
        t = elapsed(period, 0.0)
        if period == 1 or p.score[0] == p.score[1]:
            s = p.state()
            if s is None:
                s = dict(
                    period=period,
                    score=list(p.score),
                    possession=0,
                    shot_clock=30.0,
                    team_fouls=list(p.fouls),
                    phase="live",
                    arrow=p.arrow if p.arrow is not None else 0,
                    timeouts=[3, 3],
                    clock_running=False,
                    arrow_uncertain=p.arrow is None,
                    observed_box=p.stats.tolist(),
                )
            s.update(
                period=period,
                remaining=0.0,
                phase="live",
                pending_ft=None,
                clock_running=False,
            )
            attempt(s, t, "observed_period_end")
        else:
            predictions.append(
                dict(
                    elapsed_seconds=float(t),
                    period=period,
                    remaining=0.0,
                    kind="observed_final_horn",
                    score=list(p.score),
                    mean=float(sum(p.score)),
                    mc_standard_error=0.0,
                )
            )

    for group in groups(nrows, reverse):
        period = group[0]["period"]
        remaining = group[0]["remaining"]
        if remaining is None:
            continue
        if previous_period is not None and period != previous_period:
            observed_horn(previous_period)
        p.consume(group)
        t = elapsed(period, remaining)
        if t < previous_elapsed:
            skipped["Source clock regression"] += 1
            continue
        previous_elapsed = t
        previous_period = period
        # The actual period-end forecast is appended after all same-clock events.
        if remaining == 0:
            continue
        due = t - last_success >= 30 or (period >= 2 and remaining <= 120)
        if due:
            attempt(p.state(), t, "completed_clock_group", group[-1]["id"])
    if previous_period is not None:
        observed_horn(previous_period)

    actual = [dict(elapsed_seconds=0.0, score=[0, 0], total=0)]
    keys = sorted(
        {
            (int(e["period_number"]), clock(e["clock_display_value"]))
            for e in erows
            if e["scoring_play"] and clock(e["clock_display_value"]) is not None
        },
        key=lambda v: elapsed(v[0], v[1]),
    )
    for period, r in keys:
        score = cross(period, r, True)
        actual.append(
            dict(
                elapsed_seconds=float(elapsed(period, r)), score=score, total=sum(score)
            )
        )
    final_time = elapsed(previous_period, 0.0)
    final_score = cross(previous_period, 0.0, True)
    assert final_score == [g["home_score"], g["away_score"]], (
        gid,
        "ESPN final mismatch",
        final_score,
    )
    assert p.score == final_score, (gid, "NCAA final mismatch", p.score, final_score)
    actual.append(
        dict(
            elapsed_seconds=float(final_time), score=final_score, total=sum(final_score)
        )
    )
    assert all(a["total"] <= b["total"] for a, b in zip(actual, actual[1:]))
    for point in predictions:
        if point.get("state"):
            assert (
                not {
                    "actual_reg",
                    "actual_final",
                    "actual_ot",
                    "points",
                    "home_score",
                    "away_score",
                }
                & point["state"].keys()
            )
        if point["mean"] is not None:
            assert point["mean"] >= sum(point["score"])
    return dict(
        game_id=gid,
        home=g["home_name"],
        away=g["away_name"],
        date_utc=g["date"],
        final_score=final_score,
        final_total=sum(final_score),
        total_seconds=final_time,
        actual=actual,
        predictions=predictions,
        forecast_updates=sum(x["mean"] is not None for x in predictions),
        withheld_snapshots=dict(skipped),
        prefix_diagnostics=dict(p.counts),
    )


def panel(ax, g, show_xlabel=True):
    px = [v["elapsed_seconds"] / 60 for v in g["predictions"]]
    py = [v["mean"] if v["mean"] is not None else np.nan for v in g["predictions"]]
    ax.axhline(
        g["final_total"],
        color="#1764a6",
        lw=2.25,
        label="Actual final total",
        zorder=3,
    )
    ax.step(
        px,
        py,
        where="post",
        color="#d76b18",
        lw=2.0,
        label="Predicted final total (including OT)",
        zorder=4,
    )
    ax.axvline(20, color="#bdc6ce", lw=1, ls="--", zorder=0)
    ax.text(
        20,
        0.025,
        "Halftime",
        transform=ax.get_xaxis_transform(),
        ha="center",
        va="bottom",
        fontsize=9,
        color="#607080",
    )
    date = (
        datetime.fromisoformat(g["date_utc"].replace("Z", "+00:00"))
        .astimezone(ZoneInfo("America/Los_Angeles"))
        .strftime("%b %-d, %Y")
    )
    ax.set_title(
        f"{g['away']} vs {g['home']}  |  {date}",
        loc="left",
        fontsize=13,
        fontweight="bold",
        pad=11,
    )
    ax.text(
        1.0,
        1.03,
        f"Final: {g['final_score'][1]}–{g['final_score'][0]}  ({g['final_total']} total)",
        transform=ax.transAxes,
        ha="right",
        va="bottom",
        fontsize=10,
        color="#435161",
    )
    end = g["total_seconds"] / 60
    ax.set_xlim(0, end + 0.6)
    ax.set_ylabel("Final total (combined points)")
    ax.set_xlabel("Game-clock minutes elapsed" if show_xlabel else "")
    ax.xaxis.set_major_locator(MultipleLocator(5))
    ax.yaxis.set_major_locator(MultipleLocator(5))
    ax.grid(axis="y", alpha=0.17)
    ax.spines[["top", "right"]].set_visible(False)
    ax.scatter([end], [g["final_total"]], color="#1764a6", s=28, zorder=6)


def main(selection_path):
    selection_path = Path(selection_path)
    out = selection_path.parent
    selection = read(selection_path)
    if (out / "replays.json").exists():
        raise FileExistsError("Replay already exists; do not replace the random sample")
    frozen = read(HERE / "evaluation_freeze.json")
    for path, digest in frozen["files"].items():
        assert sha(ROOT / path) == digest, path
    prior = priors()
    model = LiveSimulator("frozen")
    fs = read(ROOT / "data/bulk/manifest.json")["files"]
    meta = duckdb.connect(str(ROOT / "data/dataset/v1/dataset.duckdb"), read_only=True)
    reverse = dict(
        meta.execute("select game_id,source_home_away_reversed from games").fetchall()
    )
    meta.close()
    c = duckdb.connect(config={"threads": 2})
    games = []
    for gid in selection["game_ids"]:
        g = prior[gid]
        paths = {
            ds: ROOT
            / next(
                f["path"]
                for f in fs
                if f["dataset"] == ds and f["season"] == g["season"]
            )
            for ds in ["ncaa_pbp", "espn_pbp"]
        }
        n = rows_for(c, paths["ncaa_pbp"], gid, True)
        e = rows_for(c, paths["espn_pbp"], gid, False)
        start = time.monotonic()
        result = replay_game(g, n, e, reverse[gid], model, selection)
        result["runtime_seconds"] = time.monotonic() - start
        games.append(result)
        print(
            gid,
            result["forecast_updates"],
            "updates",
            result["withheld_snapshots"],
            "seconds",
            round(result["runtime_seconds"], 1),
            flush=True,
        )
    c.close()
    write(
        out / "replays.json",
        dict(
            selection=selection,
            games=games,
            model_freeze_sha256=sha(HERE / "evaluation_freeze.json"),
            defaults_changed=False,
        ),
    )
    render(games, out, selection)


def render(games, out, selection):
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "axes.labelcolor": "#334155",
            "text.color": "#172b42",
        }
    )
    values = [
        p["mean"] for g in games for p in g["predictions"] if p["mean"] is not None
    ]
    values += [g["final_total"] for g in games]
    ymin = np.floor((min(values) - 3) / 5) * 5
    ymax = np.ceil((max(values) + 3) / 5) * 5
    fig, axes = plt.subplots(3, 1, figsize=(13, 13), constrained_layout=False)
    for ax, g in zip(axes, games):
        panel(ax, g)
        ax.set_ylim(ymin, ymax)
    fig.suptitle(
        "Live-total forecasts versus the actual final total",
        fontsize=19,
        fontweight="bold",
        x=0.07,
        ha="left",
        y=0.98,
    )
    fig.text(
        0.07,
        0.95,
        "Same three random games • same chronological forecasts • dates shown in Pacific time",
        fontsize=11,
        color="#526273",
    )
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(
        handles,
        labels,
        loc="upper left",
        bbox_to_anchor=(0.065, 0.934),
        ncol=2,
        frameon=False,
        fontsize=11,
    )
    fig.text(
        0.07,
        0.014,
        "Predictions use only the observed event prefix and pregame priors. Orange gaps mark unavailable or ambiguous states.\nUpdates are about every 30 game-clock seconds, and at each usable event-clock group in the final two minutes.",
        fontsize=10,
        color="#526273",
    )
    fig.subplots_adjust(top=0.87, bottom=0.075, left=0.07, right=0.97, hspace=0.46)
    fig.savefig(out / "three_random_games_final_total.png", dpi=170)
    fig.savefig(out / "three_random_games_final_total.pdf")
    plt.close(fig)
    for g in games:
        fig, ax = plt.subplots(figsize=(13, 4.8))
        panel(ax, g)
        ax.set_ylim(ymin, ymax)
        ax.legend(loc="upper left", frameon=False, fontsize=10)
        fig.tight_layout(pad=2)
        fig.savefig(out / (g["game_id"] + "_final_total.png"), dpi=170)
        plt.close(fig)
    write(
        out / "manifest.json",
        dict(
            created_at_utc=now(),
            selection_seed=selection["selection_seed"],
            model_unchanged=True,
            files={
                p.name: sha(p)
                for p in out.iterdir()
                if p.is_file() and p.name != "manifest.json"
            },
            script_sha256=sha(Path(__file__)),
            pregame_input_sha256={
                name: sha(ROOT / "data/modeling/combined_v1" / name)
                for name in ["panel.json", "inputs.npz", "predictions.npz"]
            },
            defaults_changed=False,
        ),
    )
    print(out / "three_random_games_final_total.png", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("selection")
    parser.add_argument("--render-only", action="store_true")
    args = parser.parse_args()
    if args.render_only:
        path = Path(args.selection)
        render(read(path.parent / "replays.json")["games"], path.parent, read(path))
    else:
        main(args.selection)
