"""Reproduce frozen mean forecasts and recompute the corrected rating covariance."""
from dependencies import *
from uncertainty import replay_corrected
from core import route_efficiency


def main():
    p = check_protocol()
    new(RESULTS / "preparation.json")
    new(DATA / "inputs.npz")
    DATA.mkdir(parents=True, exist_ok=True)
    RESULTS.mkdir(parents=True, exist_ok=True)
    rows = read(ROOT / "data/modeling/joint_uncertainty_v1/panel.json")
    original = np.load(ROOT / "data/modeling/joint_uncertainty_v1/features.npz")
    ids = np.array([g["game_id"] for g in rows])
    np.testing.assert_array_equal(ids, original["game_ids"])
    full_pace = cycle.load()
    context_manifest = read(
        MODEL / "results/research_cycle_v1/02_context/manifest.json"
    )
    spec = next(
        c for c in context_manifest["candidates"] if c["name"] == "full_context"
    )
    rich_archive = np.load(ROOT / "data/modeling/research_cycle_v1/02_context.npz")
    selected_pace = read(MODEL / "results/pace_v0/selection.json")["selected"]["key"]
    effgames = [
        g
        for g in read(ROOT / "data/modeling/efficiency_v0/games.json")
        if g["in_scope"] and g["day"] is not None
    ]
    corrected = DebiasedEfficiency(effgames, "paired_plus_nonconference")
    eff_lookup = {g["game_id"]: g for g in effgames}
    context_differences = []
    for g in rows:
        e = eff_lookup[g["game_id"]]
        g["pace_conference"] = g["conference"]
        g["efficiency_conference"] = e["conference"]
        if g["conference"] != e["conference"]:
            context_differences.append(
                {
                    "game_id": g["game_id"],
                    "pace_conference": g["conference"],
                    "efficiency_conference": e["conference"],
                    "neutral": g["neutral"],
                }
            )
        # Richer pace was fitted on its original ESPN competition flag. The
        # independent efficiency router uses its original membership equality.
        g["conference"] = e["conference"]
    cfg = efficiency.Config("log", "combined", None, 8, 0.5)
    pace_base, pace_rich, ppp_new, cov_new = [], [], [], []
    audits = {}
    for season, stage, prefix in [(2025, "validation", "v_"), (2026, "test", "t_")]:
        sg = [g for g in rows if g["season"] == season]
        expected_ids = [g["game_id"] for g in sg]
        pg = cycle.season_games(full_pace, season)
        if expected_ids != [g["game_id"] for g in pg]:
            raise ValueError("Pace game ordering changed")
        records = [
            r
            for r in read(ROOT / f"data/modeling/pace_v0/{stage}_predictions.json")
            if r["model"] == selected_pace
        ]
        lookup = {r["game_id"]: r for r in records}
        if len(lookup) != len(records) or set(lookup) != set(expected_ids):
            raise ValueError("Released pace population mismatch")
        for g, feature_row in zip(sg, pg):
            r = lookup[g["game_id"]]
            if r["day"] != g["day"] or r["target"] != g["target"]:
                raise ValueError("Released pace date/target mismatch")
            for key in ["home_id", "away_id", "day", "season"]:
                if str(feature_row[key]) != str(g[key]):
                    raise ValueError("Released pace identity mismatch: " + key)
        pace_base.append(np.array([lookup[g["game_id"]]["prediction"] for g in sg]))
        richer, _, _, _ = cycle.run_variant(full_pace, season, spec)
        np.testing.assert_allclose(
            richer, rich_archive[prefix + "full_context"], atol=1e-10, rtol=0
        )
        pace_rich.append(richer)
        print("Reproduced richer pace", season, len(sg), flush=True)
        archived = np.load(
            ROOT
            / f"data/modeling/efficiency_v0/bias_development_paired_plus_nonconference_{season}.npz"
        )
        np.testing.assert_array_equal(archived["game_ids"], expected_ids)
        d = corrected.prepared(season)
        if [g["game_id"] for g in d["games"]] != expected_ids:
            raise ValueError("Corrected efficiency ordering mismatch")
        for g, e in zip(sg, d["games"]):
            for key in ["home_id", "away_id", "day", "season", "conference", "neutral"]:
                if str(g[key]) != str(e[key]):
                    raise ValueError("Efficiency identity/context mismatch: " + key)
            if (
                e["eligible"]
                and abs(
                    (e["home_possessions"] + e["away_possessions"]) / 2 - g["target"]
                )
                > 1e-9
            ):
                raise ValueError("Possession target mismatch")
        pred, cov, audit = replay_corrected(corrected, season, cfg, archived["ppp"])
        ppp_new.append(pred)
        cov_new.append(cov)
        audits[str(season)] = audit
        print(
            "Reproduced corrected PPP; computed free-parameter covariance",
            season,
            flush=True,
        )
    old_ppp = original["ppp_mean"]
    old_cov = original["rating_cov"][:, 1:, 1:]
    new_ppp = np.vstack(ppp_new)
    new_cov = np.vstack(cov_new)
    hybrid, hybrid_cov, route = route_efficiency(
        rows, old_ppp, new_ppp, old_cov, new_cov
    )
    arrays = dict(
        game_ids=ids,
        seasons=original["seasons"],
        days=original["days"],
        pace_baseline=np.concatenate(pace_base),
        pace_richer=np.concatenate(pace_rich),
        ppp_baseline=old_ppp,
        ppp_corrected=new_ppp,
        ppp_hybrid=hybrid,
        rating_baseline=old_cov,
        rating_corrected=new_cov,
        rating_hybrid=hybrid_cov,
        route=route,
    )
    np.savez_compressed(DATA / "inputs.npz", **arrays)
    write(DATA / "panel.json", rows)
    write(RESULTS / "temporal_audit.json", audits)
    check_protocol()
    write(
        RESULTS / "preparation.json",
        {
            "prepared_at_utc": now(),
            "protocol_sha256": sha(HERE / "protocol.json"),
            "files": {
                str(path.relative_to(ROOT)): sha(path)
                for path in [
                    DATA / "inputs.npz",
                    DATA / "panel.json",
                    RESULTS / "temporal_audit.json",
                ]
            },
            "games": len(rows),
            "routed_games": int(route.sum()),
            "richer_pace_archive_reproduced": True,
            "corrected_ppp_archive_reproduced": True,
            "unrouted_ppp_and_rating_covariance_exactly_v0": True,
            "preserved_conference_definition_differences": context_differences,
            "source_data_and_prior_protocols_unchanged": True,
            "evaluation_status": p["evaluation"],
            "default_changed": False,
        },
    )
    print("Prepared combined-model inputs", len(rows), flush=True)


if __name__ == "__main__":
    main()
