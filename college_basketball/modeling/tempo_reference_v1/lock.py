"""Select games and lock decision rules before any new forecasts."""
from study import *


def main():
    verify_frozen()
    if (OUT / "selection.json").exists():
        raise RuntimeError("Selection already locked")
    p = priors()
    v1 = read(ROOT / "data/modeling/live_v1/evaluation_2026_rows.json")
    used = {x["game_id"] for x in v1 if x["random_population"]}
    used |= set(
        read(ROOT / "modeling/live_update_research_v1/results/selection.json")["2026"]
    )
    used |= set(read(V2 / "results/fresh_selection.json")["selected_games"])
    used |= set(read(V3 / "results/selection.json")["fresh_2026"])
    pool = sorted(g for g, v in p.items() if v["season"] == 2026 and g not in used)
    p27 = sorted(g for g, v in p.items() if v["season"] == 2027)
    rng = np.random.default_rng(SEED)
    primary = sorted(rng.choice(pool, 1000, replace=False).tolist())
    external = sorted(rng.choice(p27, 500, replace=False).tolist())
    overtime = sorted(g for g in p27 if p[g]["status_period"] > 2)
    earlier = read(ROOT / "data/modeling/live_update_research_v1/states.json")
    excluded_second = {s["game_id"] for s in earlier if s["season"] == 2026}
    old = read(V2 / "results/fresh_selection.json")
    factor = 1 / (1 - len(old["selected_games"]) / old["pool_games"])
    weights = {g: factor if g not in excluded_second else 1.0 for g in primary}
    diagnostic = set(read(V3 / "results/selection.json")["diagnostic_2026"])
    protocol = dict(
        created_at_utc=now(),
        seed=SEED,
        candidate="V2 with observed-training tempo reference only; eight V2 calibration parameters unchanged; raw efficiency update off",
        primary="1000 newly selected 2026 games excluding every previous primary live replay selection; diagnostic-only overlaps retained and disclosed to avoid outcome-dependent exclusion. Season previously researched.",
        external="500 randomly selected 2027 games with previously archived as-of pace v0/efficiency v0 priors held fixed across both models. No previous live replay of these games. This tests transfer with a different prior provider, not the current combined pregame pipeline.",
        overtime="Every eligible 2027 OT game with archived priors; fixed FIRST-OT checkpoints, plus OT games in the 2026 primary sample. No retrospective choice among future periods.",
        sampling="Equal game weighting; inverse retention for the earlier outcome-dependent second-sample exclusion in 2026. Never replace unusable games.",
        checkpoints={
            "first_half": [1200, 900, 600, 300, 60],
            "halftime": True,
            "second_half": [900, 600, 300, 120, 60, 30, 15],
            "first_overtime": [240, 120, 60, 30, 15],
        },
        states="Prefix-only state or exact causal clock tick; otherwise first eligible group within 20 seconds (half the target for shortest targets). Preserve other usable states. Pending FT phases are a separately reported available-checkpoint slice.",
        draws=2048,
        overtime_draws=4096,
        bootstrap=2500,
        promotion={
            "primary_total_crps": "candidate minus default mean <= -0.005 points and paired 95% upper bound < 0 on all primary regulation checkpoints",
            "primary_margin_crps": "paired 95% upper bound <= +0.03 points",
            "late_close_total_crps": "paired 95% upper bound <= +0.05 points, at least 200 games",
            "late_close_margin_crps": "paired 95% upper bound <= +0.03 points",
            "fresh_2027_overtime": "at least 80 games; total and margin CRPS upper bound <= +0.05 points; total MAE upper bound <= +0.10 points; OT Brier mean increase <= 0.002",
            "external_2027": "at least 400 games; total CRPS upper bound <= +0.05 points and margin CRPS upper bound <= +0.03 points",
            "bias": "absolute halftime final-total bias must not increase by more than 0.20 points in either primary or external sample",
            "rules": "all invariants, exact baseline and candidate-portability checks pass; no retuning or post-result blended routing",
        },
        missing_counts="No-count games have zero weight.",
        defaults_changed=False,
    )
    write(HERE / "protocol.json", protocol)
    write(
        OUT / "selection.json",
        dict(
            created_at_utc=now(),
            primary_2026=primary,
            external_2027=external,
            overtime_2027=overtime,
            excluded_previous_primary=sorted(used),
            primary_pool=len(pool),
            external_pool=len(p27),
            sampling_weights=weights,
            diagnostic_overlap=sorted(set(primary) & diagnostic),
            prior_primary_overlap=sorted(set(primary) & used),
            protocol_sha256=sha(HERE / "protocol.json"),
        ),
    )
    print(
        "LOCKED: primary",
        len(primary),
        "of",
        len(pool),
        "external",
        len(external),
        "of",
        len(p27),
        "fresh OT",
        len(overtime),
        "diagnostic-only overlap",
        len(set(primary) & diagnostic),
        flush=True,
    )


if __name__ == "__main__":
    main()
