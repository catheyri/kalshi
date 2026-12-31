"""Generate auditable historical or user-supplied state distributions; no betting actions."""
import argparse
from support import *
from simulator import simulate_pregame, simulate_halftime, Continuation


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--mode", choices=["pregame", "halftime", "checkpoint"], required=True
    )
    ap.add_argument(
        "--game-id", help="Historical game for pregame/halftime illustration only"
    )
    ap.add_argument(
        "--state",
        type=Path,
        help="Explicit live state JSON; no automatic feed or background job",
    )
    ap.add_argument("--method", choices=["normal", "empirical"], default="empirical")
    ap.add_argument("--draws", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=20261231)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    if args.output.exists() or args.output.with_suffix(".npz").exists():
        raise ValueError("Choose a new output path")
    if args.draws < 100:
        raise ValueError("Use at least 100 draws")
    if args.mode == "checkpoint":
        if args.state is None:
            raise ValueError("Checkpoint mode needs explicit --state")
        state = read(args.state)
        report, draws, final = Continuation().simulate(state, args.draws, args.seed)
        np.savez_compressed(
            args.output.with_suffix(".npz"), regulation_scores=draws, final_scores=final
        )
    else:
        panel, z = load_panel()
        ix = [i for i, g in enumerate(panel) if g["game_id"] == args.game_id]
        if len(ix) != 1:
            raise ValueError("Provide one archived --game-id")
        i = ix[0]
        g = panel[i]
        if g["season"] <= 2025:
            raise ValueError(
                "Calibration uses 2025 outcomes; historical examples must be later"
            )
        if args.mode == "pregame":
            report, draws = simulate_pregame(
                z["p1e1u1_mean"][i],
                z["p1e1u1_cov"][i],
                args.draws,
                args.seed,
                args.method,
            )
        else:
            inputs = np.load(ROOT / "data/modeling/combined_v1/inputs.npz")
            report, draws = simulate_halftime(
                inputs["pace_richer"][i],
                inputs["ppp_hybrid"][i],
                [g["home_points1"], g["away_points1"]],
                [g["home_poss1"], g["away_poss1"]],
                args.draws,
                args.seed,
            )
        report.update(
            game_id=g["game_id"],
            home=g["home_name"],
            away=g["away_name"],
            historical_example=True,
        )
        np.savez_compressed(args.output.with_suffix(".npz"), regulation_scores=draws)
    report["default_changed"] = False
    report["draws_path"] = str(args.output.with_suffix(".npz"))
    write(args.output, report)
    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
