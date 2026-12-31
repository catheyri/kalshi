"""Extend the frozen richer-pace feature recipe; reuse archived as-of PPP fits."""
import os

for k in ["OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"]:
    os.environ[k] = "1"
from context import *
import sys, re
from collections import defaultdict, Counter

sys.path.insert(0, str(HERE.parent / "research_cycle_v1"))
import common as cycle
from features_asof import make_features, validated_shares
from pace import ridge_solve
import duckdb


def period_scores(g, side):
    v = [
        float(x)
        for x in re.findall(
            r"['\"]value['\"]\s*:\s*([0-9.]+)", str(g[side + "_linescores"])
        )
    ]
    if len(v) != int(g["status_period"]) or sum(v) != g[side + "_score"]:
        return [None, None]
    return v[:2]


def calendar(features):
    fixtures = defaultdict(list)
    met = Counter()
    for day in sorted({g["day"] for g in features}):
        today = [g for g in features if g["day"] == day]
        for g in today:
            pair = (g["season"], tuple(sorted([g["home_id"], g["away_id"]])))
            rests = []
            for side in ["home", "away"]:
                h = fixtures[(g["season"], g[side + "_id"])]
                earlier = [d for d in h if d < day]
                rests.append(min(day - max(earlier), 7) if earlier else 7)
            g.update(
                repeat_opponent=float(met[pair] > 0),
                short_rest=sum(r <= 2 for r in rests) / 2,
                rest_sum=(sum(rests) - 8) / 6,
                jan_hinge=max(0, g["season_progress"] - 0.5),
                march_hinge=max(0, g["season_progress"] - 1.0),
            )
        for g in today:
            for side in ["home", "away"]:
                fixtures[(g["season"], g[side + "_id"])].append(day)
            met[(g["season"], tuple(sorted([g["home_id"], g["away_id"]])))] += 1


def strength(games):
    teams = sorted({g[s + "_id"] for g in games for s in ["home", "away"]})
    index = {t: i for i, t in enumerate(teams)}
    prior = np.zeros(len(teams))
    audit = {}
    maximum_error = 0.0
    for season in [2024, 2025, 2026, 2027]:
        sg = [g for g in games if g["season"] == season]
        gram = np.zeros((len(teams), len(teams)))
        rhs = np.zeros(len(teams))
        byday = defaultdict(list)
        for g in sg:
            byday[g["day"]].append(g)
        ds = sorted(byday)
        available = 0
        latest = None
        for day in ds:
            while available < len(ds) and ds[available] <= day - 2:
                for g in byday[ds[available]]:
                    pts = [
                        g[s + "_points" + str(h)]
                        for s in ["home", "away"]
                        for h in [1, 2]
                    ]
                    if any(x is None for x in pts):
                        continue
                    i, j = index[g["home_id"]], index[g["away_id"]]
                    margin = pts[0] + pts[1] - pts[2] - pts[3] - 3 * (1 - g["neutral"])
                    gram[i, i] += 1
                    gram[j, j] += 1
                    gram[i, j] -= 1
                    gram[j, i] -= 1
                    rhs[i] += margin
                    rhs[j] -= margin
                    latest = ds[available]
                available += 1
            coef = ridge_solve(gram, rhs, prior, np.full(len(teams), 10.0))
            assert latest is None or latest <= day - 2
            for g in byday[day]:
                value = abs(coef[index[g["home_id"]]] - coef[index[g["away_id"]]]) / 10
                if season <= 2026:
                    maximum_error = max(
                        maximum_error, abs(value - g["adjusted_mismatch"])
                    )
                else:
                    g.update(
                        adjusted_mismatch=float(value),
                        latest_strength_source_day=latest,
                    )
        prior = 0.5 * coef
        audit[str(season)] = dict(games=len(sg), last_assimilated_day=latest)
    assert maximum_error < 1e-10, maximum_error
    return dict(seasons=audit, historical_feature_max_error=maximum_error)


