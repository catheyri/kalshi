"""Known live-ball prefixes advanced to observed clocks, including low shot clocks."""
from common import *
from replay import Prefix, groups, stream, espn_prefix
from collections import Counter
import duckdb


def main():
    base = read(DATA / "snapshots.json")
    prior = priors()
    fs = read(ROOT / "data/bulk/manifest.json")["files"]
    output = []
    audit = Counter()
    meta = duckdb.connect(str(ROOT / "data/dataset/v1/dataset.duckdb"), read_only=True)
    reverse = dict(
        meta.execute("select game_id,source_home_away_reversed from games").fetchall()
    )
    meta.close()
    for season, n in [(2025, 600), (2026, 1200)]:
        ids = sorted({s["game_id"] for s in base if s["season"] == season})
        chosen = set(
            np.random.default_rng(20261231).choice(ids, min(n, len(ids)), replace=False)
        )
        cn = duckdb.connect(config={"threads": 2})
        ce = duckdb.connect(config={"threads": 2})
        for c, ds in [(cn, "ncaa_pbp"), (ce, "espn_pbp")]:
            path = ROOT / next(
                f["path"] for f in fs if f["dataset"] == ds and f["season"] == season
            )
            c.read_parquet(str(path)).create_view("src")
            c.execute("create table wanted (gid varchar)")
            c.executemany("insert into wanted values (?)", [(x,) for x in chosen])
        es = iter(
            stream(
                ce,
                "select cast(game_id as varchar) gid,period_number,clock_display_value,team_id,scoring_play,score_value,text from src where cast(game_id as varchar) in (select gid from wanted) order by cast(game_id as varchar),game_play_number",
            )
        )
        cur = next(es, None)
        sql = "select cast(espn_game_id as varchar) gid,game_play_number,period,clock,home,away,event_team,event_type,event_description,event_result,shot_value,player_1_id from src where cast(espn_game_id as varchar) in (select gid from wanted) order by cast(espn_game_id as varchar),game_play_number"
        for gid, rows in stream(cn, sql):
            while cur and cur[0] < gid:
                cur = next(es, None)
            if not cur or cur[0] != gid:
                continue
            g = prior[gid]
            cross = espn_prefix(cur[1], g["home_id"], g["away_id"])
            if cross is None:
                continue
            p = Prefix(season)
            pool = []
            seen = set()
            last_id = -1
            for group in groups(rows, reverse[gid]):
                nr = group[0]["remaining"]
                np_ = group[0]["period"]
                for target in [120, 60, 30, 15, 5]:
                    if (
                        target in seen
                        or np_ != 2
                        or p.period != 2
                        or nr is None
                        or not nr < target < p.remaining
                    ):
                        continue
                    seen.add(target)
                    audit[f"{season}_clock_opportunities"] += 1
                    s = p.state()
                    if not s or s["phase"] != "live" or s["shot_clock_uncertain"]:
                        continue
                    sc = s["shot_clock"] - (s["remaining"] - target)
                    if not 0 < sc <= 30:
                        continue
                    if cross(2, target, True) != s["score"]:
                        continue
                    s.update(
                        remaining=target,
                        shot_clock=sc,
                        shot_clock_options=[sc],
                        snapshot_kind="mid_possession",
                        anchor_id=last_id,
                        game_id=gid,
                        season=season,
                        day=g["day"],
                        pace_prior=g["pace_prior"],
                        ppp_prior=g["ppp_prior"],
                        team_ids=[g["home_id"], g["away_id"]],
                        actual_reg=g["points"],
                        actual_final=[g["home_score"], g["away_score"]],
                        actual_ot=int(g["status_period"] > 2),
                        mean_prior=g["mean_prior"],
                        cov_prior=g["cov_prior"],
                        score_crosschecked=True,
                    )
                    pool.append(s)
                p.consume(group)
                last_id = group[-1]["id"]
            # One selected known partial possession per game; deliberately report
            # short-shot-clock cases separately instead of hiding their sparsity.
            low = [s for s in pool if s["shot_clock"] <= 10]
            selected = low or pool
            if selected:
                s = selected[
                    int(
                        np.random.default_rng(int(gid) ^ 20261231).integers(
                            len(selected)
                        )
                    )
                ]
                output.append(s)
                audit[f"{season}_states"] += 1
                audit[f"{season}_shot_clock_le_10"] += int(s["shot_clock"] <= 10)
        cn.close()
        ce.close()
    write(DATA / "mid_snapshots.json", output)
    write(
        RESULTS / "midstate_audit.json",
        dict(
            created_at_utc=now(),
            counts=dict(audit),
            sha256=sha(DATA / "mid_snapshots.json"),
            method="Advance only an already observed live-ball state. No future action or outcome sets possession or shot clock; next event only schedules the replay clock tick. Score cross-check at the target clock.",
        ),
    )
    print(dict(audit), flush=True)


if __name__ == "__main__":
    main()
