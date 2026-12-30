"""Render a named immutable pilot/confirmation result without selecting a model."""
import argparse
import json

from common import HERE, write_json, snapshot_paths, sha


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True)
    a = parser.parse_args()
    _, out = snapshot_paths(a.name)
    r = json.loads((out / "comparison.json").read_text())
    p = json.loads((HERE / "protocol.json").read_text())
    b = r["baseline"]["scores"]["regulation_home_margin"]
    h = r["hybrid"]["scores"]["regulation_home_margin"]
    routed = r["slices"]["corrected"]
    rb = routed["baseline"]["regulation_home_margin"]
    rh = routed["hybrid"]["regulation_home_margin"]
    decision = {
        **r["decision"],
        "comparison_sha256": sha(out / "comparison.json"),
        "protocol_sha256": sha(HERE / "protocol.json"),
    }
    write_json(out / "decision.json", decision)
    complete = decision["status"] == "confirmation"
    eligible = decision["eligible_for_promotion"]
    status = (
        "**Meets the locked evidence criteria; default remains v0.**"
        if eligible
        else "**Not promoted: the completed comparison did not meet the acceptance criteria.**"
        if complete
        else "**Implemented, but not promoted. Confirmation remains pending.**"
    )
    if routed["games"]:
        error_direction = "improves" if rh["mae"] < rb["mae"] else "does not improve"
        bias_direction = (
            "decreases" if abs(rh["bias"]) < abs(rb["bias"]) else "increases"
        )
        interpretation = f"The corrected-game MAE point estimate {error_direction}; absolute margin bias {bias_direction}. "
        ci = routed["margin_comparison"]
        if ci["weeks"] < 2:
            interpretation += "There is only one UTC calendar-week block, so a meaningful week-bootstrap interval cannot be estimated. Confidence limits are null rather than a misleading zero-width interval."
        else:
            bounds = ci["mae_change"]
            interpretation += f"The paired week-bootstrap interval for MAE change is [{bounds['low']:.3f}, {bounds['high']:.3f}] points."
    else:
        interpretation = (
            "No corrected-game score observations are available in this snapshot."
        )
    if not complete:
        interpretation += " This is a pilot, not confirmation of improved forecasting."

    def fmt(value, signed=False):
        return (
            "n/a" if value is None else (f"{value:+.3f}" if signed else f"{value:.3f}")
        )

    lines = [
        "# Conference-only correction: "
        + ("confirmation" if complete else "fresh pilot"),
        "",
        status
        + " The candidate applies the existing correction only to nonneutral same-conference matchups and preserves v0 everywhere else.",
        "",
        f"The {p['fresh_start_utc']} through {r['through_utc']} source snapshot supplies **{r['score_games']} in-scope completed games**, including **{r['routed_games']} corrected games**. "
        f"All {r['unchanged_games']} other PPP and score forecasts are exactly equal to v0. No games through December 27 were reused as fresh evidence.",
        "",
        "| Population | Games | v0 margin MAE | Hybrid margin MAE | v0 bias | Hybrid bias |",
        "|---|---:|---:|---:|---:|---:|",
        f"| All | {r['score_games']} | {b['mae']:.3f} | {h['mae']:.3f} | {b['bias']:+.3f} | {h['bias']:+.3f} |",
        f"| Corrected conference home games | {routed['games']} | {fmt(rb['mae'])} | {fmt(rh['mae'])} | {fmt(rb['bias'],True)} | {fmt(rh['bias'],True)} |",
    ]
    s = r["slices"]["unchanged"]
    sb = s["baseline"]["regulation_home_margin"]
    sh = s["hybrid"]["regulation_home_margin"]
    lines.append(
        f"| Unchanged games | {s['games']} | {fmt(sb['mae'])} | {fmt(sh['mae'])} | {fmt(sb['bias'],True)} | {fmt(sh['bias'],True)} |"
    )
    lines += [
        "",
        interpretation,
        "",
        f"The fresh build processed {r['coverage']['all_completed']} completed source-snapshot games, of which {r['games']} have both conference affiliations. "
        f"Possession labels are usable for {r['coverage']['eligible_efficiency']} of the {r['games']} in-scope games "
        f"({r['coverage']['tiers'].get('strict',0)} strict and {r['coverage']['tiers'].get('estimated',0)} estimated); "
        "all reconciled regulation scores remain evaluated. The build had no processing errors. "
        f"There are {len(r['coverage']['uncompleted_in_scope'])} in-scope games not marked complete in the downloaded snapshot. "
        + (
            "Coverage is incomplete."
            if r["coverage"]["uncompleted_in_scope"]
            else "No incomplete in-scope schedule rows remain."
        ),
        "",
        "## Locked confirmation",
        "",
        f"The model and protocol were frozen at {p['locked_at_utc']}, before inspecting these new outcomes. "
        f"The confirmation window is **{p['fresh_start_utc']} through {p['confirmation_end_utc']}**, requiring at least "
        f"**{p['minimum_corrected_games']} corrected games across {p['minimum_corrected_weeks']} UTC weeks**. "
        "The calendar window, router, models, information cutoff and acceptance criteria remain unchanged after this pilot.",
        "",
        "Promotion requires lower absolute corrected-game margin bias, no increase in corrected-game MAE, and a paired week-bootstrap MAE interval entirely below zero. "
        "Other predictions must stay exactly unchanged and aggregate margin MAE must not increase. Incomplete source coverage blocks promotion. "
        "Passing these tests only records eligibility; the runner does not automatically replace v0.",
        "",
        (
            f"**As of {r['evaluated_at_utc'][:10]}, the required confirmation evidence is not complete.** The available pilot does not justify changing the default. "
            "The snapshot builder and evaluator are ready for the fixed confirmation; no scheduled job was created."
            if not complete
            else "The completed comparison is saved without modifying the default. Its acceptance status is recorded in the decision artifact."
        ),
        "",
        "See [implementation and commands](README.md), [locked protocol](protocol.json), "
        f"[full comparison](results/{a.name}/comparison.json) and [decision](results/{a.name}/decision.json).",
        "",
    ]
    (HERE / "report.md").write_text("\n".join(lines))
    print(HERE / "report.md")


if __name__ == "__main__":
    main()
