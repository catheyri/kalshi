"""Summarize the locked diagnosis and fresh-period comparison without refitting."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from data import ROOT, sha, write_json


def main():
    result = HERE / "results"
    d = json.loads((result / "diagnosis.json").read_text())
    development = json.loads((result / "development.json").read_text())
    f = json.loads((result / "fresh_comparison.json").read_text())
    protocol = json.loads((result / "protocol.json").read_text())
    b = f["baseline"]["scores"]["regulation_home_margin"]
    v = f["fixed"]["scores"]["regulation_home_margin"]
    comparison = f["margin_comparison"]
    conference = f["slices"]["conference_home"]
    cb = conference["baseline"]["regulation_home_margin"]
    cv = conference["fixed"]["regulation_home_margin"]
    ci = conference["margin_comparison"]["mae_change"]
    decision = {
        "default_model": "efficiency_v0",
        "candidate_status": "not_promoted",
        "fresh_comparison_sha256": sha(result / "fresh_comparison.json"),
        "protocol_sha256": sha(result / "protocol.json"),
        "reason": "Absolute aggregate bias decreased only slightly; aggregate margin MAE increased, failing the locked no-MAE-increase condition. Conference slice improved, different-conference slice worsened.",
        "next_experiment": "Freeze a conference-specific application while preserving v0 elsewhere, then compare on later data. This combination has not been evaluated as an untouched candidate.",
        "next_period_not_yet_available": "January-March 2027 conference play",
    }
    write_json(result / "decision.json", decision)
    lines = [
        "# Home-margin bias: diagnosis and fresh-period test",
        "",
        "**The main identified cause is model confounding: shrunken team ratings let nonconference scheduling inflate the home-court coefficient.** "
        "The structural candidate improves same-conference home forecasts on fresh data, but does not improve the aggregate result enough to meet its locked promotion rule. **The original model remains the default.**",
        "",
        "## Where the original +1.31 points came from",
        "",
        "On the 5,713 previously evaluated 2026 games with usable possessions, the exact decomposition is:",
        "",
        "| Component | Mean margin error, predicted minus actual |",
        "|---|---:|",
        f"| Efficiency error using each team’s actual exposure | {d['2026']['decomposition']['conditional_efficiency']:+.3f} points |",
        f"| Predicted pace versus actual mean pace | {d['2026']['decomposition']['pace_conversion']:+.3f} points |",
        f"| Assigning equal predicted possessions to both teams | {d['2026']['decomposition']['equal_possession_assumption']:+.3f} points |",
        f"| Sum on the exposure-usable population | {sum(d['2026']['decomposition'].values()):+.3f} points |",
        "",
        "The original +1.313-point figure includes all 5,752 score-reconciled games, including 39 without usable exposures. "
        "The conversion from pace to scores does not explain the error. Same-conference home games had +2.022 points of bias; "
        "different-conference home games +0.489; neutral-site games −0.162. January was particularly affected at +2.801.",
        "",
        "The fitted home adjustment averaged **8.498 points in different-conference home games**. Strong teams disproportionately host weaker opponents in those games. "
        "Shrinking the team effects leaves some of that ability gap unexplained, so the common venue coefficient absorbs it. "
        "Later, in more balanced same-conference schedules, that inflated coefficient persists: the mean home contribution was 4.468 points, "
        "while observed home margin was 2.548 and predicted team-strength margin without venue was only 0.101.",
        "",
        "The mechanism is reproducible on fixed outcomes. In the 2026 end fit, reducing the team penalty from 8 to 0.01 lowers the venue log coefficient "
        f"from {d['end_of_season_venue_by_penalty']['2026']['8']:.5f} to {d['end_of_season_venue_by_penalty']['2026']['0.01']:.5f}. "
        f"The independent reciprocal-fixture estimate is {d['paired_venue_by_season']['2026']['mean']:.5f} from {d['paired_venue_by_season']['2026']['n']:,} pairs. "
        "This does not establish a causal crowd/travel effect, but it is strong evidence of a regularization/scheduling problem in the fitted venue term.",
        "",
        "## Data checks",
        "",
        "There were **zero schedule-versus-ESPN-box score or side mismatches** in the checked 2026 completed games. "
        "The home-margin bias remains +1.532 points in the 4,979 in-scope games played at the listed home arena; ambiguous arena labels do not drive it. "
        "There are 73 nonneutral games at neither listed primary arena and six neutral-designated games at a listed team arena; these flags were retained, not automatically recoded.",
        "",
        "Ten NCAA provider aggregate team boxes undercounted by two points. Every one corresponds to a wrong-basket event. "
        "The stored reconstruction correctly credits those points, and all affected reconstructed scores match their ESPN boxes and schedules. "
        "Our efficiency targets use reconciled schedule period scores rather than the defective aggregate column. The discrepancies therefore do not cause this bias.",
        "",
        "## Fix tested",
        "",
        "Estimate venue from strict reciprocal home-and-away fixtures, where stable offense/defense differences cancel in paired log-PPP ratios. "
        "Pool previous-season pairs with current pairs only after both games clear the existing two-day observation cutoff. "
        "Hold that coefficient fixed while refitting the regularized team effects, and give different-conference home/away scheduling a separate signed term. "
        "The other selected model settings and the pace model stay unchanged.",
        "",
        "Venue correction alone underpredicted different-conference home margins by more than four points in development. "
        "The separate scheduling term is therefore necessary for this candidate. Selection used the smallest absolute 2025 margin bias with a lower margin MAE than v0; "
        "2026 was already examined and is reported as development evidence.",
        "",
        "| Development season | Old margin bias | Candidate margin bias | Candidate margin MAE |",
        "|---|---:|---:|---:|",
    ]
    for year in ["2025", "2026"]:
        r = development["paired_plus_nonconference"][year]["scores"][
            "regulation_home_margin"
        ]
        lines.append(
            f"| {year} | {d[year]['slices']['all']['margin_bias']:+.3f} | {r['bias']:+.3f} | {r['mae']:.3f} |"
        )
    lines += [
        "",
        f"The model and protocol were locked at **{protocol['locked_at_utc']}**, before any 2027 model outcomes were inspected. No model changes or substitutions followed the fresh comparison.",
        "",
        "## Fresh period: November 1–December 27, 2026",
        "",
        "This is the early part of the season ending in 2027. The unchanged possession reconstruction processed 2,761 completed schedule games with no processing errors. "
        "The model scope contains **2,234 conference-affiliated games**: 1,896 strict, 261 estimated and 77 with unavailable possession labels. "
        "All 2,234 have reconciled regulation scores and remain in score evaluation; the 77 missing-exposure games are not discarded. "
        "Both models receive identical chronological pace forecasts and validated prior-game player-minute shares.",
        "",
        "| Population | Games | Old margin bias | Candidate bias | Old margin MAE | Candidate MAE |",
        "|---|---:|---:|---:|---:|---:|",
        f"| All | {f['score_games']:,} | {b['bias']:+.3f} | {v['bias']:+.3f} | {b['mae']:.3f} | {v['mae']:.3f} |",
    ]
    for name, title in [
        ("conference_home", "Same-conference home"),
        ("nonconference_home", "Different-conference home"),
        ("neutral", "Neutral"),
    ]:
        s = f["slices"][name]
        a = s["baseline"]["regulation_home_margin"]
        z = s["fixed"]["regulation_home_margin"]
        lines.append(
            f"| {title} | {s['baseline']['games']:,} | {a['bias']:+.3f} | {z['bias']:+.3f} | {a['mae']:.3f} | {z['mae']:.3f} |"
        )
    lines += [
        "",
        f"For same-conference home games, MAE improves by **{cb['mae']-cv['mae']:.3f} points**, with a paired week-block 95% interval of "
        f"[{ -ci['high']:.3f}, {-ci['low']:.3f}] for the improvement. The bias falls from **{cb['bias']:+.3f} to {cv['bias']:+.3f}**. "
        "That independently supports the identified conference-bias mechanism. However, only 161 such games are available.",
        "",
        f"Across all games, candidate-minus-v0 margin MAE is **{comparison['mae_change']['estimate']:+.3f} points**, "
        f"95% interval [{comparison['mae_change']['low']:.3f}, {comparison['mae_change']['high']:.3f}]. "
        "The aggregate difference is inconclusive and its point estimate is worse. Different-conference home MAE also worsens; "
        "the conference gain does not justify replacing v0 everywhere. There are only nine calendar-week blocks, and repeated-team dependence is not fully captured by those intervals.",
        "",
        f"Strict-label PPP MAE is {f['baseline']['efficiency_strict']['mae']:.3f} versus {f['fixed']['efficiency_strict']['mae']:.3f} points per 100 possessions; "
        f"regulation-total MAE is {f['baseline']['scores']['regulation_total']['mae']:.3f} versus {f['fixed']['scores']['regulation_total']['mae']:.3f}. "
        "The change is targeted to margin/venue calibration, with almost no aggregate change to efficiency or total accuracy.",
        "",
        "## Decision and follow-up",
        "",
        "**Not promoted.** The candidate failed the locked requirement that aggregate margin MAE not increase. The v0 artifact and default prediction interface remain unchanged. "
        "The candidate and all fresh outcomes are saved for research; no global subtraction of 1.31 points was applied.",
        "",
        "The next candidate should apply conference-specific treatment while preserving the existing nonconference forecasts, then be locked before a later test period. "
        "That combination would be a new model selected after these results; reporting its score on this same period as untouched validation would be misleading. "
        "January–March 2027 conference play is the useful next test and is not yet available.",
        "",
        "All **25 tests pass** (14 original efficiency tests plus 11 fix/adapter/interface tests), including matched-fixture cancellation, fixed-venue independence from shrinkage, "
        "pair availability cutoffs, future-result isolation, interaction masking, period-score reconciliation, bootstrap bookkeeping and export/prediction parity. "
        "Frozen model/data hashes and the full fresh artifact inventory were checked. The historical three-season dataset, original v0 model and active pace work were preserved.",
        "",
        "See [implementation and reproduction](README.md), [diagnosis](results/diagnosis.json), [source audit](results/source_audit.json), "
        "[locked protocol](results/protocol.json), [fresh comparison](results/fresh_comparison.json) and [decision](results/decision.json).",
        "",
    ]
    (HERE / "report.md").write_text("\n".join(lines))
    print(HERE / "report.md")


if __name__ == "__main__":
    main()
