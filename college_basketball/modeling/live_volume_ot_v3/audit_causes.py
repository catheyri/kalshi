from settings import *
from collections import Counter


def main():
    p = priors()
    old = read(OLD_DATA / "states.json")
    old_eval = read(V2 / "results/evaluation.json")
    diagnostics = read(DATA / "diagnostic_simulations.json")
    groups = {}
    for label, scope in [("earlier_random", "random"), ("previous_fresh", "fresh")]:
        states = [
            s
            for s in old
            if s["season"] == 2026
            and s["scope"] == scope
            and s["time_bucket"] == "halftime"
        ]
        ids = {s["game_id"] for s in states}
        dr = [
            r
            for r in diagnostics
            if r["game_id"] in ids and r["checkpoint"] == "halftime"
        ]
        parts = {}
        for name in ["v2", "reference_only"]:
            m = [r["models"][name] for r in dr]
            parts[name] = {}
            for stat in ["points", "fga", "fta", "turnovers", "oreb", "box_exposure"]:
                valid = [v for v in m if "regulation" in v["quantities"]]
                parts[name][stat] = {
                    kind: float(
                        np.mean(
                            [v["quantities"]["regulation"][stat][kind] for v in valid]
                        )
                    )
                    for kind in ["predicted", "actual", "bias"]
                }
            parts[name]["ot_fga"] = {
                kind: float(
                    np.mean(
                        [
                            v["quantities"]["final"]["fga"][kind]
                            - v["quantities"]["regulation"]["fga"][kind]
                            for v in m
                            if "regulation" in v["quantities"]
                        ]
                    )
                )
                for kind in ["predicted", "actual", "bias"]
            }
        key = "previous_2026" if scope == "random" else "fresh_2026"
        a = old_eval["groups"][key]["slices"]["halftime"]["models"]["candidate"]
        groups[label] = dict(
            games=len(ids),
            old_total_bias=a["final"]["total"]["bias"],
            old_regulation_bias=a["regulation"]["total"]["bias"],
            old_ot_probability=a["ot_probability"],
            observed_ot_rate=a["ot_observed"],
            actual_ot_points=float(
                np.mean([sum(s["actual_final"]) - sum(s["actual_reg"]) for s in states])
            ),
            instrumented_decomposition=parts,
        )
    ot = read(OLD_DATA / "overtime_simulations.json")
    ids = {r["game_id"] for r in ot}
    result = dict(
        created_at_utc=now(),
        regulation_cohorts=groups,
        season_2026_ot_rate=sum(
            g["season"] == 2026 and g["status_period"] > 2 for g in p.values()
        )
        / sum(g["season"] == 2026 for g in p.values()),
        old_ot_sample=dict(
            games=len(ids),
            periods=dict(Counter(str(r["period"]) for r in ot)),
            terminal_periods=dict(
                Counter(str(int(p[g]["status_period"])) for g in ids)
            ),
            actual_additional_ot_at_retrospectively_selected_state=float(
                np.mean([r["actual_additional_ot"] for r in ot])
            ),
            actual_second_ot_from_first_ot_start=sum(
                p[g]["status_period"] > 3 for g in ids
            )
            / len(ids),
        ),
        pace_reference=read(OUT / "pace_reference.json"),
        defaults_changed=False,
    )
    write(OUT / "cause_audit.json", result)
    print(result, flush=True)


if __name__ == "__main__":
    main()
