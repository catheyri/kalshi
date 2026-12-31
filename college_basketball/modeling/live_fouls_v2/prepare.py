from config import *
from replay import groups, stream
from collections import defaultdict, Counter
import duckdb


def halftime(g, w):
    box = [
        [
            w[f"{side}_remaining_{stat}"]
            for stat in ["fga", "fta", "oreb", "turnovers", "ftm", "points"]
        ]
        for side in ["home", "away"]
    ]
    score = [int(b[5]) for b in box]
    assert score == [g["home_points1"], g["away_points1"]]
    return dict(
        period=1,
        remaining=0.0,
        score=score,
        possession=0,
        shot_clock=30.0,
        team_fouls=[0, 0],
        phase="live",
        arrow=0,
        timeouts=[3, 3],
        clock_running=False,
        pending_ft=None,
        season=g["season"],
        shot_clock_uncertain=False,
        arrow_uncertain=True,
        bonus_uncertain=False,
        observed_box=box,
        anchor_id=-1,
        snapshot_kind="halftime",
        score_crosschecked=True,
        game_id=g["game_id"],
        day=g["day"],
        pace_prior=g["pace_prior"],
        ppp_prior=g["ppp_prior"],
        team_ids=[g["home_id"], g["away_id"]],
        actual_reg=[
            g["home_points1"] + g["home_points2"],
            g["away_points1"] + g["away_points2"],
        ],
        actual_final=[g["home_score"], g["away_score"]],
        actual_ot=int(g["status_period"] > 2),
        mean_prior=g["mean_prior"],
        cov_prior=g["cov_prior"],
        scope="fresh",
        time_bucket="halftime",
        phase_centered_surprise=0.0,
    )


