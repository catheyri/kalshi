"""Recover legal uncertain-clock transitions without changing the causal replay."""
from config import *
from replay import Prefix, groups, stream, FG
from rules import SHOT2, SHOT3, TURNOVER, COMMON, SHOOT2, SHOOT3, OFFENSIVE
from behavior import risk_counts
from numba import njit
from collections import Counter, defaultdict
import duckdb


def terminal(group):
    live = [e for e in group if e["kind"] in FG | {"Turnover", "Commits Foul"}]
    fs = [e for e in live if e["kind"] == "Commits Foul"]
    ts = [e for e in live if e["kind"] == "Turnover"]
    shots = [e for e in live if e["kind"] in FG]
    if len(live) == 2 and len(fs) == len(ts) == 1:
        f, t = fs[0], ts[0]
        if (
            f["foul"]["kind"] == "offensive"
            and not f["foul"]["special"]
            and f["side"] == t["side"]
            and f["player"] == t["player"]
        ):
            return OFFENSIVE, f["side"], 0, 0
    if len(shots) == 1 and not ts:
        s = shots[0]
        if s["value"] not in [2, 3] or s["result"] not in ["made", "missed"]:
            return None
        made = int(s["result"] == "made")
        ao = (
            bool(
                made
                and len(fs) == 1
                and fs[0]["foul"]["kind"] == "shooting"
                and fs[0]["foul"]["attempts"] == 1
                and fs[0]["side"] == 1 - s["side"]
            )
            if s["side"] in [0, 1]
            else False
        )
        if fs and not ao:
            return None
        return SHOT3 if s["value"] == 3 else SHOT2, s["side"], made, int(ao)
    if len(live) != 1:
        return None
    e = live[0]
    if e["kind"] == "Turnover":
        return TURNOVER, e["side"], 0, 0
    if e["kind"] != "Commits Foul" or e["side"] not in [0, 1]:
        return None
    f = e["foul"]
    if f["kind"] == "offensive":
        return OFFENSIVE, e["side"], 0, 0
    if f["kind"] == "common":
        return COMMON, 1 - e["side"], 0, 0
    if f["kind"] == "shooting" and f["attempts"] in [2, 3]:
        return SHOOT2 if f["attempts"] == 2 else SHOOT3, 1 - e["side"], 0, 0
    return None


def recover(prior, group, g):
    t = terminal(group)
    if prior is None or t is None or group[0]["remaining"] is None:
        return []
    action, actor, made, ao = t
    if (
        actor not in [0, 1]
        or actor != prior["possession"]
        or group[0]["period"] != prior["period"]
    ):
        return []
    inbound = prior["phase"] == "inbound" and prior["clock_running"]
    duration = prior["remaining"] - group[0]["remaining"] - (1.5 if inbound else 0)
    clocks = (
        prior.get("shot_clock_options", [20.0, 30.0])
        if prior["shot_clock_uncertain"]
        else [prior["shot_clock"]]
    )
    clocks = sorted(
        set(float(sc) for sc in clocks if 0.3 <= duration <= sc + 1.5 and 0 < sc <= 30)
    )
    if not clocks:
        return []
    return [
        [
            g["season"],
            prior["period"],
            prior["remaining"],
            prior["score"][actor] - prior["score"][1 - actor],
            sc,
            duration,
            action,
            g["ppp_prior"][actor],
            g["pace_prior"],
            made,
            ao,
            int(inbound),
            1 / len(clocks),
        ]
        for sc in clocks
    ]


@njit(cache=True)
def weighted_counts(rows):
    counts = np.zeros((7, 9, 6, 9))
    for i in range(len(rows)):
        counts += risk_counts(rows[i : i + 1, :12]) * rows[i, 12]
    return counts