def main():
    if (DATA / "priors.json").exists():
        raise RuntimeError("Refuse to overwrite priors")
    protocol = read(HERE / "protocol.json")
    for p, h in protocol["files"].items():
        assert sha(ROOT / p) == h, p
    source = ROOT / "data/modeling/efficiency_bias_v1"
    original = read(ROOT / "modeling/efficiency/bias_v1/results/protocol.json")
    for f in original["sources"] + [original["player_source"]]:
        assert sha(ROOT / f["path"]) == f["sha256"], f["path"]
    assert (
        sha(source / "fresh_predictions.npz")
        == read(ROOT / "modeling/efficiency/bias_v1/results/fresh_comparison.json")[
            "prediction_sha256"
        ]
    )
    labels = read(source / "pace_labels.json")
    player = original["player_source"]
    grouped = defaultdict(list)
    with duckdb.connect() as c:
        for gid, tid, aid, minutes, dnp in c.execute(
            "select cast(game_id as varchar),team_id,athlete_id,minutes,did_not_play from read_parquet(?)",
            [str(ROOT / player["path"])],
        ).fetchall():
            grouped[(gid, tid)].append(
                dict(athlete_id=aid, minutes=minutes, did_not_play=dnp)
            )
    shares = {}
    issues = Counter()
    for g in labels:
        for side in ["home", "away"]:
            key = (g["game_id"], g[side + "_id"])
            rows = grouped.get(key, [])
            if not rows:
                issues["missing_player_box"] += 1
                continue
            v, reason = validated_shares(
                rows, 40 + 5 * max(0, int(g["status_period"]) - 2)
            )
            if reason:
                issues[reason] += 1
            else:
                shares[key] = v
    new = make_features(labels, shares)
    calendar(new)
    for g in new:
        for side in ["home", "away"]:
            for h, v in enumerate(period_scores(g, side), 1):
                g[f"{side}_points{h}"] = v
    old = cycle.load()
    games = old + [g for g in new if g["in_scope"]]
    audit = strength(games)
    spec = next(
        c
        for c in read(
            ROOT / "modeling/results/research_cycle_v1/02_context/manifest.json"
        )["candidates"]
        if c["name"] == "full_context"
    )
    # New-team vocabulary is allowed; it must not change historical predictions.
    p26, _, _, _ = cycle.run_variant(games, 2026, spec)
    with np.load(ROOT / "data/modeling/research_cycle_v1/02_context.npz") as z:
        np.testing.assert_allclose(p26, z["t_full_context"], atol=1e-9, rtol=0)
        audit["historical_pace_max_error"] = float(
            np.max(abs(p26 - z["t_full_context"]))
        )
    print("Reproduced complete 2026 richer-pace archive", len(p26), flush=True)
    pace, _, _, _ = cycle.run_variant(games, 2027, spec)
    sg = cycle.season_games(games, 2027)
    pm = {g["game_id"]: (g, float(v)) for g, v in zip(sg, pace)}
    eg = {g["game_id"]: g for g in read(source / "games.json")}
    forecasts = {}
    routed = 0
    with np.load(source / "fresh_predictions.npz") as z:
        for i, gid in enumerate(z["game_ids"]):
            gid = str(gid)
            g = eg[gid]
            pg, n = pm[gid]
            for key in ["home_id", "away_id", "day"]:
                assert str(g[key]) == str(pg[key]), (gid, key)
            route = bool(g["conference"]) and not bool(g["neutral"])
            ppp = z["new_ppp"][i] if route else z["old_ppp"][i]
            routed += route
            forecasts[gid] = dict(
                game_id=gid,
                home_id=g["home_id"],
                away_id=g["away_id"],
                day=g["day"],
                latest_allowed_outcome_day=g["day"] - 2,
                pace_prior=n,
                ppp_prior=ppp.tolist(),
                mean_prior=(n * ppp).tolist(),
                efficiency_correction_applied=route,
                pace_conference=pg["conference"],
                efficiency_conference=g["conference"],
            )
    assert len(forecasts) == len(pm)
    write(DATA / "features_2027.json", sg)
    write(DATA / "priors.json", forecasts)
    write(
        OUT / "prior_audit.json",
        dict(
            created_at_utc=now(),
            passed=True,
            games=len(forecasts),
            routed_games=routed,
            player_share_issues=dict(issues),
            valid_player_boxes=len(shares),
            strength=audit,
            pace_spec=spec,
            source_prediction_sha256=sha(source / "fresh_predictions.npz"),
            features_sha256=sha(DATA / "features_2027.json"),
            priors_sha256=sha(DATA / "priors.json"),
            uncertainty="The live engine consumes pace/PPP priors only; no pregame covariance is consumed or changed.",
            prior_provider="Current combined mean specification: full_context plus conference-only efficiency",
            code_sha256=sha(HERE / "prepare_priors.py"),
        ),
    )
    print(
        "Prepared current combined priors", len(forecasts), "routed", routed, flush=True
    )


if __name__ == "__main__":
    main()
