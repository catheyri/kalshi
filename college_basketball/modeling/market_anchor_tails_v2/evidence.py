"""Render frozen numerical results without choosing additional candidates."""
from experiment import *


def f(value,digits=5):return "—"if value is None else f"{value:.{digits}f}"


def ci(q,kind="game_ci95"):
    if q is None:return "—"
    return f"{q['change']:+.6f} [{q[kind][0]:+.6f}, {q[kind][1]:+.6f}]"


def main():
    anchor=read(OUT/"anchor_results.json");tails=read(OUT/"tail_results.json")
    selection=read(OUT/"anchor_selection_locked.json");lock=read(OUT/"all_choices_locked.json");params=read(OUT/"tail_parameters.json")
    labels={"test_mar_apr_2026":"Mar–Apr 2026 (200)","replication_2027":"Nov–Dec 2026 (600)","pooled":"Pooled (800)"}
    targets=[("winner","win_brier","winner"),("total","total_crps","joint"),("margin","margin_crps","joint")]
    lines=["# Strong-anchor and tail-calibration evidence","","Lower losses are better. Primary metrics average available pre-cutoff checkpoints within game, then games equally. The 4-minute checkpoint means the first reliable prefix between 4:20 and 4:00. All final-outcome forecasts still include late scoring and overtime.","",
        "## Development-selected anchors","","| Target | 50% | 75% | 100% | Selected |","|---|---:|---:|---:|---|"]
    for target,_,_ in targets:
        m=selection["development_metrics"][target]
        lines.append(f"| {target} | {f(m['50'])} | {f(m['75'])} | {f(m['100'])} | {selection['selected'][target]} |")
    lines += ["","## Reserved evaluation: all fixed anchor weights","","| Cohort | Target | 50% | 75% | 100% |","|---|---|---:|---:|---:|"]
    for split,label in labels.items():
        m=anchor["summaries"][split+"/primary"]["metrics"]
        for target,metric,family in targets:
            lines.append(f"| {label} | {target} | "+" | ".join(f(m[family+"_"+str(w)][metric])for w in [50,75,100])+" |")
    lines += ["","## Selected anchor versus incumbent 50%","","| Cohort | Target | Change [game 95% CI] | Change [week 95% CI] |","|---|---|---|---|"]
    for split,label in labels.items():
        for target,_,_ in targets:
            q=anchor["comparisons"][split+"/primary"][target]
            lines.append(f"| {label} | {target} | {ci(q)} | {ci(q,'week_ci95')} |")
    lines += ["","## Anchor checkpoint diagnostics","","| Checkpoint | Target | Incumbent | Selected | Selected − incumbent [game 95% CI] |","|---|---|---:|---:|---|"]
    for cp in CHECKPOINTS:
        key="pooled/"+cp;m=anchor["summaries"][key]["metrics"]
        for target,metric,family in targets:
            lines.append(f"| {cp} | {target} | {f(m[family+'_50'][metric])} | {f(m[selection['selected'][target]][metric])} | {ci(anchor['comparisons'][key][target])} |")
    lines += ["","## Tail family selection on later development games","","695 earlier games fit the calibrators; 305 later development games select the family. The anchor weight was selected on all 1,000 development games, so this is an inner calibration-validation split, not a new independent anchor holdout. All algorithms refit on development before evaluation.","","| Target | Native | Calibrated normal | Student-t | Skew-normal | Selected |","|---|---:|---:|---:|---:|---|"]
    for target,m in lock["tail_validation_scores"].items():
        lines.append(f"| {target} | "+" | ".join(f(m[x],7)for x in ["native","normal","student_t","skew_normal"])+f" | {lock['tail_selection'][target]} |")
    lines += ["","## Fitted residual parameters","","Normal, t and skew-normal share the same underlying continuous standardized-residual mean/SD. Legal-score truncation and rounding can make their resulting discrete moments differ. Shape parameters are fitted separately by target and phase.","","| Target | Phase | Residual mean | Residual SD | t df | Skew shape | Games |","|---|---|---:|---:|---:|---:|---:|"]
    for target,phases in params["training"].items():
        for ph,m in phases.items():lines.append(f"| {target} | {ph} | {f(m['location'],4)} | {f(m['scale'],4)} | {f(m['df'],3)} | {f(m['skew'],3)} | {m['games']} |")
    lines += ["","## Reserved evaluation: tail scores","","Each probability is scored on all eligible games at shared thresholds. Native is the selected-anchor simulator; incumbent is the old 50% simulator. No model receives its own easier tail events.","","| Cohort | Target / metric | Incumbent 50% | Native selected | Normal | Student-t | Skew-normal |","|---|---|---:|---:|---:|---:|---:|"]
    for split,label in labels.items():
        for target in ["total","margin"]:
            m=tails["summaries"][target+"/"+split+"/primary"]["metrics"]
            for metric in ["tail_brier","tail1_brier","tail_logloss","crps","line_brier"]:
                lines.append(f"| {label} | {target} / {metric} | "+" | ".join(f(m[k][metric],6)for k in ["incumbent","native","normal","student_t","skew_normal"])+" |")
    lines += ["","## Selected tail family: paired primary changes","","| Cohort | Target | Comparator | Change [game 95% CI] | Change [week 95% CI] |","|---|---|---|---|---|"]
    for split,label in labels.items():
        for target in ["total","margin"]:
            for against in ["native","normal","incumbent"]:
                q=tails["contrasts"][target+"/"+split+"/primary"][against]["tail_brier"]
                lines.append(f"| {label} | {target} | {against} | {ci(q)} | {ci(q,'week_ci95')} |")
    lines += ["","## Approximately 1% tail counts","","Counts refer to the selected-native baseline's rounded thresholds. The observed count bootstrap reflects game-sampling uncertainty, not a prediction interval for future games.","","| Target / checkpoint | Tail | Observed [95% game bootstrap] | Native expected | Normal expected | t expected | Skew expected |","|---|---|---|---:|---:|---:|---:|"]
    for target in ["total","margin"]:
        for cp in ["pregame","halftime","p2_240"]:
            m=tails["calibration_counts"][target][cp]
            for q in ["1","99"]:
                v=m["native"][q];lo,hi=v["observed_count_game_ci95"]
                lines.append(f"| {target} / {cp} | {'Lower'if q=='1'else'Upper'} | {v['observed']} [{lo:.0f}, {hi:.0f}] | "+" | ".join(f(m[k][q]["predicted"],1)for k in ["native","normal","student_t","skew_normal"])+" |")
    lines += ["","## Locked decision checks","","| Stage / target | Selected | Passes? | Failed checks |","|---|---|---|---|"]
    for stage,result in [("Anchor",anchor),("Tail",tails)]:
        for target,r in result["decisions"].items():
            fail=", ".join(k for k,v in r["checks"].items()if not v)or"None"
            lines.append(f"| {stage} / {target} | {r['selected']} | {'Yes'if r['passes']else'No'} | {fail} |")
    lines += ["","A tail calibration gain versus native does not by itself prove the non-normal shape beats an equally recalibrated normal. See the paired normal comparator. Passing research gates is separate from a runtime promotion record; marginal calibration does not establish a joint total/spread distribution or executable trading returns.",""]
    (HERE/"evidence_tables.md").write_text("\n".join(lines))


if __name__=="__main__":main()
