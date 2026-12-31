"""Fixed tempo-reference validation; all prior research remains immutable."""
from pathlib import Path
import sys
import json
import re

HERE = Path(__file__).resolve().parent
V3 = HERE.parent / "live_volume_ot_v3"
sys.path.insert(0, str(V3))
from settings import (
    ROOT,
    V2,
    LIVE_DATA,
    read,
    write,
    sha,
    now,
    np,
    Baseline,
    features,
    priors as archived_priors,
    verify_frozen as verify_v3,
)
from volume_model import VolumeSimulator

DATA = ROOT / "data/modeling/tempo_reference_v1"
OUT = HERE / "results"
SEED = 20270108


def verify_frozen():
    verify_v3()
    for path, digest in read(V3 / "results/artifact_manifest.json")["files"].items():
        assert sha(ROOT / path) == digest, path


def periods(raw, count, total):
    values = [
        float(v) for v in re.findall(r"['\"]value['\"]\s*:\s*([0-9.]+)", str(raw))
    ]
    if (
        len(values) != count
        or sum(values) != total
        or any(not v.is_integer() for v in values)
    ):
        return None
    return list(map(int, values))


def priors():
    p = {gid: g for gid, g in archived_priors().items() if g["season"] == 2026}
    folder = ROOT / "data/modeling/efficiency_bias_v1"
    games = {g["game_id"]: g for g in read(folder / "games.json")}
    schedule = {str(g["game_id"]): g for g in read(folder / "schedule.json")}
    with np.load(folder / "fresh_predictions.npz") as z:
        for i, gid in enumerate(z["game_ids"]):
            gid = str(gid)
            g = games[gid]
            s = schedule[gid]
            n = int(s["status_period"])
            hs = periods(s["home_linescores"], n, int(s["home_score"]))
            aw = periods(s["away_linescores"], n, int(s["away_score"]))
            if (
                not hs
                or not aw
                or g["tier"] not in ["strict", "estimated"]
                or not g["eligible"]
                or not g["in_scope"]
            ):
                continue
            # Fixed, previously archived daily forecasts; never use current-game boxes.
            pace = float(z["pace"][i])
            ppp = z["old_ppp"][i]
            p[gid] = {
                **g,
                "status_period": n,
                "home_score": int(s["home_score"]),
                "away_score": int(s["away_score"]),
                "home_points1": hs[0],
                "home_points2": hs[1],
                "away_points1": aw[0],
                "away_points2": aw[1],
                "home_period_scores": hs,
                "away_period_scores": aw,
                "pace_prior": pace,
                "ppp_prior": ppp.tolist(),
                "mean_prior": (pace * ppp).tolist(),
                "cov_prior": None,
                "prior_provenance": "Archived 2027 pace v0 and efficiency v0, two-UTC-day lag; held identical in both live models",
            }
    return p


def extra_metadata():
    import duckdb

    p = priors()
    meta = {
        gid: (
            g["source_home_away_reversed"],
            g["home_period_scores"],
            g["away_period_scores"],
        )
        for gid, g in p.items()
        if g["season"] == 2027
    }
    source = next(
        f
        for f in read(ROOT / "modeling/efficiency/bias_v1/results/protocol.json")[
            "sources"
        ]
        if f["dataset"] == "espn_team_box"
    )
    boxes = {gid: {} for gid in meta}
    with duckdb.connect() as c:
        rows = c.execute(
            "select cast(game_id as varchar),cast(team_id as varchar),cast(opponent_team_id as varchar),team_score,opponent_team_score,field_goals_attempted,free_throws_attempted from read_parquet(?)",
            [str(ROOT / source["path"])],
        ).fetchall()
    for gid, tid, opp, score, oppscore, fga, fta in rows:
        if gid not in meta:
            continue
        g = p[gid]
        side = (
            "home" if tid == g["home_id"] else "away" if tid == g["away_id"] else None
        )
        if side is None:
            continue
        other = "away" if side == "home" else "home"
        if (
            opp != g[other + "_id"]
            or score != g[side + "_score"]
            or oppscore != g[other + "_score"]
        ):
            continue
        boxes[gid][side] = {"field_goals_attempted": fga, "free_throws_attempted": fta}
    return meta, boxes
