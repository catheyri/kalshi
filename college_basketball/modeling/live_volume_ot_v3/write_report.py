"""Publish the locked experiment, including regressions, without changing models."""
from settings import *
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def fmt(x, n=2):
    return f"{x:.{n}f}"


def signed(x, n=2):
    return f"{x:+.{n}f}"


def ci(x, n=3):
    return f"{signed(x['mean'],n)} [{signed(x['ci95'][0],n)}, {signed(x['ci95'][1],n)}]"


def main():
    verify_frozen()
    e = read(OUT / "evaluation.json")
    c = read(OUT / "calibration.json")
    a = read(OUT / "cause_audit.json")
    sel = read(OUT / "selection.json")
    cov = read(OUT / "coverage.json")
    ver = read(OUT / "final_verification.json")
    assert e["calibration_sha256"] == sha(OUT / "calibration.json")
    for p, h in c["files"].items():
        assert sha(ROOT / p) == h, p
    gs = e["groups"]
    fresh = gs["fresh_2026"]["slices"]
    ht = fresh["halftime"]
    ot25 = gs["fresh_ot_2025"]["slices"]["ot1_240"]
    ot26 = gs["fresh_ot_2026"]["slices"]["ot1_240"]

    def score(s, m, target="total", metric="bias"):
        return s["models"][m]["scores"]["final"][target][metric]

    def quantity(s, m, field, scope="regulation", metric="bias"):
        return s["models"][m]["quantities"][scope][field][metric]

    colors = {"v2": "#6b7280", "v3": "#2563eb", "actual": "#d97706"}
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )
    fig, ax = plt.subplots(2, 2, figsize=(13.6, 10.3))
    fields = ["fga", "turnovers", "oreb", "fta"]
    x = np.arange(len(fields))
    width = 0.34
    for j, m in enumerate(["v2", "v3"]):
        values = [quantity(ht, m, f) for f in fields]
        bars = ax[0, 0].bar(
            x + (j - 0.5) * width, values, width, color=colors[m], label=m.upper()
        )
        ax[0, 0].bar_label(
            bars, labels=[signed(v) for v in values], padding=3, fontsize=9
        )
    ax[0, 0].axhline(0, color="#374151", lw=0.8)
    ax[0, 0].set_xticks(x, ["FG attempts", "Turnovers", "Off. rebounds", "FT attempts"])
    ax[0, 0].set_ylabel("Predicted minus actual count")
    ax[0, 0].set_title(
        f"A. Regulation volume at halftime (n={cov['fresh_2026']['checkpoints']['halftime']['label_counts']['actual_stats_reg']})",
        loc="left",
        fontsize=11,
    )
    ax[0, 0].legend(frameon=False, ncol=2)
    ax[0, 0].set_ylim(-2.05, 1.52)

    keys = [
        "h1_10min",
        "halftime",
        "p2_900",
        "p2_600",
        "p2_300",
        "p2_120",
        "p2_60",
        "p2_30",
        "p2_15",
    ]
    x = np.arange(len(keys))
    for j, m in enumerate(["v2", "v3"]):
        vals = [fresh[k]["models"][m]["total_bias_interval"] for k in keys]
        means = np.array([v["mean"] for v in vals])
        err = np.array(
            [
                [v["mean"] - v["ci95"][0] for v in vals],
                [v["ci95"][1] - v["mean"] for v in vals],
            ]
        )
        ax[0, 1].errorbar(
            x + (j - 0.5) * 0.10,
            means,
            yerr=err,
            fmt="o-",
            ms=4,
            capsize=2,
            color=colors[m],
            label=m.upper(),
            lw=1.3,
        )
    ax[0, 1].axhline(0, color="#374151", lw=0.8)
    ax[0, 1].set_xticks(
        x, ["H1\n10m", "Half", "15m", "10m", "5m", "2m", "1m", "30s", "15s"]
    )
    ax[0, 1].set_xlabel("Checkpoint (second-half time remaining after halftime)")
    ax[0, 1].set_ylabel("Final-total bias, points (95% interval)")
    ax[0, 1].set_title(
        "B. Bias improves early; late underprediction remains", loc="left", fontsize=11
    )

    comparisons = [
        ("Halftime", ht),
        ("Last 2m, close", fresh["late_close"]),
        ("Fresh OT 2025", gs["fresh_ot_2025"]["overall"]),
        ("Fresh OT 2026", gs["fresh_ot_2026"]["overall"]),
    ]
    for i, (label, s) in enumerate(comparisons):
        v = s["paired"]["total"]["mae"]
        ax[1, 0].errorbar(
            v["mean"],
            i,
            xerr=[[v["mean"] - v["ci95"][0]], [v["ci95"][1] - v["mean"]]],
            fmt="o",
            capsize=4,
            color=colors["v3"],
        )
    ax[1, 0].axvline(0, color="#374151", lw=0.8)
    ax[1, 0].set_yticks(range(len(comparisons)), [p[0] for p in comparisons])
    ax[1, 0].invert_yaxis()
    ax[1, 0].set_xlabel(
        "V3 minus V2 mean absolute error, points\nLeft: better  |  Right: worse; 95% paired game intervals"
    )
    ax[1, 0].set_title("C. Accuracy gains are not uniform", loc="left", fontsize=11)

    x = np.arange(2)
    width = 0.24
    for j, m in enumerate(["v2", "v3", "actual"]):
        values = [
            100
            * s["models"]["v2" if m == "actual" else m]["ot"][
                "ot_actual" if m == "actual" else "ot_probability"
            ]
            for s in [ot25, ot26]
        ]
        bars = ax[1, 1].bar(
            x + (j - 1) * width,
            values,
            width,
            label="Observed" if m == "actual" else m.upper(),
            color=colors[m],
        )
        ax[1, 1].bar_label(
            bars, labels=[f"{v:.1f}%" for v in values], padding=3, fontsize=9
        )
    ax[1, 1].set_xticks(
        x, [f"Fresh 2025 (n={ot25['games']})", f"Fresh 2026 (n={ot26['games']})"]
    )
    ax[1, 1].set_ylabel("Probability of a second overtime (%)")
    ax[1, 1].set_ylim(0, 28)
    ax[1, 1].legend(frameon=False, ncol=3, loc="upper left")
    ax[1, 1].set_title(
        "D. Fixed first-OT checkpoint: 4 minutes left", loc="left", fontsize=11
    )
    fig.suptitle(
        "Shot volume improved; overtime changes do not justify promotion",
        fontsize=16,
        y=0.987,
        fontweight="bold",
    )
    fig.text(
        0.5,
        0.014,
        "Locked 2025 calibration → fresh historical evaluation. Sampling-adjusted game averages; defaults unchanged.\nOT samples are small. Full uncertainty, coverage and exclusions are documented in report.md.",
        ha="center",
        fontsize=9,
        color="#4b5563",
    )
    fig.tight_layout(rect=[0.01, 0.06, 0.99, 0.958], h_pad=3, w_pad=2)
    fig.savefig(OUT / "validation.png", dpi=170)
    fig.savefig(OUT / "validation.pdf")
    plt.close(fig)

    qrows = []
    for field, label in [
        ("fga", "Field-goal attempts"),
        ("fta", "Free-throw attempts"),
        ("turnovers", "Turnovers"),
        ("oreb", "Offensive rebounds"),
        ("ftm", "Made free throws"),
        ("fg_points", "Field-goal points"),
        ("box_exposure", "Box exposure proxy"),
    ]:
        qrows.append(
            f"| {label} | {fmt(quantity(ht,'v2',field,metric='actual'))} | {signed(quantity(ht,'v2',field))} | {signed(quantity(ht,'reference_only',field))} | {signed(quantity(ht,'v3',field))} |"
        )
    score_rows = []
    slices = [
        ("H1, 10 minutes left", fresh["h1_10min"]),
        ("Halftime", ht),
        ("H2, 10 minutes left", fresh["p2_600"]),
        ("Last 2 minutes, all margins", fresh["late_under2"]),
        ("Last 2 minutes, margin ≤8", fresh["late_close"]),
        ("Fresh 2025 OT, all checkpoints", gs["fresh_ot_2025"]["overall"]),
        ("Fresh 2026 OT, all checkpoints", gs["fresh_ot_2026"]["overall"]),
    ]
    for label, s in slices:
        score_rows.append(
            f"| {label} | {s['games']} | {signed(score(s,'v2'))} → {signed(score(s,'v3'))} | {fmt(score(s,'v2',metric='mae'))} → {fmt(score(s,'v3',metric='mae'))} | {fmt(score(s,'v2',metric='crps'),3)} → {fmt(score(s,'v3',metric='crps'),3)} |"
        )
    paired_rows = [
        f"| {label} | {ci(s['paired']['total']['mae'])} | {ci(s['paired']['total']['crps'])} |"
        for label, s in slices
    ]
    otrows = []
    for label, s in [
        ("Fresh 2025", ot25),
        ("Fresh 2026", ot26),
        (
            "Previously seen 2026 diagnostics",
            gs["diagnostic_ot_2026"]["slices"]["ot1_240"],
        ),
    ]:
        otrows.append(
            f"| {label} | {s['games']} | {100*s['models']['v2']['ot']['ot_probability']:.2f}% → {100*s['models']['v3']['ot']['ot_probability']:.2f}% | {100*s['models']['v3']['ot']['ot_actual']:.2f}% | {signed(score(s,'v2'))} → {signed(score(s,'v3'))} | {signed(quantity(s,'v2','points','period'))} → {signed(quantity(s,'v3','points','period'))} |"
        )
    coverage_rows = []
    for label, name in [
        ("2026 primary", "fresh_2026"),
        ("2025 OT holdout", "fresh_ot_2025"),
    ]:
        for k, v in cov[name]["checkpoints"].items():
            coverage_rows.append(
                f"| {label} | {k} | {v['games']} | {v['label_counts']['actual_stats_final']} | {v['max_seconds_after_target']:.0f} |"
            )
    ptable = []
    for phase, row in zip(c["phase_order"], c["parameters"]):
        ptable.append("| " + phase + " | " + " | ".join(f"{v:.5f}" for v in row) + " |")
    devtable = []
    for k, v in c["final_moments"].items():
        devtable.append(
            "| "
            + c["phase_order"][int(k)]
            + f" | {v['games']} | "
            + " | ".join(signed(x, 3) for x in v["residual"])
            + " |"
        )
    old = a["regulation_cohorts"]
    oldot = a["old_ot_sample"]
    text = f"""# Shot volume and overtime investigation

The shot-volume imbalance is substantially reduced in a separate V3 candidate. **The complete candidate is not recommended for promotion:** halftime accuracy improves modestly, but late-game and overtime mean absolute error worsen, and distribution-score improvements are uncertain. No defaults, V1 artifacts or V2 artifacts changed. Raw in-game efficiency updating remains off.

The previous claim of general overtime overprediction was based on two flawed evaluation selections. Those evaluations are corrected here. Lowering overtime probabilities to match the earlier samples would have been the wrong response.

![Fresh historical validation](results/validation.png)

## Causes and corrections

**Outcome-dependent game exclusion distorted the previous fresh sample.** Its selection excluded every game appearing in an earlier diagnostic state set, including tied-late and overtime examples. That disproportionately removed games which actually reached overtime. Overtime occurred in {100*a['season_2026_ot_rate']:.2f}% of all eligible 2026 games and {100*old['earlier_random']['observed_ot_rate']:.2f}% of the earlier random halftime sample, but only {100*old['previous_fresh']['observed_ot_rate']:.2f}% of the previous “fresh” sample. V2 predicted about 4.5% in both samples. The earlier 12% versus 8% already-in-OT comparison had a separate problem described below.

The previous fresh halftime total bias was {signed(old['previous_fresh']['old_total_bias'])} points, but its regulation-only bias was {signed(old['previous_fresh']['old_regulation_bias'])}. The other {fmt(old['previous_fresh']['old_total_bias']-old['previous_fresh']['old_regulation_bias'])} points came from the overtime contribution. For the earlier random sample, the corresponding final/regulation biases were {signed(old['earlier_random']['old_total_bias'])}/{signed(old['earlier_random']['old_regulation_bias'])}. Thus much of the apparent deterioration came from which outcomes were left in the sample.

**The old overtime-state selector used future game duration.** It chose one event uniformly across every overtime period in a completed game. In its 314-game cohort, 50 games reached a second overtime (15.92%), but the retrospectively chosen states left another overtime ahead in only 25 games (7.96%). Those are different targets; the latter is not a clean online checkpoint calibration test. This experiment uses fixed checkpoints in the first overtime, preserving games that continue to later periods. It does not discard real ties or cap overtime to match an observed rate.

**Tempo normalization changed between event-training bundles.** V1 used the mean pregame pace prior as its reference. The development season used a synthetic 70-possession prior, while the final bundle used 68.913. That silently shifted the event-rate scale. V3 uses observed training regulation pace: 68.320 for development and 68.068 for the final bundle. Both hazard scales are converted by 68.320/70 to preserve development units exactly. This lowers transferred event rates by about 1.2%; it is a normalization correction, not a claim that every team's true pace fell. Reference-only repair reduces fresh halftime regulation FGA bias from {signed(quantity(ht,'v2','fga'))} to {signed(quantity(ht,'reference_only','fga'))}, so it explains only part of the problem.

**Matching points, fouls and FTA alone left opposing component errors.** The previous model generated too many turnovers and too few offensive rebounds. These partly masked excess possession volume when looking only at shot attempts. V3 jointly calibrates turnovers, offensive rebounds, field-goal scoring, free-throw conversion and event rates, separately for each half and overtime. Regulation controls use regulation-only labels. Overtime no longer inherits the entire second-half calibration.

These are statistical component adjustments, not proof of a unique behavioral mechanism for each fitted coefficient. In particular, the overtime speed coefficient is a conditional hazard control and must not be read as a literal percentage increase in game pace.

## Fresh evaluation design

- Selected 800 2026 games absent from both prior random sample selections; 798 supply at least one usable regulation state and 794 supply halftime. These yield 6,380 regulation checkpoints. The 51 games with usable overtime states supply another 229 checkpoints.
- Retained 75 selected games previously seen only in tied-late/OT diagnostics. Removing them would repeat the outcome-selection error. This is a fresh random game sample, **not an untouched season**. Diagnostic forecasts in this investigation excluded these fresh-selected games before calibration locked.
- Corrected for the previous second sample's unequal exclusion probability: games that were eligible for its 500-of-4,736 draw receive inverse-retention weight {sel['inverse_second_sample_retention']:.6f}; other games receive weight 1. Reported primary averages use these weights. Unweighted halftime final bias is {signed(e['unweighted_fresh_halftime']['models']['v2']['scores']['final']['total']['bias'])} → {signed(e['unweighted_fresh_halftime']['models']['v3']['scores']['final']['total']['bias'])}, consistent with the main conclusion.
- Separately held out 100 2025 OT games absent from the earlier development set and all new calibration. Ninety supply at least one usable OT checkpoint (393 states). This is a by-game calibration holdout within 2025, using the 2024-trained event engine, not a fully chronological calibration split. The 2026 evaluation uses the 2024–2025-trained event engine.
- Fit only on 2025 development games: {c['final_moments']['0']['games']} first-half states, {c['final_moments']['1']['games']} halftime states and {c['final_moments']['2']['games']} first-OT states. Calibration locked at `{c['created_at_utc']}`; fresh results completed at `{e['created_at_utc']}`. No retuning after fresh results.
- Used 2,048 simulation paths per model/state and 1,500 paired game-bootstrap replicates. Repeated states are averaged within a game before aggregation and resampled together. Intervals describe game-sampling uncertainty, not parameter-training uncertainty; numerous slice intervals are descriptive and not multiplicity-adjusted. Maximum per-state total-mean Monte Carlo standard error was {e['max_total_mcse']:.3f} points.
- Fixed-clock states use only known score/control/shot-clock information. Where an exact live tick is unavailable, use the first eligible completed group within 20 seconds (at most half the target interval for the shortest targets). Ambiguous stretches are omitted locally; usable states from the game remain.
- Games without usable possession labels do not drive this evaluation: the inherited primary eligibility requires strict or estimated regulation possession counts. No score-only expansion was used to inflate coverage.

## Fresh regulation shot volume

Counts below are **both teams combined, from halftime through the end of regulation**, not full-game counts. Bias is prediction minus actual. Component labels are usable in {cov['fresh_2026']['checkpoints']['halftime']['label_counts']['actual_stats_reg']} halftime games; official score metrics retain all 794.

| Quantity | Actual mean | V2 bias | Reference-only bias | V3 bias |
|---|---:|---:|---:|---:|
{chr(10).join(qrows)}

The box exposure proxy is `FGA + 0.44 × FTA − OREB + turnovers`; it is a diagnostic count identity, **not exact reconstructed possessions**. V3 removes most of its excess. However, free throws remain underpredicted and worsen here: FTA bias {signed(quantity(ht,'v2','fta'))} → {signed(quantity(ht,'v3','fta'))}, made-FT bias {signed(quantity(ht,'v2','ftm'))} → {signed(quantity(ht,'v3','ftm'))}. Field-goal point bias falls from {signed(quantity(ht,'v2','fg_points'))} to {signed(quantity(ht,'v3','fg_points'))}. Remaining score underprediction is largely in free throws and overtime contribution, rather than excess field-goal attempts.

## Forecast accuracy and uncertainty

All totals include future overtime. Positive bias means overprediction. MAE is the absolute error of the **forecast mean**, so it is sensitive to the skewed overtime tail; CRPS evaluates the full distribution. Lower MAE and CRPS are better.

| State set | Games | Total bias V2 → V3 | Total MAE V2 → V3 | Total CRPS V2 → V3 |
|---|---:|---:|---:|---:|
{chr(10).join(score_rows)}

| State set | Paired MAE change [95% interval] | Paired CRPS change [95% interval] |
|---|---:|---:|
{chr(10).join(paired_rows)}

At halftime, V3 final-total bias has a 95% interval of [{ht['models']['v3']['total_bias_interval']['ci95'][0]:+.2f}, {ht['models']['v3']['total_bias_interval']['ci95'][1]:+.2f}] points. Regulation score bias is {signed(quantity(ht,'v2','points'))} → {signed(quantity(ht,'v3','points'))}. The reference-only variant's final-total bias/MAE/CRPS is {signed(score(ht,'reference_only'))}/{fmt(score(ht,'reference_only',metric='mae'))}/{fmt(score(ht,'reference_only',metric='crps'),3)}; the full candidate is not uniformly better than that smaller repair either.

Spread performance is nearly unchanged, with small regressions: halftime margin MAE {fmt(score(ht,'v2','margin','mae'),3)} → {fmt(score(ht,'v3','margin','mae'),3)} and CRPS {fmt(score(ht,'v2','margin','crps'),3)} → {fmt(score(ht,'v3','margin','crps'),3)}. Close-game last-two-minute margin MAE is {fmt(score(fresh['late_close'],'v2','margin','mae'),3)} → {fmt(score(fresh['late_close'],'v3','margin','mae'),3)}.

The average across all primary regulation checkpoints has final-total bias {signed(score(gs['fresh_2026']['overall'],'v2'))} → {signed(score(gs['fresh_2026']['overall'],'v3'))}. V2's nearly zero overall mean hides positive early and negative late errors. Neither this aggregate nor V3's improvements at halftime establish calibration everywhere. Nominal 90% halftime interval coverage is {100*ht['models']['v2']['scores']['final']['total']['coverage90']:.1f}% → {100*ht['models']['v3']['scores']['final']['total']['coverage90']:.1f}%; it is somewhat conservative, not newly proven calibrated. Synthetic half-point thresholds support the saved Brier checks; these are not historical market odds or a profitability test.

## Overtime: the revised conclusion

At four minutes remaining in the **first** overtime:

| Cohort | Games | Second-OT probability V2 → V3 | Observed | Final-total bias V2 → V3 | Remaining first-OT points bias V2 → V3 |
|---|---:|---:|---:|---:|---:|
{chr(10).join(otrows)}

The old general overprediction conclusion does not survive the corrected sampling. Fresh cohorts actually have more repeat overtime than either model predicts, with substantial sampling uncertainty. V3's predicted-minus-observed second-OT rate has 95% intervals of [{100*ot25['models']['v3']['ot_bias_interval']['ci95'][0]:+.1f}, {100*ot25['models']['v3']['ot_bias_interval']['ci95'][1]:+.1f}] percentage points (2025) and [{100*ot26['models']['v3']['ot_bias_interval']['ci95'][0]:+.1f}, {100*ot26['models']['v3']['ot_bias_interval']['ci95'][1]:+.1f}] (2026). Both include zero. The previously seen diagnostic cohort is supporting evidence only, not fresh validation.

**V3's near-zero four-minute final-total bias is partly cancellation.** On the fresh 2025 holdout, it overpredicts remaining first-OT scoring by {quantity(ot25,'v3','points','period'):.2f} points while underpredicting the extra-period contribution. The same pattern appears in the small fresh 2026 OT cohort. Across all fresh 2025 OT checkpoints, total MAE rises by {gs['fresh_ot_2025']['overall']['paired']['total']['mae']['mean']:.3f} points, with a positive paired interval. CRPS is essentially unchanged within uncertainty. A smaller signed error does not establish a better distribution, and these results do not justify promoting the OT recalibration.

## Implementation and calibration

The candidate is isolated in `simulator_v3.py` and `transition_kernel.py`. The original V2 kernel is separately instrumented to measure regulation, current-period and full-game attempts, points, free throws, turnovers and rebounds. Identity controls reproduce V2 draws exactly. Legal possession, shot-clock, bonus and overtime transitions are inherited unchanged.

V3 has separate first-half, second-half and OT controls. The first four controls retain V2's late-clock taper (full effect at five minutes, identity by two minutes; first-half controls remain active). Turnover, rebound and FT-conversion controls operate throughout their phase. Known pending player FT probabilities and observed penalty queues are preserved; conversion calibration applies only to future generated awards. Raw efficiency updating is off throughout.

| Phase | Common foul | Shooting foul | Event speed | FG logit | Turnover | OREB logit | FT logit |
|---|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(ptable)}

An initial seven-control OT fit was poorly identified because common and shooting fouls often both lead to two bonus FTs. Before fresh evaluation, OT was constrained to a shared foul multiplier, a fixed V2 field-goal logit, and five fitted moments (FTA, FGA, TO, OREB, FTM). Points and foul counts remain checks. This reduced the local sensitivity-matrix condition number from roughly 1,000–1,400 to about 4.3–4.6. The superseded unconstrained calibration is archived, never selected using fresh results.

Development component residuals, for transparency rather than evidence of generalization:

| Phase | Games | Points | FTA | FGA | Fouls | Turnovers | OREB | FTM |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(devtable)}

## Data quality, coverage and checks

Raw FGA and FTA matched independently verified team box totals for all 1,464 selected 2025 source games and all 2,112 selected 2026 source games inspected. A handful of primitive scoring labels were incomplete (11 prepared states); official scoreboard totals remain scoring truth. Invalid period-component labels are omitted locally, without discarding official score forecasts. Complete per-game selection and state provenance remain in the saved artifacts.

| Sample | Checkpoint | Usable games | Final component labels | Maximum seconds after target |
|---|---|---:|---:|---:|
{chr(10).join(coverage_rows)}

Coverage at the last 15 seconds is lower than at halftime; uncertain control/bonus and absent eligible states still limit those conclusions. The selected 2025 OT holdout has 90/100 games usable somewhere and 79/100 at the four-minute checkpoint. We keep the reliable stretches and do not claim uniform coverage of every game state.

Verification passed: 30 existing legal-engine tests; nine instrumentation/reference/sample checks; six candidate identity/isolation checks; and {len(ver['checked_states'])} final fitted-state checks spanning {ver['checked_paths']:,} simulation paths. Checks cover score-component conservation, attempts versus makes, legal completed scores, raw-efficiency-off behavior, public API metadata, exact identity replay, and preservation of known pending shooter probabilities. All pre-evaluation parameter/code/data hashes and frozen V1/V2 artifact hashes still match.

## Decision and remaining work

Keep defaults unchanged. Retain the corrected evaluator, observed-pace reference and component instrumentation for subsequent research. V3 is an opt-in experiment, not a promoted model.

The next useful development work is conditional free-throw generation/conversion and the repeat-OT tail, evaluated at fixed causal checkpoints. A future candidate should separate late intentional fouls and shooter selection from ordinary FT conversion and test current-period scoring separately from extra-period probability. It should be developed using the training data and tested on another new holdout; the fresh games reported here are now evaluation history, not reusable untouched validation.

Future technical/flagrant generation is still not modeled, although known pending special penalties are supported. Aggregate FT conversion controls are not player-specific future shooter selection. Those limitations, late-state coverage and small OT samples remain material for live totals. No prospective evaluation or automation was created.

## Artifacts

- [Protocol](protocol.json), [selection and weights](results/selection.json), [coverage](results/coverage.json)
- [Cause audit](results/cause_audit.json), [locked calibration](results/calibration.json), [fresh evaluation](results/evaluation.json)
- [Final verification](results/final_verification.json), [artifact manifest](results/artifact_manifest.json)
- [PNG plot](results/validation.png), [PDF plot](results/validation.pdf)
- State and prediction caches: `college_basketball/data/modeling/live_volume_ot_v3/`

The comparison baseline in this report is the previous **V2 candidate**. V1 remains the unchanged existing default.
"""
    (HERE / "report.md").write_text(text)
    paths = sorted(
        [
            p
            for p in HERE.rglob("*")
            if p.is_file()
            and "__pycache__" not in p.parts
            and p.name != "artifact_manifest.json"
        ]
    )
    paths += [
        DATA / "states.json",
        DATA / "diagnostic_simulations.json",
        DATA / "evaluation_simulations.json",
        DATA / "rule_tests.log",
    ]
    write(
        OUT / "artifact_manifest.json",
        dict(
            created_at_utc=now(),
            files={str(p.relative_to(ROOT)): sha(p) for p in paths},
            calibration_sha256=sha(OUT / "calibration.json"),
            defaults_changed=False,
            promotion="not recommended; fresh late/OT absolute-error regressions and uncertain CRPS gains",
        ),
    )
    verify_frozen()
    print("Wrote report, PNG/PDF validation figure and artifact manifest")


if __name__ == "__main__":
    main()
