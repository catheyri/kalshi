"""Mechanical evidence tables, kept separate from model selection/scoring."""
from market_context import *


def fmt(x, digits=4):
    return "—" if x is None else f"{x:.{digits}f}"


def interval(q, kind="game_ci95"):
    if q is None:return "—"
    return f"{q['change']:+.5f} [{q[kind][0]:+.5f}, {q[kind][1]:+.5f}]"


def main():
    result=read(OUT/"summary.json"); sums=result["summaries"]; comparisons=result["comparisons"]
    lock=read(OUT/"selection_locked.json"); audit=read(OUT/"audit.json")
    targets=[("winner","win_brier"),("total","total_crps"),("margin","margin_crps")]
    labels={"test_mar_apr_2026":"Mar–Apr 2026", "replication_2027":"Nov–Dec 2026"}
    out=["# Market-prior evidence tables", "", "Generated from frozen saved forecasts. Lower losses are better; negative paired changes favor the candidate. Primary averages give each game equal weight after averaging its available prespecified checkpoints. The 2027 season below means November–December 2026.", "",
        "## Development choice (200 games)", "", "| Prior | Winner Brier | Total CRPS | Margin CRPS |", "|---|---:|---:|---:|"]
    for v in VARIANTS:
        out.append("| "+v+" | "+" | ".join(fmt(lock["selection_metrics"][t][v])for t,m in targets)+" |")
    out += ["",f"Frozen target choices: `{lock['selected_priors']}`. Half means half the fitted PPP shift, not a 50/50 probability mixture.","",
        "## Primary temporal validation", "", "| Period | Target | Current default | Selected prior | Selected prior + repair | Full winner anchor |", "|---|---|---:|---:|---:|---:|"]
    for split,label in labels.items():
        a=sums[split+"/all_primary"]["arms"]
        for t,m in targets:
            v=lock["selected_priors"][t]
            out.append(f"| {label} | {t} | {fmt(a['default__model'][m])} | {fmt(a['default__'+v][m])} | {fmt(a['repaired__'+v][m])} | {fmt(a['default__winner_full'][m])} |")
    out += ["","## Paired primary changes","","| Period | Target | Contrast | Change [game 95% CI] | Change [week 95% CI] |","|---|---|---|---|---|"]
    for split,label in {**labels,"pooled":"Pooled 700 games"}.items():
        for t,m in targets:
            q=comparisons[split+"/all_primary"][t]
            for contrast in ["prior_vs_default","repair_with_prior"]:
                out.append(f"| {label} | {t} | {contrast} | {interval(q[contrast])} | {interval(q[contrast],'week_ci95')} |")
    for scope,title in [("halftime","Halftime"),("late","Last two minutes"),("close_late","Last two minutes, score margin ≤8")]:
        out += ["","## "+title,"","| Period | Target | Current default | Selected prior | Selected prior + repair |","|---|---|---:|---:|---:|"]
        for split,label in labels.items():
            a=sums[split+"/"+scope]["arms"]
            for t,m in targets:
                v=lock["selected_priors"][t]
                out.append(f"| {label} | {t} | {fmt(a['default__model'][m])} | {fmt(a['default__'+v][m])} | {fmt(a['repaired__'+v][m])} |")
    out += ["","## Matched market benchmarks","","Only rows with a valid matched execution-price benchmark enter each row. Halftime prices are from the break; no stale pregame price is treated as a live benchmark.","","| Period | State / metric | Games | Market | Current default | Selected prior | Selected + repair | Selected − market [game 95% CI] |","|---|---|---:|---:|---:|---:|---:|---|"]
    for split,label in {**labels,"pooled":"Pooled"}.items():
        for cp in ["pregame","halftime"]:
            key=split+"/"+cp
            for metric,q in sums[key]["market_matched"].items():
                target="winner" if metric=="win_brier" else "total" if metric.startswith("total") else "margin"
                v=lock["selected_priors"][target];a=q["arms"]
                delta=comparisons[key]["market"]["default__"+v][metric]
                out.append(f"| {label} | {cp} / {metric} | {q['games']} | {fmt(q['market'])} | {fmt(a['default__model'])} | {fmt(a['default__'+v])} | {fmt(a['repaired__'+v])} | {interval(delta)} |")
    out += ["","## Secondary line, tail and joint scores","","These are diagnostics, not evaluation-selected alternatives. Tail thresholds are shared baseline quantiles, rounded to half points. Each joint score uses one arm's coherent paths; it does not splice separately selected probability heads.","","| Period | Metric | Current default | Winner half | Joint half | Repair + joint half |","|---|---|---:|---:|---:|---:|"]
    for split,label in labels.items():
        a=sums[split+"/all_primary"]["arms"]
        for m in ["total_line_brier","spread_line_brier","total_tail_brier","margin_tail_brier","joint_brier"]:
            out.append(f"| {label} | {m} | "+" | ".join(fmt(a[k][m],5)for k in ["default__model","default__winner_half","default__joint_half","repaired__joint_half"])+" |")
    out += ["","## Halftime bias and overtime","","Total bias is predicted minus actual. OT below is the probability of entering any future overtime, not conditional OT scoring. This table uses the total-selected joint-half prior consistently.","","| Period | Metric | Current default | Joint half | Repair + joint half |","|---|---|---:|---:|---:|"]
    for split,label in labels.items():
        a=sums[split+"/halftime"]["arms"]
        for m in ["total_bias","ot_probability","ot_outcome","ot_brier"]:
            out.append(f"| {label} | {m} | "+" | ".join(fmt(a[k][m],5)for k in ["default__model","default__joint_half","repaired__joint_half"])+" |")
    out += ["","## Locked decision checks","","| Target / comparison | Passes all declared checks? | Failed checks |","|---|---|---|"]
    for name,q in result["decisions"].items():
        failed=", ".join(k for k,v in q["checks"].items() if not v) or "None"
        out.append(f"| {name} | {'Yes' if q['passes'] else 'No'} | {failed} |")
    out += ["","## Independent anchoring error","","All evaluated pregame draws use a seed independent of fitting. Joint-full independent audits are available on development only because the frozen evaluation chose joint-half. Individual price-fitting errors and bracket/monotonicity flags never remove a game.","","| Period | Anchor / target | Games | Median absolute probability error | 95th percentile | Maximum |","|---|---|---:|---:|---:|---:|"]
    for split,rows in audit["independent_anchor_fit"].items():
        for arm,q in rows.items():
            out.append(f"| {split} | {arm} | {q['games']} | {100*q['median_absolute']:.2f} pp | {100*q['p95_absolute']:.2f} pp | {100*q['max_absolute']:.2f} pp |")
    out += ["", f"{audit['games']} games; {audit['evaluated_states']:,} states; {audit['simulation_paths']:,} evaluation/development simulation paths and {audit['fitting_paths']:,} fitting paths. Outside-bracket games: {audit['outside_bracket']}. Games with sampled >3pp nonmonotonic fitting reversals: {audit['games_with_reversals']}. These are Monte Carlo fitting flags, not outcome-based exclusions.", "",
        "For checkpoint-level numbers, first-OT/pending-FT diagnostics, availability-restricted sensitivity, calibration and every paired interval, see [summary.json](results/summary.json), [audit.json](results/audit.json) and [state_coverage.json](results/state_coverage.json). Historical execution prices and recorded event timestamps do not establish executable returns or feed latency. Reused historical seasons and sparse overtime states limit confirmation strength.", ""]
    (HERE/"evidence_tables.md").write_text("\n".join(out))


if __name__=="__main__":main()
