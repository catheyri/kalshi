"""Cross-source score/clock windows; no use of provider win probs or intent labels.

These certify aggregate scoring/event windows, not possession ownership/duration.
An ambiguous window is withheld locally; other matching windows remain usable.
"""
from support import *
from collections import defaultdict, Counter
import re
import duckdb

GRID = sorted(set([0, 300, 600, 900] + list(range(960, 1201, 15))))
FG = {"Three Point Jumper", "Two Point Jumper", "Layup", "Dunk", "Hook", "Tip In"}
STAT_NAMES = ["points", "fga", "three_pa", "fta", "ftm", "oreb", "turnovers", "fouls"]


def clock(value):
    try:
        m, s = str(value).split(":")
        x = 60 * int(m) + float(s)
        return x if 0 <= float(s) < 60 and 0 <= x <= 1200 else None
    except (ValueError, TypeError):
        return None


def ncaa_events(rows, reverse):
    output = []
    seen = set()
    bad = []
    for r in rows:
        eid = r["game_play_number"]
        if eid in seen:
            bad.append(("duplicate_ncaa_id", r["period"]))
            continue
        seen.add(eid)
        period = r["period"]
        remaining = clock(r["clock"])
        if period not in [1, 2]:
            continue
        if remaining is None:
            bad.append(("invalid_ncaa_clock", period))
            continue
        teams = [r["home"], r["away"]]
        if reverse:
            teams.reverse()
        text = (r["event_description"] or "").lower()
        kind = r["event_type"]
        result = r["event_result"]
        value = r["shot_value"]
        actor = r["event_team"]
        side = teams.index(actor) if actor in teams else None
        v = np.zeros((2, len(STAT_NAMES)), dtype=int)
        scoring = (
            kind in FG | {"Free Throw"} and result == "made" and value in [1, 2, 3]
        )
        if side is None and (
            scoring
            or kind
            in FG | {"Free Throw", "Turnover", "Commits Foul", "Offensive Rebound"}
        ):
            bad.append(("unknown_ncaa_actor", period))
            continue
        if side is not None:
            if "wrongbasket" in text:
                bad.append(("own_basket_requires_review", period))
                continue
            v[side, 0] = int(value) if scoring else 0
            v[side, 1] = int(kind in FG)
            v[side, 2] = int(kind in FG and value == 3)
            v[side, 3] = int(kind == "Free Throw")
            v[side, 4] = int(kind == "Free Throw" and result == "made")
            v[side, 5] = int(kind == "Offensive Rebound")
            v[side, 6] = int(kind == "Turnover")
            v[side, 7] = int(kind == "Commits Foul")
        output.append((period, 1200 - remaining, v, eid))
    return output, bad


def espn_events(rows, home, away):
    output = []
    seen = set()
    bad = []
    for r in rows:
        eid = r["id"]
        if eid in seen:
            bad.append(("duplicate_espn_id", r["period_number"]))
            continue
        seen.add(eid)
        period = r["period_number"]
        remaining = clock(r["clock_display_value"])
        if period not in [1, 2]:
            continue
        if remaining is None:
            bad.append(("invalid_espn_clock", period))
            continue
        v = np.zeros((2, 1), dtype=int)
        # Raw source event scoring fact; never its rebuilt running-score field.
        if r["scoring_play"]:
            value = r["score_value"]
            text = (r.get("text") or "").lower()
            # Some older native ESPN scoring rows have score_value=0 while the
            # literal event text explicitly states a made two/three/free throw.
            # Resolve only those facts; never infer an absent description.
            if value == 0 and "made" in text and "missed" not in text:
                if "free throw" in text:
                    value = 1
                elif re.search(r"(three[ -]point|3[ -]point)", text):
                    value = 3
                elif any(
                    k in text
                    for k in [
                        "jumper",
                        "jump shot",
                        "layup",
                        "hook shot",
                        "dunk",
                        "tip shot",
                        "tip-in",
                    ]
                ):
                    value = 2
            if r["team_id"] not in [home, away] or value not in [1, 2, 3]:
                bad.append(("invalid_espn_scoring_actor", period))
                continue
            v[[home, away].index(r["team_id"]), 0] = value
        output.append((period, 1200 - remaining, v, eid))
    return output, bad


def cum(events, period, elapsed, size):
    # All events sharing a clock are atomic. At 20:00 start, do not consume a
    # pre-tip technical sequence as if already observed; that checkpoint is omitted
    # when the sources have events scoring at the period-start clock.
    selected = [v for p, t, v, eid in events if p == period and t <= elapsed]
    return np.sum(selected, axis=0) if selected else np.zeros((2, size), dtype=int)


def stream(c, sql):
    q = c.execute(sql)
    names = [x[0] for x in q.description]
    previous = None
    group = []
    while True:
        batch = q.fetchmany(20000)
        if not batch:
            break
        for values in batch:
            r = dict(zip(names, values))
            gid = str(r.pop("gid"))
            if previous is not None and gid != previous:
                yield previous, group
                group = []
            previous = gid
            group.append(r)
    if previous is not None:
        yield previous, group


