from context import *
import sys

sys.path.insert(0, str(PREVIOUS))
from study import priors


def main():
    if (HERE / "protocol.json").exists():
        raise RuntimeError("Already locked")
    previous = read(PREVIOUS / "results/selection.json")
    old = set(previous["external_2027"])
    ot = set(previous["overtime_2027"])
    pool = sorted(
        gid for gid, g in priors().items() if g["season"] == 2027 and gid not in old
    )
    fresh = sorted(
        np.random.default_rng(SEED).choice(pool, 500, replace=False).tolist()
    )
    write(
        OUT / "selection.json",
        dict(
            created_at_utc=now(),
            fresh_2027=fresh,
            repeat_2027=sorted(old),
            overtime_2027=sorted(ot),
            fresh_pool=len(pool),
            previous_primary_overlap=sorted(set(fresh) & old),
            previous_ot_overlap=sorted(set(fresh) & ot),
        ),
    )
    paths = [
        PREVIOUS / "results/artifact_manifest.json",
        ROOT / "modeling/combined_v1/protocol.json",
        ROOT / "modeling/defaults/weights/live.json",
        ROOT / "modeling/defaults/weights/live.npz",
        ROOT / "modeling/research_cycle_v1/common.py",
        ROOT / "modeling/research_cycle_v1/prepare.py",
        ROOT / "modeling/features_asof.py",
        ROOT / "modeling/efficiency/conference_v2/routing.py",
        ROOT / "modeling/efficiency/bias_v1/results/protocol.json",
        ROOT / "modeling/efficiency/bias_v1/results/fresh_comparison.json",
    ]
    write(
        HERE / "protocol.json",
        dict(
            created_at_utc=now(),
            seed=SEED,
            priors="Exact promoted full_context pace specification and conference-only efficiency routing; chronological two-day lag. Use archived 2027 old/new PPP fits; richer pace rebuilt with historical features and frozen coefficients/configuration. Live engine does not consume pregame covariance; its uncertainty stays unchanged.",
            validation="500 newly selected 2027 regulation-replay games outside the previous primary cohort; retain and disclose prior OT-diagnostic overlaps to avoid excluding every overtime game. Also repeat the identical previous 500-game transfer cohort and 112 first-OT games. Previously inspected season, not a pristine holdout.",
            candidate="Unchanged V2 versus tempo-reference-only, both using identical current-combined pace/PPP priors; no coefficients refitted to live outcomes.",
            checkpoints=read(PREVIOUS / "protocol.json")["checkpoints"],
            draws=2048,
            overtime_draws=4096,
            bootstrap=2500,
            promotion=dict(
                primary="fresh total CRPS delta <= -0.005 and paired 95% upper < 0; margin upper <= .03; at least 450 games",
                late="fresh late-close total upper <= .05; margin upper <= .03; at least 150 games",
                overtime="same first-OT cohort: total and margin CRPS upper <= .05, total MAE upper <= .10, OT Brier mean delta <= .002; at least 80 games",
                repeat="repeat overall total CRPS upper <= .05 and margin upper <= .03",
                bias="absolute halftime bias increase <= .20 on both fresh and repeat combined-prior cohorts",
                mechanics="historical richer pace reproduction; routing identity; source and temporal audits; identical checkpoint construction; no new tuning",
            ),
            defaults_changed=False,
            files={str(p.relative_to(ROOT)): sha(p) for p in paths},
        ),
    )
    print("Locked fresh", len(fresh), "repeat", len(old), "OT", len(ot), flush=True)


if __name__ == "__main__":
    main()
