from settings import *
from replay import Prefix, groups, stream, espn_prefix, FG
from prepare import halftime
from collections import defaultdict, Counter
import duckdb


def attach(s, g, scope, kind, anchor):
    s.update(
        game_id=g["game_id"],
        season=g["season"],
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
        actual_terminal_period=int(g["status_period"]),
        mean_prior=g["mean_prior"],
        cov_prior=g["cov_prior"],
        scope=scope,
        snapshot_kind=kind,
        anchor_id=anchor,
        score_crosschecked=True,
    )
    return s


def main():
    verify_frozen()
    sel = read(OUT / "selection.json")
    prior = priors()
    audit = Counter()
    train = set(sel["training_games"])
    trainot = set(sel["training_ot_games"])
    fresh = set(sel["fresh_2026"])
    holdot = set(sel["fresh_ot_2025"])
    diag = set(sel["diagnostic_2026"])
    wanted = train | trainot | fresh | holdot | diag
    with duckdb.connect(
        str(ROOT / "data/dataset/v1/dataset.duckdb"), read_only=True
    ) as c:
        meta = {
            gid: (rev, hs, ass)
            for gid, rev, hs, ass in c.execute(
                "select game_id,source_home_away_reversed,home_period_scores,away_period_scores from games"
            ).fetchall()
        }
        # Reference tempo is the observed training environment, not synthetic pregame priors.
        refrows = c.execute(
            "select season,count(*),avg(regulation_pace) from games where season in (2024,2025) and pace_tier in ('strict','estimated') and score_labels_usable and home_conference_id is not null and away_conference_id is not null group by season"
        ).fetchall()
        boxes = defaultdict(dict)
        for gid, side, b in c.execute(
            "select game_id,side,archived_box_statistics from game_teams where box_identity_verified and box_score_matches_schedule"
        ).fetchall():
            boxes[gid][side] = b
    refs = {str(y): dict(games=n, mean=p) for y, n, p in refrows}
    write(
        OUT / "pace_reference.json",
        dict(
            development=refs["2024"]["mean"],
            frozen=sum(n * p for _, n, p in refrows) / sum(n for _, n, p in refrows),
            seasons=refs,
            source="Observed regulation possessions per team from eligible training games only",
            old_development=70.0,
            old_frozen=read(LIVE_DATA / "frozen.json")["pace_reference"],
        ),
    )
    with duckdb.connect() as c:
        q = c.execute(
            "select * from read_parquet(?) where period=1 and elapsed=0",
            [str(ROOT / "data/modeling/efficiency_persistence_v1/windows.parquet")],
        )
        cols = [v[0] for v in q.description]
        windows = {
            r["game_id"]: r for r in [dict(zip(cols, row)) for row in q.fetchall()]
        }
    models = {2025: Baseline("development"), 2026: Baseline("frozen")}
    states = []
    files = read(ROOT / "data/bulk/manifest.json")["files"]
    for year in [2025, 2026]:
        paths = {
            ds: ROOT
            / next(
                f["path"] for f in files if f["dataset"] == ds and f["season"] == year
            )
            for ds in ["ncaa_pbp", "espn_pbp"]
        }
        with duckdb.connect(config={"threads": 2}) as c, duckdb.connect(
            config={"threads": 2}
        ) as ce:
            c.read_parquet(str(paths["ncaa_pbp"])).create_view("src")
            ce.read_parquet(str(paths["espn_pbp"])).create_view("src")
            es = iter(
                stream(
                    ce,
                    "select cast(game_id as varchar) gid,period_number,clock_display_value,team_id,scoring_play,score_value,text from src order by cast(game_id as varchar),game_play_number",
                )
            )
            current = next(es, None)
            sql = "select cast(espn_game_id as varchar) gid,game_play_number,period,clock,home,away,event_team,event_type,event_description,event_result,shot_value,player_1_id from src order by cast(espn_game_id as varchar),game_play_number"
            done = 0
            for gid, rows in stream(c, sql):
                if gid not in wanted:
                    continue
                g = prior[gid]
                rev, hs, ass = meta[gid]
                machine = Prefix(year)
                while current and current[0] < gid:
                    current = next(es, None)
                cross = (
                    espn_prefix(current[1], g["home_id"], g["away_id"])
                    if current and current[0] == gid
                    else None
                )
                allgroups = list(groups(rows, rev))
                ev = [e for gr in allgroups for e in gr]
                local = []
                seen = set()
                # Full-period totals are labels only. Never pass them to state construction.
                totals = defaultdict(lambda: np.zeros((2, 7), float))
                for e in ev:
                    if e["side"] not in [0, 1]:
                        continue
                    b = totals[e["period"]][e["side"]]
                    if e["kind"] in FG:
                        b[0] += 1
                    elif e["kind"] == "Free Throw":
                        b[1] += 1
                        b[4] += e["result"] == "made"
                    elif e["kind"] == "Offensive Rebound":
                        b[2] += 1
                    elif e["kind"] == "Turnover":
                        b[3] += 1
                    elif e["kind"] == "Commits Foul" and e["foul"]["counts"]:
                        b[6] += 1
                    b[5] += e["points"]
                rawsum = sum(totals.values(), np.zeros((2, 7)))
                verified = {
                    k: all(
                        boxes[gid].get(side, {}).get(field) == rawsum[i, col]
                        for i, side in enumerate(["home", "away"])
                    )
                    for k, field, col in [
                        ("fga", "field_goals_attempted", 0),
                        ("fta", "free_throws_attempted", 1),
                    ]
                }
                audit[f"{year}_games"] += 1
                for k, v in verified.items():
                    audit[f"{year}_{k}_verified"] += int(v)
                regular_scope = (
                    "train"
                    if gid in train
                    else "fresh"
                    if gid in fresh
                    else "diagnostic"
                )
                if gid in train | fresh | diag and gid in windows:
                    s = halftime(g, windows[gid])
                    s["scope"] = regular_scope
                    s["actual_terminal_period"] = int(g["status_period"])
                    s["checkpoint"] = "halftime"
                    local.append(s)
                targets = []
                if gid in train:
                    targets.append((1, 600, "h1_10min", "train"))
                if gid in fresh:
                    targets += [(1, 600, "h1_10min", "fresh")] + [
                        (2, t, f"p2_{t}", "fresh")
                        for t in [900, 600, 300, 120, 60, 30, 15]
                    ]
                if gid in holdot:
                    ot_scope = "ot_holdout"
                elif gid in trainot:
                    ot_scope = "ot_train"
                elif gid in diag:
                    ot_scope = "ot_diagnostic"
                elif gid in fresh:
                    ot_scope = "fresh"
                else:
                    ot_scope = None
                if ot_scope and g["status_period"] > 2:
                    targets += [
                        (3, t, f"ot1_{t}", ot_scope) for t in [240, 120, 60, 30, 15]
                    ]
                for group in allgroups:
                    # A clock tick can advance an already-known live possession
                    # without waiting for a future action. The next group only
                    # schedules the tick; its action/actor/outcome is not read.
                    for p, t, key, scope in targets:
                        nr = group[0]["remaining"]
                        if (
                            key in seen
                            or machine.period != p
                            or group[0]["period"] != p
                            or nr is None
                            or not nr < t < machine.remaining
                        ):
                            continue
                        s = machine.state()
                        if (
                            not s
                            or s["phase"] != "live"
                            or s["shot_clock_uncertain"]
                            or s["bonus_uncertain"]
                            or cross is None
                        ):
                            continue
                        sc = s["shot_clock"] - (s["remaining"] - t)
                        if not 0 < sc <= 30 or cross(p, t, True) != s["score"]:
                            continue
                        s.update(
                            remaining=float(t), shot_clock=sc, shot_clock_options=[sc]
                        )
                        s = attach(s, g, scope, "fixed_clock_live", last_id)
                        s["checkpoint"] = key
                        s["target_remaining"] = t
                        try:
                            models[year].inputs(features(s))
                        except ValueError:
                            continue
                        local.append(s)
                        seen.add(key)
                    machine.consume(group)
                    last_id = group[-1]["id"]
                    for p, t, key, scope in targets:
                        if (
                            key in seen
                            or machine.period != p
                            or not 0 <= t - machine.remaining <= min(20, t / 2)
                        ):
                            continue
                        s = machine.state()
                        if (
                            not s
                            or s["phase"] not in ["live", "inbound"]
                            or s["bonus_uncertain"]
                            or cross is None
                        ):
                            continue
                        if cross(p, s["remaining"], True) != s["score"]:
                            continue
                        s = attach(s, g, scope, "fixed_clock", group[-1]["id"])
                        s["checkpoint"] = key
                        s["target_remaining"] = t
                        try:
                            models[year].inputs(features(s))
                        except ValueError:
                            continue
                        local.append(s)
                        seen.add(key)
                fouls = [
                    e
                    for e in ev
                    if e["kind"] == "Commits Foul"
                    and e["side"] in [0, 1]
                    and e["foul"]["counts"]
                    and e["remaining"] is not None
                ]
                for s in local:
                    try:
                        models[year].inputs(features(s))
                    except ValueError as e:
                        audit["invalid:" + str(e)] += 1
                        continue
                    obs = np.array(s["observed_box"], float)
                    p = s["period"]
                    reg = sum(
                        [b for period, b in totals.items() if period <= 2],
                        np.zeros((2, 7)),
                    )
                    end = sum(
                        [b for period, b in totals.items() if period <= p],
                        np.zeros((2, 7)),
                    )
                    # Require period scoring to agree before using period-level statistic labels.
                    validreg = all(
                        i <= len(hs or [])
                        and i <= len(ass or [])
                        and totals[i][:, 5].tolist() == [hs[i - 1], ass[i - 1]]
                        for i in [1, 2]
                    )
                    s["actual_stats_final"] = (rawsum[:, :6] - obs).sum(axis=0).tolist()
                    if s["actual_stats_final"][5] != sum(s["actual_final"]) - sum(
                        s["score"]
                    ):
                        audit["primitive_final_scoring_mismatch_states"] += 1
                    # Official scoreboard totals are the independent scoring
                    # labels even when one raw shot lacks its point value.
                    s["actual_stats_final"][5] = sum(s["actual_final"]) - sum(
                        s["score"]
                    )
                    s["actual_stats_reg"] = (
                        (reg[:, :6] - obs).sum(axis=0).tolist()
                        if p <= 2 and validreg
                        else None
                    )
                    s["actual_stats_period"] = (end[:, :6] - obs).sum(axis=0).tolist()
                    if p <= len(hs or []) and p <= len(ass or []):
                        s["actual_stats_period"][5] = (
                            sum(hs[:p]) + sum(ass[:p]) - sum(s["score"])
                        )
                    else:
                        s["actual_stats_period"] = None

                    def future(e):
                        if s["checkpoint"] == "halftime":
                            return e["period"] >= 2
                        return (
                            e["period"] > p
                            or e["period"] == p
                            and (
                                e["remaining"] < s["remaining"]
                                or e["remaining"] == s["remaining"]
                                and e["id"] > s["anchor_id"]
                            )
                        )

                    fs = [e for e in fouls if future(e)]
                    s["actual_fouls_final"] = len(fs)
                    s["actual_fouls_reg"] = sum(e["period"] <= 2 for e in fs)
                    s["actual_fouls_period"] = sum(e["period"] <= p for e in fs)
                    if not all(verified.values()):
                        s["actual_stats_final"] = None
                        s["actual_stats_reg"] = None
                        s["actual_stats_period"] = None
                    s["actual_additional_ot"] = int(g["status_period"] > max(2, p))
                    s["sample_weight"] = (
                        sel["sampling_weights"].get(gid, 1.0)
                        if s["scope"] == "fresh"
                        else 1.0
                    )
                    s["diagnostic_overlap"] = gid in sel["diagnostic_overlap"]
                    s["state_id"] = len(states)
                    states.append(s)
                done += 1
                if done % 500 == 0:
                    print("prepared", year, done, flush=True)
    write(DATA / "states.json", states)
    write(
        OUT / "preparation.json",
        dict(
            created_at_utc=now(),
            audit=dict(audit),
            states_by_scope=dict(Counter(s["scope"] for s in states)),
            games_by_scope={
                k: len({s["game_id"] for s in states if s["scope"] == k})
                for k in sorted({s["scope"] for s in states})
            },
            states_sha256=sha(DATA / "states.json"),
            defaults_changed=False,
        ),
    )
    verify_frozen()
    print("prepared states", len(states), dict(audit), flush=True)


if __name__ == "__main__":
    main()
