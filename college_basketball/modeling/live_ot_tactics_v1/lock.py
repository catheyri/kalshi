"""Reserve a fresh sample before candidate fitting or new simulation scoring."""
from context import *


def main():
    if (HERE / "protocol.json").exists():
        raise RuntimeError("Study already locked")
    verify_archives()
    old = read(PREVIOUS / "results/selection.json")
    used = set(old["fresh_2027"]) | set(old["repeat_2027"])
    p = current_priors()
    pool = sorted(gid for gid, g in p.items() if g["season"] == 2027 and gid not in used)
    fresh = sorted(np.random.default_rng(SEED).choice(pool, 800, replace=False).tolist())
    write(OUT / "selection.json", dict(
        created_at_utc=now(), fresh_2027=fresh, pool_games=len(pool),
        previous_primary_overlap=sorted(set(fresh) & used),
        prior_ot_diagnostic_overlap=sorted(set(fresh) & set(old["overtime_2027"])),
        repeat_2027=old["repeat_2027"], previous_fresh_2027=old["fresh_2027"],
        overtime_2027=old["overtime_2027"],
    ))
    files = [
        ROOT / "data/modeling/live_v1/training_rows.npz",
        ROOT / "data/modeling/live_fouls_v2/added_episodes.npz",
        ROOT / "data/modeling/live_fouls_v2/frozen.npz",
        ROOT / "data/modeling/live_v1/frozen.npz",
        ROOT / "data/modeling/tempo_combined_priors_v1/priors.json",
        ROOT / "modeling/defaults/weights/live.json",
        ROOT / "modeling/defaults/weights/live.npz",
        PREVIOUS / "results/artifact_manifest.json",
    ]
    write(HERE / "protocol.json", dict(
        created_at_utc=now(), seed=SEED,
        hypothesis="Coarse +/-1..3 margin bins blend distinct late shot choices and foul strategies, distorting regulation ties and repeat overtime. Learn exact-margin late behavior; never force ties or add arbitrary OT probability.",
        fitting="2024-2025 event training only. Split +/-1,2,3 margins for the last 120 seconds of H2/OT. Partial-pool hazards toward original parent with 120 exposure-seconds and shot probabilities with 200 attempts. Keep all other cells and calibrations unchanged. Compare hazard-only and hazard-plus-shot variants on already-inspected 2026 development replay; choose before fresh scoring.",
        development="Existing 2026 historical replay only; no 2027 outcome used to select parameters. Existing 2027 halftime and first-OT cohorts used only as external regression checks after candidate lock.",
        fresh="800 uniformly selected 2027 games outside both previous primary cohorts, no outcome-dependent OT exclusion. Retain/disclose previously inspected OT diagnostic overlaps. New primary sample in a previously inspected season.",
        priors="Promoted richer pace plus conference-only efficiency, chronological two-day lag; same priors and latent uncertainty in every arm.",
        arms=["default", "tempo", "tactics", "combined"],
        checkpoints=read(PREVIOUS / "protocol.json")["checkpoints"],
        draws=2048, overtime_draws=4096, bootstrap=2500,
        promotion={
            "primary":"combined versus default: fresh total CRPS mean <= -.005 with paired 95% upper < 0; margin upper <= .03; at least 700 games",
            "incremental":"combined versus tempo: total CRPS upper <= .03, margin upper <= .03, OT Brier mean delta <= .001; report whether OT calibration and contribution bias actually improve",
            "late":"close last-two-minute total CRPS upper <= .05 and margin upper <= .03; at least 200 games",
            "overtime":"fixed first-OT checkpoints: total/margin CRPS upper <= .05, total MAE upper <= .10, additional-OT Brier mean delta <= .002; at least 80 games, reused diagnostic cohort explicitly labeled",
            "bias":"absolute halftime final-total bias increase <= .20 versus default on fresh and each prior 499-game cohort; report regulation/OT contributions separately",
            "mechanics":"No outcome features; exact baseline identity with expanded parents; legal non-tied finals; no forced overtime; source identity/chronology; no fresh-result retuning"
        },
        distribution_policy="Different targets may use different fitted marginal families. Win probability must be calibrated and coherent with final-margin sign (including overtime); regulation margin tails alone do not validate moneyline. No distribution defaults changed in this study.",
        defaults_changed=False, files={str(p.relative_to(ROOT)):sha(p) for p in files},
    ))
    print("Locked", len(fresh), "fresh games from", len(pool), "eligible; prior OT overlaps", len(set(fresh)&set(old["overtime_2027"])), flush=True)


if __name__ == "__main__":
    main()
