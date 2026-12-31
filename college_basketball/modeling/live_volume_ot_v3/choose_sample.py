from settings import *


def main():
    verify_frozen()
    if (OUT / "selection.json").exists():
        print("selection already locked")
        return
    p = priors()
    old_states = read(OLD_DATA / "states.json")
    old_2025 = {s["game_id"] for s in old_states if s["season"] == 2025}
    first = set(
        read(V2.parent / "live_update_research_v1/results/selection.json")["2026"]
    )
    second = set(read(V2 / "results/fresh_selection.json")["selected_games"])
    diagnostic = {
        s["game_id"]
        for s in old_states
        if s["season"] == 2026 and s["scope"] == "tied_late"
    }
    diagnostic |= {r["game_id"] for r in read(OLD_DATA / "overtime_simulations.json")}
    rng = np.random.default_rng(SEED)
    ot_pool = sorted(
        gid
        for gid, g in p.items()
        if g["season"] == 2025 and g["status_period"] > 2 and gid not in old_2025
    )
    holdout = sorted(rng.choice(ot_pool, 100, replace=False).tolist())
    train_pool = sorted(
        gid for gid, g in p.items() if g["season"] == 2025 and gid not in holdout
    )
    train = sorted(rng.choice(train_pool, 1200, replace=False).tolist())
    fresh_pool = sorted(
        gid for gid, g in p.items() if g["season"] == 2026 and gid not in first | second
    )
    fresh = sorted(rng.choice(fresh_pool, 800, replace=False).tolist())
    earlier = read(ROOT / "data/modeling/live_update_research_v1/states.json")
    # The second old draw excluded earlier random and tied-late diagnostics.
    excluded_second = {s["game_id"] for s in earlier if s["season"] == 2026}
    old_pool_size = read(V2 / "results/fresh_selection.json")["pool_games"]
    inverse_retention = 1 / (1 - len(second) / old_pool_size)
    weights = {
        gid: inverse_retention if gid not in excluded_second else 1.0 for gid in fresh
    }
    diag = sorted(
        {
            s["game_id"]
            for s in old_states
            if s["season"] == 2026 and s["time_bucket"] == "halftime"
        }
        | {r["game_id"] for r in read(OLD_DATA / "overtime_simulations.json")}
    )
    # Candidate development OT checkpoints are drawn only from other 2025 games.
    train_ot = sorted(
        gid
        for gid, g in p.items()
        if g["season"] == 2025 and g["status_period"] > 2 and gid not in holdout
    )
    result = dict(
        created_at_utc=now(),
        seed=SEED,
        training_games=train,
        training_ot_games=train_ot,
        fresh_2026=fresh,
        fresh_ot_2025=holdout,
        diagnostic_2026=diag,
        sampling_weights=weights,
        diagnostic_overlap=sorted(set(fresh) & diagnostic),
        prior_random_overlap=sorted(set(fresh) & (first | second)),
        inverse_second_sample_retention=inverse_retention,
        protocol_sha256=sha(HERE / "protocol.json"),
        defaults_changed=False,
    )
    assert not result["prior_random_overlap"] and not set(holdout) & (
        set(train) | old_2025
    )
    write(OUT / "selection.json", result)
    print(
        "locked selection",
        len(train),
        "train",
        len(fresh),
        "fresh 2026;",
        len(result["diagnostic_overlap"]),
        "previous diagnostic-only overlaps;",
        len(holdout),
        "fresh 2025 OT",
        flush=True,
    )


if __name__ == "__main__":
    main()