def main():
    files = read(ROOT / "data/bulk/manifest.json")["files"]
    meta = duckdb.connect(str(ROOT / "data/dataset/v1/dataset.duckdb"), read_only=True)
    q = meta.execute(
        "select game_id,season,home_team_id,away_team_id,home_period_scores,away_period_scores,source_home_away_reversed,pace_tier,start_time_utc from games where home_conference_id is not null and away_conference_id is not null"
    )
    names = [x[0] for x in q.description]
    games = {r[0]: dict(zip(names, r)) for r in q.fetchall()}
    meta.close()
    data = []
    audit = Counter()
    examples = []
    for season in [2024, 2025, 2026]:
        cn = duckdb.connect(config={"threads": 2, "memory_limit": "2GB"})
        ce = duckdb.connect(config={"threads": 2, "memory_limit": "2GB"})
        for name, c in [("ncaa_pbp", cn), ("espn_pbp", ce)]:
            path = ROOT / next(
                f["path"]
                for f in files
                if f["dataset"] == name and f["season"] == season
            )
            c.read_parquet(str(path)).create_view("source")
        ns = stream(
            cn,
            "select cast(espn_game_id as varchar) gid,game_play_number,period,clock,home,away,event_team,event_type,event_description,event_result,shot_value from source order by cast(espn_game_id as varchar),game_play_number",
        )
        es = iter(
            stream(
                ce,
                "select cast(game_id as varchar) gid,id,period_number,clock_display_value,team_id,scoring_play,score_value,text from source order by cast(game_id as varchar),game_play_number",
            )
        )
        current = next(es, None)
        done = 0
        for gid, nrows in ns:
            g = games.get(gid)
            if not g:
                continue
            audit["in_scope_ncaa_games"] += 1
            while current and current[0] < gid:
                current = next(es, None)
            if current is None or current[0] != gid:
                audit["missing_espn_game"] += 1
                continue
            n, bn = ncaa_events(nrows, g["source_home_away_reversed"])
            e, be = espn_events(
                current[1], int(g["home_team_id"]), int(g["away_team_id"])
            )
            # Preserve the other half if an unlocatable scoring event invalidates
            # one period. Boundary disagreement remains window-local.
            audit.update(set(code for code, period in bn + be))
            bad_periods = {period for code, period in bn + be}
            hn, an = g["home_period_scores"], g["away_period_scores"]
            if not hn or not an or len(hn) < 2 or len(an) < 2:
                audit["missing_period_scores"] += 1
                continue
            final = np.array([sum(hn[:2]), sum(an[:2])])
            past = np.zeros(2, dtype=int)
            kept = 0
            for period in [1, 2]:
                expected = np.array([hn[period - 1], an[period - 1]])
                if period in bad_periods:
                    audit["invalid_primitive_period"] += 1
                    past += expected
                    continue
                endn = cum(n, period, 1200, 8)
                ende = cum(e, period, 1200, 1)
                if not (
                    np.array_equal(endn[:, 0], expected)
                    and np.array_equal(ende[:, 0], expected)
                ):
                    audit["period_score_failure"] += 1
                    past += expected
                    continue
                values = {t: cum(n, period, t, 8) for t in GRID}
                agree = {
                    t: np.array_equal(values[t][:, 0], cum(e, period, t, 1)[:, 0])
                    for t in GRID
                }
                for j, t in enumerate(GRID[:-1]):
                    end = GRID[j + 1]
                    audit["candidate_windows"] += 1
                    if not agree[t] or not agree[end]:
                        audit["boundary_score_disagreement"] += 1
                        continue
                    if t == 0 and np.any(values[t]):
                        audit["events_at_start_clock"] += 1
                        continue
                    startscore = past + values[t][:, 0]
                    endstats = values[end] - values[t]
                    remaining_stats = endn - values[t]
                    # For first half, add the second half only when its source totals
                    # reconcile; late-state analysis/simulation focuses on period 2.
                    r = {
                        "game_id": gid,
                        "season": season,
                        "period": period,
                        "elapsed": t,
                        "remaining": 1200 - t,
                        "window_seconds": end - t,
                        "home_score": int(startscore[0]),
                        "away_score": int(startscore[1]),
                        "home_final_reg": int(final[0]),
                        "away_final_reg": int(final[1]),
                        "tier": g["pace_tier"],
                        "score_clock_window_crosschecked": True,
                    }
                    for side, s in enumerate(["home", "away"]):
                        for k, name in enumerate(STAT_NAMES):
                            r[s + "_observed_" + name] = int(values[t][side, k])
                            r[s + "_next_" + name] = int(endstats[side, k])
                            r[s + "_remaining_" + name] = int(remaining_stats[side, k])
                    data.append(r)
                    kept += 1
                past += expected
            audit["games_with_windows"] += int(kept > 0)
            audit["windows_kept"] += kept
            if kept and len(examples) < 12:
                examples.append({"game_id": gid, "season": season, "windows": kept})
            done += 1
            if done % 1000 == 0:
                print(season, done, "games", len(data), "windows", flush=True)
        cn.close()
        ce.close()
    write(DATA / "windows.json", data)
    report = {
        "created_at_utc": now(),
        "full_in_scope_games": len(games),
        "audit": dict(audit),
        "window_coverage": audit["windows_kept"] / audit["candidate_windows"],
        "examples": examples,
        "certificate": "Independent NCAA/ESPN event-score sums agree with schedule period scores and both window boundaries. Same-clock group treated atomically; no ownership, duration, bonus-state or live availability certificate. Fouls are observed foul events, not inferred intentional intent.",
        "source_manifest_sha256": sha(ROOT / "data/bulk/manifest.json"),
        "windows_sha256": sha(DATA / "windows.json"),
        "default_changed": False,
    }
    write(RESULTS / "window_audit.json", report)
    print(report, flush=True)


if __name__ == "__main__":
    main()
