"""Apply the written, pre-evaluation promotion criteria without retuning."""
from context import *


def decide(evaluation, verification):
    groups = evaluation["groups"]
    primary = groups["fresh_2027"]["overall"]
    late = groups["fresh_2027"]["slices"]["late_close"]
    external = groups["repeat_2027"]["overall"]
    ot = groups["overtime_2027"]["overall"]
    checks = {}

    def upper(name, group, target, metric, limit):
        x = group["paired"][target][metric]
        checks[name] = dict(passed=x["ci95"][1] <= limit, observed=x, upper_limit=limit)

    x = primary["paired"]["total"]["crps"]
    checks["primary_total_improvement"] = dict(
        passed=x["mean"] <= -0.005 and x["ci95"][1] < 0,
        observed=x,
        rule="mean <= -0.005 and 95% upper < 0",
    )
    upper("primary_margin", primary, "margin", "crps", 0.03)
    upper("late_close_total", late, "total", "crps", 0.05)
    upper("late_close_margin", late, "margin", "crps", 0.03)
    upper("overtime_total", ot, "total", "crps", 0.05)
    upper("overtime_margin", ot, "margin", "crps", 0.05)
    upper("overtime_total_mae", ot, "total", "mae", 0.10)
    upper("external_total", external, "total", "crps", 0.05)
    upper("external_margin", external, "margin", "crps", 0.03)
    for name, group, n in [
        ("late_close_games", late, 150),
        ("overtime_games", ot, 80),
        ("fresh_games", primary, 450),
    ]:
        checks[name] = dict(
            passed=group["games"] >= n, observed=group["games"], minimum=n
        )
    x = ot["paired"]["ot_brier"]["mean"]
    checks["overtime_brier"] = dict(passed=x <= 0.002, observed=x, limit=0.002)
    for name in ["fresh_2027", "repeat_2027"]:
        h = groups[name]["slices"]["halftime"]["models"]
        x = abs(h["tempo"]["scores"]["total"]["bias"]) - abs(
            h["default"]["scores"]["total"]["bias"]
        )
        checks[name + "_halftime_bias"] = dict(passed=x <= 0.20, observed=x, limit=0.20)
    checks["mechanical_verification"] = dict(passed=bool(verification["passed"]))
    return dict(
        eligible_for_promotion=all(x["passed"] for x in checks.values()), checks=checks
    )


def main():
    r = decide(
        read(OUT / "evaluation.json"),
        dict(
            passed=read(OUT / "prior_audit.json")["passed"]
            and read(OUT / "preparation.json")["identical_prior_cohort_checkpoints"]
            == 7554
        ),
    )
    r.update(
        created_at_utc=now(),
        protocol_sha256=sha(HERE / "protocol.json"),
        evaluation_sha256=sha(OUT / "evaluation.json"),
        decision_code_sha256=sha(HERE / "decision.py"),
    )
    write(OUT / "decision.json", r)
    print("PROMOTE" if r["eligible_for_promotion"] else "RETAIN CURRENT DEFAULT")
    for k, v in r["checks"].items():
        print(k, "PASS" if v["passed"] else "FAIL", v.get("observed"))


if __name__ == "__main__":
    main()
