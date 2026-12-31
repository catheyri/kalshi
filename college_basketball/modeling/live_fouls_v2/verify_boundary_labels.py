from config import *
from replay import normalized
import duckdb
from collections import defaultdict


def main():
    states = [s for s in read(DATA / "states.json") if s["time_bucket"] == "halftime"]
    ids = {s["game_id"] for s in states}
    with duckdb.connect(
        str(ROOT / "data/dataset/v1/dataset.duckdb"), read_only=True
    ) as c:
        reverse = dict(
            c.execute("select game_id,source_home_away_reversed from games").fetchall()
        )
    fs = read(ROOT / "data/bulk/manifest.json")["files"]
    expected = defaultdict(lambda: [0, 0])
    buzzer = set()
    for year in [2025, 2026]:
        path = ROOT / next(
            f["path"] for f in fs if f["dataset"] == "ncaa_pbp" and f["season"] == year
        )
        with duckdb.connect(config={"threads": 2}) as c:
            q = c.execute(
                "select cast(espn_game_id as varchar) gid,game_play_number,period,clock,home,away,event_team,event_type,event_description,event_result,shot_value,player_1_id from read_parquet(?) where event_type='Commits Foul'",
                [str(path)],
            )
            cols = [r[0] for r in q.description]
            for row in q.fetchall():
                raw = dict(zip(cols, row))
                gid = raw["gid"]
                if gid not in ids:
                    continue
                e = normalized(raw, reverse[gid])
                if (
                    e["side"] not in [0, 1]
                    or not e["foul"]["counts"]
                    or e["remaining"] is None
                ):
                    continue
                if e["period"] >= 2:
                    expected[gid][e["side"]] += 1
                elif e["remaining"] == 0:
                    buzzer.add(gid)
    for s in states:
        assert s["actual_remaining_fouls"] == expected[s["game_id"]], s["game_id"]
    result = dict(
        created_at_utc=now(),
        halftime_states_checked=len(states),
        first_half_buzzer_foul_games=len(buzzer),
        all_future_fouls_exclude_first_half=True,
        states_sha256=sha(DATA / "states.json"),
        defaults_changed=False,
    )
    write(OUT / "boundary_verification.json", result)
    verify_frozen()
    print("PASS", result, flush=True)


if __name__ == "__main__":
    main()
