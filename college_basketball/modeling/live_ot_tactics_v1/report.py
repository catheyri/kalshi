"""Render the fixed historical comparison and its decision."""
from context import *
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

LABELS={"default":"Current default","tempo":"Tempo only","tactics":"Margin repair only","combined":"Margin repair + tempo","clock_combined":"Clock + margin + tempo"}


def main():
    result=read(OUT/"evaluation.json");groups=result["groups"];decision=read(OUT/"decision.json")
    dev=read(OUT/"selected_development.json");prep=read(OUT/"preparation.json")
    secondary=read(OUT/"secondary_decision.json")
    market=read(OUT/"market_anchor_audit.json")["results"]["all561"]
    fresh=groups["fresh"]["overall"];ht=groups["fresh"]["slices"]["halftime"]
    late=groups["fresh"]["slices"]["late_close"];ot=groups["overtime"]["overall"]
    repeat=groups["regression_repeat"]["slices"]["halftime"]
    earlier=groups["regression_fresh"]["slices"]["halftime"]
    def sc(g,n,target="total",metric="crps"):return g["models"][n]["scores"][target][metric]
    def fmt(x,n=3):return f"{x:.{n}f}"
    def signed(x,n=3):return f"{x:+.{n}f}"
    def ci(x,n=4):return f"{x['mean']:+.{n}f} [{x['ci95'][0]:+.{n}f}, {x['ci95'][1]:+.{n}f}]"
    rows=[]
    for name in LABELS:
        m=fresh["models"][name];o=ht["models"][name]["ot"]
        rows.append(f"| {LABELS[name]} | {sc(fresh,name):.4f} | {sc(fresh,name,metric='mae'):.4f} | {sc(fresh,name,'margin'):.4f} | {sc(ht,name,metric='bias'):+.3f} | {100*o['ot_probability']:.2f}% |")
    score_table="\n".join(rows)
    rows=[]
    for label,g in [("New primary, all regulation states",fresh),("New primary, halftime",ht),("New primary, close final two minutes",late),("First overtime (reused diagnostics)",ot),("Earlier high-OT cohort, halftime",repeat),("Earlier low-OT cohort, halftime",earlier)]:
        d=g["paired"]["combined-default"]
        rows.append(f"| {label} | {g['games']} / {g['states']} | {ci(d['total']['crps'])} | {ci(d['margin']['crps'])} | {ci(d['ot_brier'],6)} |")
    paired_table="\n".join(rows)
    rows=[]
    for label,g in [("New sample",ht),("Earlier high-OT cohort",repeat),("Earlier low-OT cohort",earlier)]:
        for name in ["default","tempo","combined","clock_combined"]:
            m=g["models"][name];o=m["ot"]
            # Official score labels on the same complete cohort. Raw component
            # labels can be locally unavailable and must not change the denominator.
            reg=sc(g,name,metric="bias")-(o["ot_points_expected"]-o["ot_points_actual"])
            rows.append(f"| {label} / {LABELS[name]} | {100*o['ot_probability']:.2f}% / {100*o['ot_actual']:.2f}% | {o['points_per_entry']:.2f} / {o['actual_points_per_entry']:.2f} | {reg:+.3f} | {o['ot_points_expected']-o['ot_points_actual']:+.3f} | {sc(g,name,metric='bias'):+.3f} |")
    decomposition_table="\n".join(rows)
    rows=[]
    for label,g in [("Fresh all",fresh),("Fresh halftime",ht),("Fresh late close",late),("First overtime",ot)]:
        for comp in ["combined-tempo","clock_combined-tempo"]:
            d=g["paired"][comp]
            rows.append(f"| {label} / {comp} | {ci(d['total']['crps'])} | {ci(d['margin']['crps'])} | {ci(d['ot_brier'],6)} |")
    incremental_table="\n".join(rows)
    failed=[k for k,v in decision["checks"].items() if not v["passed"]]
    secondary_failed=[k for k,v in secondary["checks"].items() if not v["passed"]]
    gate_table="\n".join(f"| {k} | {'PASS' if v['passed'] else 'FAIL'} | {str(v.get('observed','verified'))} |" for k,v in decision["checks"].items())
    # Static scientific figure, exported alongside the report.
    fig,axes=plt.subplots(2,2,figsize=(13,9),layout="constrained")
    choices=[("Fresh all",fresh),("Fresh halftime",ht),("Late close",late),("First OT",ot)]
    for ax,target in zip(axes[0],["total","margin"]):
        for offset,comp,color,label in [(-.12,"combined-default","#137c66","Selected repair + tempo"),(.12,"clock_combined-default","#bc6c25","Clock extension + tempo")]:
            y=np.arange(len(choices))+offset
            ds=[g["paired"][comp][target]["crps"] for _,g in choices]
            means=np.array([d["mean"] for d in ds]);low=np.array([d["ci95"][0] for d in ds]);high=np.array([d["ci95"][1] for d in ds])
            ax.errorbar(means,y,xerr=np.array([means-low,high-means]),fmt="o",color=color,label=label,capsize=3)
        ax.axvline(0,color="#777",lw=1);ax.set_yticks(np.arange(len(choices)),[x[0] for x in choices]);ax.set_ylim(len(choices)-.5,-.9)
        ax.set_title(target.capitalize()+" CRPS change vs default");ax.set_xlabel("Lower is better; paired 95% game-bootstrap interval")
        ax.legend(fontsize=8)
    ax=axes[1,0];cohorts=[("New sample",ht),("Earlier high-OT",repeat),("Earlier low-OT",earlier)]
    for i,(label,g) in enumerate(cohorts):
        for dx,n,color in [(-.23,"default","#777777"),(0,"combined","#137c66"),(.23,"clock_combined","#bc6c25")]:
            ax.bar(i+dx,100*g["models"][n]["ot"]["ot_probability"],width=.22,color=color,label=LABELS[n] if i==0 else None)
        obs=100*g["models"]["default"]["ot"]["ot_actual"]
        ax.plot([i-.34,i+.34],[obs,obs],color="black",lw=2,label="Observed" if i==0 else None)
    ax.set_xticks(range(3),[x[0] for x in cohorts]);ax.set_ylabel("Overtime probability at halftime (%)");ax.legend(fontsize=8)
    ax=axes[1,1]
    for dx,n,color in [(-.23,"default","#777777"),(0,"combined","#137c66"),(.23,"clock_combined","#bc6c25")]:
        ax.bar(np.arange(3)+dx,[sc(g,n,metric="bias") for _,g in cohorts],width=.22,color=color,label=LABELS[n])
    ax.axhline(0,color="black",lw=1);ax.set_xticks(range(3),[x[0] for x in cohorts]);ax.set_ylabel("Halftime final-total bias (points)");ax.legend(fontsize=8)
    fig.suptitle("Overtime-entry repair with current combined priors",fontsize=16)
    fig.savefig(OUT/"validation.png",dpi=180);fig.savefig(OUT/"validation.pdf");plt.close(fig)
    text=f'''# Overtime-entry repair and tempo correction

**The selected repair {'passes' if decision['eligible_for_promotion'] else 'does not pass'} the predeclared promotion rules.** {'Eligible for a separately verified default integration.' if decision['eligible_for_promotion'] else 'Defaults remain unchanged.'} Failed checks: {', '.join(failed) if failed else 'none'}. This experiment separates improvements to overtime-generating behavior from proof that aggregate overtime bias has been eliminated.

## Cause and implementation

The existing event engine pools an offense trailing by 1, 2 or 3 points into one margin bin, and likewise pools leads of 1–3. Historical shot choice differs sharply across those situations. In all archived 2024–2026 shots during the last 15 seconds, 77.1% of attempts down 3 were threes, versus 44.0% down 2 and 31.1% down 1. These are descriptive counts; fitted candidate tables use **2024–2025 only**. Exact-margin hazards and conversion probabilities are partially pooled toward the original parent (120 exposure-seconds and 200 shots), limited to the last 120 seconds of H2/OT. All other cells, foul/bonus rules, latent uncertainty and calibration remain unchanged.

A second gap is final-possession timing. The former last-15-second bin cannot represent waiting until close to the buzzer. The clock extension splits it into ≤3, 3–7 and 7–15 seconds, only for margins −3 through +3. Its held-out 2026 event log loss improves 0.62857 → 0.58191 in those cells. This supports the behavioral distinction, but better event likelihood need not produce a better full-game score distribution.

In the already-inspected 2026 development halftime sample, the tempo-only engine predicts 4.60% overtime against 6.45% observed, while conditional overtime points are 23.89 predicted versus 23.61 observed. The exact-margin repair raises entry probability to 4.91%; the clock extension raises it to 5.21%. The missing contribution is predominantly entry probability in that cohort. These conditional means are descriptive; predicted OT paths and observed OT games need not be the same mix of matchups.

Neither repair forces ties, caps overtime, adds score offsets or multiplies overtime probability after simulation. Each overtime still follows a legally tied completed period. Pending free throws, team fouls and repeated overtime retain the original transition rules.

## Selection and fresh validation

The first protocol reserved 800 random 2027 games outside both earlier primary cohorts. A documented pre-evaluation amendment added the clock development candidate after inspecting training timing and the first development comparison. No reserved-sample accuracy was scored before the final candidate lock. Development compared 2,944 previously inspected 2026 states; its fixed combined total/margin CRPS rule selected **{dev['selected']}**, the full exact-margin repair. The clock extension was declared as a secondary diagnostic before fresh scoring; it cannot replace the primary candidate based on fresh ranking.

There are {prep['states']:,} evaluated states: {fresh['states']:,} primary regulation checkpoints across {fresh['games']} new games, pending-FT slices, two earlier 499-game halftime regression cohorts, and fixed first-OT diagnostics from {ot['games']} games. Forty-seven new-primary selections appeared in prior OT-only diagnostics. They were retained to avoid excluding overtime outcomes. The dedicated OT cohort is reused; the new sample is fresh to primary replay, **not a pristine season or entirely untouched set of games**.

All arms use current chronological richer-pace / conference-only-efficiency priors, with the existing two-day lag. All 865 newly replayed games reconcile FGA/FTA. Nineteen states have a primitive scoring-sum discrepancy; official independently crosschecked final scores remain the scoring labels. Local unusable checkpoints are skipped without discarding otherwise usable game stretches.

Use 2,048 paths per regulation state and 4,096 in first OT, with matched seeds. Metrics average checkpoints within games before 2,500 paired game-bootstrap resamples. Intervals measure game-sampling uncertainty, not training uncertainty; slices are exploratory and not multiplicity-adjusted. Diagnostic OT log loss floors simulated probabilities at half a path; the promotion rule uses OT Brier instead. Synthetic lines are common across arms, not historical market prices. Higher final-total bias means overprediction.

## Fresh primary comparison

| Model | Total CRPS | Total MAE | Margin CRPS | Halftime final-total bias | Halftime OT probability |
|---|---:|---:|---:|---:|---:|
{score_table}

Observed halftime OT frequency is **{100*ht['models']['default']['ot']['ot_actual']:.2f}%**. Lower CRPS/MAE is better. The clock extension is a secondary diagnostic, irrespective of its ranking.

| Population | Games / states | Selected repair + tempo: total CRPS change [95% CI] | Margin CRPS change | OT Brier change |
|---|---:|---:|---:|---:|
{paired_table}

## What the repair adds beyond tempo alone

| Population / comparison | Total CRPS change [95% CI] | Margin CRPS change | OT Brier change |
|---|---:|---:|---:|
{incremental_table}

These comparisons separate the tactical repair from the previously demonstrated tempo effect. A combined-model gain alone does not establish that every component helps. Exact-margin-only and tempo-only arms are retained in the full results.

The clock extension has a real but limited late-state signal: close-late total CRPS changes {sc(late,'tempo'):.4f} → {sc(late,'clock_combined'):.4f} versus tempo alone, and OT Brier changes {late['models']['tempo']['ot']['ot_brier']:.6f} → {late['models']['clock_combined']['ot']['ot_brier']:.6f}. Both paired intervals exclude zero narrowly in these exploratory comparisons. However, fresh halftime total CRPS worsens {sc(ht,'tempo'):.4f} → {sc(ht,'clock_combined'):.4f}, and the full-game improvement versus default is uncertain. The selected margin repair also worsens halftime CRPS versus tempo alone despite improving late-state CRPS.

Mean absolute error tells a different part of the story: close-late total MAE rises {sc(late,'tempo',metric='mae'):.3f} → {sc(late,'clock_combined',metric='mae'):.3f}, and first-OT total MAE rises {sc(ot,'tempo',metric='mae'):.3f} → {sc(ot,'clock_combined',metric='mae'):.3f}. Moving more mass into the OT tail can improve probability scores and reduce signed bias without improving the forecast mean's absolute error. These changes were not hidden by the promotion safeguards. A late-state-only application or recalibration after the behavioral repair would be a separate hypothesis; no post-result routing was introduced here.

## Entry probability versus overtime scoring

At halftime, final-total bias is the sum of regulation-point bias and OT-contribution bias. These components use official score labels on the identical cohort; raw event-component labels have occasional local gaps and are not used to change the denominator. “Points per entry” includes any subsequent overtime periods. Ratios below are aggregate expected points divided by aggregate entry probability, and observed OT points divided by observed OT frequency.

| Cohort / model | OT predicted / observed | Points per entry: predicted / observed | Regulation bias | OT-contribution bias | Final bias |
|---|---:|---:|---:|---:|---:|
{decomposition_table}

The earlier near-zero final bias depended partly on regulation and OT errors canceling. Repairing one component does not guarantee the aggregate becomes more accurate in every random cohort. The promotion rule continues to test final totals; it was not relaxed after inspecting these results. Full OT calibration and contribution-bias bootstrap intervals are saved in `results/evaluation.json`.

## Different distributions for different targets

Target-specific distributions are explicitly supported as a research direction. The current evidence favors testing skew-normal **regulation totals** and Student-t **regulation margins** as separate marginal choices. The previously evaluated hybrid already does this; a shared family is not required.

Win probability needs a separate scoring objective: calibration, Brier/log loss and favorite/underdog slices. It must agree with the probability that the **final** margin is positive. The earlier tail study used regulation outcomes; a regulation tie needs an overtime winner, so its margin CDF alone is not a final moneyline model. A separately calibrated win head can be useful, but it should be reconciled with the final-margin distribution before one coherent score sampler prices spreads and joint events. Extreme-margin calibration does not automatically improve the near-zero probability relevant to winners.

Final totals also include OT and should be checked separately from regulation totals. This study changes legal event behavior only; it does not apply a fitted pregame tail family to live conditional outcomes or change any distribution default.

## Market anchoring is a separate prior intervention

The current default pregame model has **no market-price regression or blend**. Its regularization is toward statistical team/population priors. The other agent's [market-anchor experiment](../../kalshi/analysis/edge_research/LIVE_FINDINGS.md) instead changes home/away PPP in opposite directions, preserving their sum and pace, until pregame simulated win probability approximately matches the observed pregame market probability. Its reported winner-Brier gain is a separate finding, not a change already present in these priors.

After the user supplied that experiment during this run, a read-only audit of its saved forecasts found {market['observed_ot_games']} OT games among {market['games']} ({100*market['observed_rate']:.2f}%). Predicted OT probability changes {100*market['original_probability']:.2f}% → {100*market['anchored_probability']:.2f}%; OT Brier changes {market['original_brier']:.6f} → {market['anchored_brier']:.6f}, paired change {ci(market['brier_change'],6)}. Anchoring improves winner prediction in that experiment, but does not demonstrate an OT repair. The sample is previously inspected 2026 market overlap, separate from the fresh 2027 test here. No current-run priors, parameters or selection changed in response. A market-anchor × tactical/tempo interaction remains untested.

## Promotion checks and verification

| Check | Result | Observed |
|---|---|---|
{gate_table}

The secondary clock extension {'passes all the same numerical gates' if secondary['passes_same_numerical_gates'] else 'also fails numerical gates: '+', '.join(secondary_failed)}. It remains a diagnostic arm; the locked development choice was not switched after fresh results. Full checks are in `results/secondary_decision.json`.

Sixteen tests cover exact parent replay identity, clock/margin lookup boundaries, localized fitted changes, legal completed paths, score conservation, repeated-OT rules future-label isolation, scoring/decomposition identity, and rejection of candidates that fail critical promotion safeguards. Verification checks immutable prior experiments, 2024–2025-only fitting, current-prior identities, fresh/previous-primary disjointness and all locked execution hashes. Large derived replay/fit files remain under ignored `data/modeling/live_ot_tactics_v1/`; source, protocols, compact results and plots are retained in this folder.

Reproduction order: `lock.py`, `fit.py`, `build_kernel.py`, `prepare_states.py`, `develop.py`, documented clock amendment, `clock_fit.py`, `develop_clock.py`, candidate lock, `verify.py`, `run_evaluation.py`, `decision.py`, `report.py`. Existing protocols and evidence are frozen; do not overwrite them. The amendment and candidate lock are part of the run, not optional post-result decisions.

![Historical validation](results/validation.png)
'''
    (HERE/"report.md").write_text(text)
    print("Report and plots written",flush=True)


if __name__=="__main__":main()