def main():
    verify_frozen()
    prior = priors()
    states = read(OLD / "states.json")
    used = {s["game_id"] for s in states if s["season"] == 2026}
    selection = OUT / "fresh_selection.json"
    if not selection.exists():
        pool = sorted(
            gid for gid, g in prior.items() if g["season"] == 2026 and gid not in used
        )
        ids = sorted(
            np.random.default_rng(SEED).choice(pool, 500, replace=False).tolist()
        )
        write(
            selection,
            dict(
                created_at_utc=now(),
                seed=SEED,
                excluded_previous_games=len(used),
                pool_games=len(pool),
                selected_games=ids,
                protocol_sha256=sha(HERE / "protocol.json"),
            ),
        )
    ids = set(read(selection)["selected_games"])
    assert not ids & used
    with duckdb.connect() as c:
        q = c.execute(
            "select * from read_parquet(?) where period=1 and elapsed=0",
            [str(ROOT / "data/modeling/efficiency_persistence_v1/windows.parquet")],
        )
        cols = [v[0] for v in q.description]
        windows = {r["game_id"]: r for r in [dict(zip(cols, x)) for x in q.fetchall()]}
    existing = read(LIVE_DATA / "snapshots.json") + read(
        LIVE_DATA / "mid_snapshots.json"
    )
    extra = [
        dict(s, scope="fresh")
        for s in existing
        if s["game_id"] in ids and s["period"] == 2
    ]
    extra += [
        halftime(prior[gid], windows[gid]) for gid in sorted(ids) if gid in windows
    ]
    model = LiveSimulator("frozen")
    audit = Counter()
    for s in extra:
        try:
            model.inputs(s)
        except ValueError as e:
            audit["rejected:" + str(e)] += 1
            continue
        s["state_id"] = 100000 + len(states)
        if s["snapshot_kind"] != "halftime":
            s["time_bucket"] = next(
                str(v) for v in [15, 30, 60, 120, 300, 1200] if s["remaining"] <= v
            )
        s.setdefault("phase_centered_surprise", 0.0)
        states.append(s)
    bygame = defaultdict(list)
    for s in states:
        bygame[s["game_id"]].append(s)
    with duckdb.connect(
        str(ROOT / "data/dataset/v1/dataset.duckdb"), read_only=True
    ) as c:
        reverse = dict(
            c.execute("select game_id,source_home_away_reversed from games").fetchall()
        )
        boxes = defaultdict(dict)
        for gid, side, box in c.execute(
            "select game_id,side,archived_box_statistics from game_teams where box_identity_verified and box_score_matches_schedule"
        ).fetchall():
            boxes[gid][side] = box
    fs = read(ROOT / "data/bulk/manifest.json")["files"]
    for year in [2025, 2026]:
        path = ROOT / next(
            f["path"] for f in fs if f["dataset"] == "ncaa_pbp" and f["season"] == year
        )
        with duckdb.connect(config={"threads": 2}) as c:
            c.read_parquet(str(path)).create_view("src")
            q = "select cast(espn_game_id as varchar) gid,game_play_number,period,clock,home,away,event_team,event_type,event_description,event_result,shot_value,player_1_id from src order by cast(espn_game_id as varchar),game_play_number"
            for gid, rows in stream(c, q):
                if gid not in bygame:
                    continue
                events = [e for group in groups(rows, reverse[gid]) for e in group]
                fouls = [
                    e
                    for e in events
                    if e["kind"] == "Commits Foul"
                    and e["side"] in [0, 1]
                    and e["foul"]["counts"]
                    and e["remaining"] is not None
                ]
                b = boxes.get(gid, {})
                ft = [
                    b.get(side, {}).get("free_throws_attempted")
                    for side in ["home", "away"]
                ]
                fg = [
                    b.get(side, {}).get("field_goals_attempted")
                    for side in ["home", "away"]
                ]
                ft_raw = [
                    sum(e["kind"] == "Free Throw" and e["side"] == i for e in events)
                    for i in [0, 1]
                ]
                fg_raw = [
                    sum(
                        e["kind"]
                        in {
                            "Three Point Jumper",
                            "Two Point Jumper",
                            "Layup",
                            "Dunk",
                            "Hook",
                            "Tip In",
                        }
                        and e["side"] == i
                        for e in events
                    )
                    for i in [0, 1]
                ]
                audit[f"{year}_fta_source_match"] += int(ft == ft_raw)
                audit[f"{year}_fga_source_match"] += int(fg == fg_raw)
                audit[f"{year}_games"] += 1
                for s in bygame[gid]:
                    ob = np.array(s["observed_box"])
                    for key, final, raw, col in [
                        ("fta", ft, ft_raw, 1),
                        ("fga", fg, fg_raw, 0),
                    ]:
                        remain = (
                            np.asarray(final, float) - ob[:, col]
                            if None not in final
                            else None
                        )
                        s["actual_remaining_" + key] = (
                            remain.tolist()
                            if final == raw
                            and remain is not None
                            and np.min(remain) >= 0
                            else None
                        )

                    def future(e):
                        if s["snapshot_kind"] == "halftime":
                            return e["period"] >= 2
                        if e["period"] != s["period"]:
                            return e["period"] > s["period"]
                        if e["remaining"] != s["remaining"]:
                            return e["remaining"] < s["remaining"]
                        return (
                            e["id"] >= s["anchor_id"]
                            if s["snapshot_kind"] == "pending_ft"
                            else e["id"] > s["anchor_id"]
                        )

                    future_fouls = [e for e in fouls if future(e)]
                    s["actual_remaining_fouls"] = [
                        sum(e["side"] == i for e in future_fouls) for i in [0, 1]
                    ]
                    if s["period"] == 1 and s["remaining"] > 0 and gid in windows:
                        w = windows[gid]
                        h = {
                            stat: sum(
                                w[f"{side}_remaining_{stat}"]
                                for side in ["home", "away"]
                            )
                            for stat in ["points", "fta", "fga", "turnovers"]
                        }
                        s["actual_h1_moments"] = [
                            float(h["points"] - sum(s["score"])),
                            float(h["fta"] - ob[:, 1].sum()),
                            float(h["fga"] - ob[:, 0].sum()),
                            float(sum(e["period"] == 1 for e in future_fouls)),
                        ]
    write(DATA / "states.json", states)
    write(
        OUT / "preparation.json",
        dict(
            created_at_utc=now(),
            audit=dict(audit),
            states_by_scope=dict(Counter(s["scope"] for s in states)),
            games_by_scope={
                scope: len({s["game_id"] for s in states if s["scope"] == scope})
                for scope in ["random", "fresh", "tied_late"]
            },
            states_sha256=sha(DATA / "states.json"),
            defaults_changed=False,
        ),
    )
    verify_frozen()
    print("prepared", len(states), dict(audit), flush=True)


if __name__ == "__main__":
    main()
