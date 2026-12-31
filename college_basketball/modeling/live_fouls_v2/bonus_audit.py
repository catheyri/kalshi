"""Retrospective labels only: attribute FT attempts to a unique same-clock foul."""
from config import *
from replay import groups, stream
from collections import Counter
import duckdb


def main():
    states = read(DATA / "states.json")
    ids = {s["game_id"] for s in states}
    with duckdb.connect(
        str(ROOT / "data/dataset/v1/dataset.duckdb"), read_only=True
    ) as c:
        reverse = dict(
            c.execute("select game_id,source_home_away_reversed from games").fetchall()
        )
    files = read(ROOT / "data/bulk/manifest.json")["files"]
    labels = {}
    for year in [2025, 2026]:
        path = ROOT / next(
            f["path"]
            for f in files
            if f["dataset"] == "ncaa_pbp" and f["season"] == year
        )
        with duckdb.connect(config={"threads": 2}) as c:
            c.read_parquet(str(path)).create_view("src")
            q = "select cast(espn_game_id as varchar) gid,game_play_number,period,clock,home,away,event_team,event_type,event_description,event_result,shot_value,player_1_id from src order by cast(espn_game_id as varchar),game_play_number"
            for gid, rows in stream(c, q):
                if gid not in ids:
                    continue
                counts, period = [0, 0], 0
                first, second = Counter(), Counter()
                entries = Counter()
                for group in groups(rows, reverse[gid]):
                    p = group[0]["period"]
                    if p != period and p <= 2:
                        counts = [0, 0]
                    period = p
                    fs = [e for e in group if e["kind"] == "Commits Foul"]
                    for e in fs:
                        if e["side"] in [0, 1] and e["foul"]["counts"]:
                            counts[e["side"]] += 1
                            if p >= 2 and counts[e["side"]] in [7, 10]:
                                entries[str(counts[e["side"]])] += 1
                    category = "unknown"
                    if len(fs) == 1 and fs[0]["side"] in [0, 1]:
                        f, side = fs[0]["foul"], fs[0]["side"]
                        if f["special"]:
                            category = "special"
                        elif f["kind"] == "shooting":
                            category = (
                                "and_one"
                                if f["attempts"] == 1
                                else "shooting"
                                if f["attempts"] in [2, 3]
                                else "unknown"
                            )
                        elif f["kind"] == "common" and counts[side] >= 7:
                            category = "bonus"
                    target = first if p == 1 else second
                    for e in group:
                        if e["kind"] == "Free Throw":
                            cat = category
                            if len(fs) == 1 and e["side"] == fs[0]["side"]:
                                cat = "unknown"
                            target[cat] += 1
                labels[gid] = dict(
                    season=year,
                    first_half=dict(first),
                    after_halftime=dict(second),
                    after_halftime_bonus_entries=dict(entries),
                )
    write(DATA / "bonus_labels.json", labels)
    write(
        OUT / "bonus_label_audit.json",
        dict(
            created_at_utc=now(),
            games=len(labels),
            source_sha256=sha(HERE / "bonus_audit.py"),
            interpretation="Validation labels only. Unique same-clock foul; unresolved/compound trips remain unknown, never used as features. First-half counts reset and second-half counts carry through overtime.",
            defaults_changed=False,
        ),
    )
    print("bonus labels", len(labels), flush=True)


if __name__ == "__main__":
    main()