def hazards(counts):
    pooled = counts.sum(axis=(0, 1))
    overall = pooled.sum(axis=0) + 0.01
    overall /= overall.sum()
    sc = (pooled + 100 * overall) / (pooled.sum(axis=-1, keepdims=True) + 100)
    tc = counts.sum(axis=1)
    tp = (tc + 400 * sc[None, :, :]) / (tc.sum(axis=-1, keepdims=True) + 400)
    return (counts + 120 * tp[:, None, :, :]) / (
        counts.sum(axis=-1, keepdims=True) + 120
    )


def main():
    verify_frozen()
    prior = dict(priors())
    meta = {}
    with duckdb.connect(
        str(ROOT / "data/dataset/v1/dataset.duckdb"), read_only=True
    ) as c:
        for gid, year, rev, hs, away in c.execute(
            "select game_id,season,source_home_away_reversed,home_period_scores,away_period_scores from games where pace_tier in ('strict','estimated') and score_labels_usable and home_conference_id is not null and away_conference_id is not null"
        ).fetchall():
            meta[gid] = (rev, hs, away)
            if year == 2024:
                prior[gid] = dict(season=year, pace_prior=70.0, ppp_prior=[1.05, 1.05])
    fs = read(ROOT / "data/bulk/manifest.json")["files"]
    added, audit = [], Counter()
    for year in [2024, 2025]:
        path = ROOT / next(
            f["path"] for f in fs if f["dataset"] == "ncaa_pbp" and f["season"] == year
        )
        with duckdb.connect(config={"threads": 2, "memory_limit": "2GB"}) as c:
            c.read_parquet(str(path)).create_view("src")
            sql = "select cast(espn_game_id as varchar) gid,game_play_number,period,clock,home,away,event_team,event_type,event_description,event_result,shot_value,player_1_id from src order by cast(espn_game_id as varchar),game_play_number"
            for gid, rows in stream(c, sql):
                if gid not in prior or gid not in meta:
                    continue
                g = prior[gid]
                rev, hs, away = meta[gid]
                p = Prefix(year)
                eps, bad = [], set()
                scores = defaultdict(lambda: [0, 0])
                for group in groups(rows, rev):
                    extra = recover(p.anchor, group, g)
                    for e in group:
                        if e["side"] in [0, 1]:
                            scores[e["period"]][e["side"]] += e["points"]
                        elif e["points"]:
                            bad.add(e["period"])
                        if "wrongbasket" in e["text"].lower():
                            bad.add(e["period"])
                    _, old = p.consume(group)
                    if old is None:
                        eps.extend(extra)
                for period, score in scores.items():
                    if (
                        period > len(hs or [])
                        or period > len(away or [])
                        or score != [hs[period - 1], away[period - 1]]
                    ):
                        bad.add(period)
                kept = [e for e in eps if int(e[1]) not in bad]
                added.extend(kept)
                for e in kept:
                    audit[f"{year}_action_{int(e[6])}_weighted"] += e[12]
                audit[f"{year}_games"] += 1
                if audit[f"{year}_games"] % 1000 == 0:
                    print("extracted", year, audit[f"{year}_games"], flush=True)
    added = np.array(added, float)
    np.savez_compressed(DATA / "added_episodes.npz", episodes=added)
    for tag, years in [("development", [2024]), ("frozen", [2024, 2025])]:
        old = np.load(LIVE_DATA / (tag + ".npz"))
        extra = weighted_counts(added[np.isin(added[:, 0], years)])
        h = hazards(old["risk_counts"] + extra)
        np.testing.assert_allclose(h.sum(axis=-1), 1, atol=1e-12)
        np.savez_compressed(DATA / (tag + ".npz"), hazards=h, added_risk_counts=extra)
    write(
        OUT / "extraction.json",
        dict(
            created_at_utc=now(),
            audit=dict(audit),
            weighted_episodes=float(added[:, 12].sum()),
            rows=len(added),
            source_sha256=sha(HERE / "extract.py"),
            defaults_changed=False,
        ),
    )
    verify_frozen()
    print("extraction complete", dict(audit), flush=True)


if __name__ == "__main__":
    main()
