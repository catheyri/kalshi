"""Compare every previously tested game and preserve targeted failure evidence.

This is an audit, not an input to reconstruction or eligibility. An unsatisfied
control path is deliberately not classified as a confirmed source-data error.
"""

from collections import Counter
import json
from pathlib import Path

import duckdb

from validate import read_rows, save, sha

HERE = Path(__file__).parent
ROOT = HERE.parent

# Targeted cases inspected during development, not a random accuracy estimate.
# Each tuple: game, period, first/last raw play, diagnosis, interpretation.
CASES = [
    ("401597171", 2, 400, 413, "reconstruction_gap",
     "Vanderbilt technical carries a statistical team turnover while Vanderbilt remains entitled to its ordinary FTs. NCAA Section 4 A.R. 12 distinguishes this from a live transfer."),
    ("401600346", 2, 0, 0, "reconstruction_gap",
     "Purdue keeps the ball after Michigan's flagrant penalty at 18:57. Retained-ball FTs cannot be treated as ordinary terminal FTs."),
    ("401589373", 2, 350, 357, "reconstruction_gap",
     "Each held ball is already represented by a unique lost-ball turnover and opposing steal. Counting the held ball again creates artificial extra possessions."),
    ("401594619", 1, 81, 87, "recoverable_timestamp_inconsistency",
     "Marcus Niblack's basket at 14:10 and his explicit one-shot foul/FT at 14:05 belong to one and-one under the bounded grouping rule; no intervening live action."),
    ("401594599", 2, 213, 221, "recoverable_timestamp_inconsistency",
     "Denver's offensive rebound is stamped 19:35 after its 19:39 and-one and Idaho State's 19:38 defensive rebound. A five-second FT window admits a coherent count-invariant sequence. ESPN repeats these clocks, so it is not independent confirmation of the repaired chronology."),
    ("401594257", 2, 263, 272, "timestamp_inconsistency_with_other_unresolved_failures",
     "Canisius's offensive rebound follows its made final FT by one second. The local FT-window repair is plausible, but this whole game still fails; repairing one sequence is not enough to approve pace."),
    ("401744546", 1, 253, 258, "reconstruction_gap",
     "Turnover, steal and ensuing made three all carry 00:00. The clock is rounded; explicit ensuing offense establishes a possession, while an unobserved final inbound must not add one."),
    ("401606615", 0, 0, 0, "confirmed_cross_source_stat_discrepancy",
     "Arkansas-Pine Bluff has 11 raw turnover events versus 10 in the ESPN team box. Source conflict is confirmed; this audit does not establish which source is correct."),
    ("401604793", 0, 0, 0, "confirmed_cross_source_stat_discrepancy",
     "Cairn has 56 raw FGA/17 raw 3PA versus 53/16 in the ESPN box, despite matching scores. Non-scoring inconsistencies block pace."),
    ("401601241", 0, 0, 0, "confirmed_cross_source_stat_discrepancy",
     "Both teams have one more raw turnover than their ESPN boxes. Matching final scores does not resolve the count discrepancy."),
    ("401600118", 2, 271, 278, "unresolved_control_sequence",
     "Alcorn loses possession on a turnover/Alabama State steal, then Alcorn shoots next without a recorded return of control. ESPN repeats this sequence. Missing control evidence or a remaining rule gap is unresolved; no transfer is invented."),
    ("401604369", 1, 31, 38, "unresolved_foul_or_source_sequence",
     "King scores, an ETSU non-shooting foul follows eight seconds later, then King shoots again. Whether the foul retained the original possession or another control event is missing needs original gamebook/video review."),
    ("401600623", 2, 421, 427, "unresolved_free_throw_numbering_or_penalty",
     "A made 1-of-1 FT is followed five seconds later by an offensive lane-violation turnover. A nullified additional attempt may explain the sequence, but the recorded award/attempt numbering is insufficient; do not double-count or invent an FTA."),
    ("401600363", 1, 194, 207, "reconstruction_ambiguity",
     "Two same-player made baskets are candidates for a clock-drifted and-one. Current association rules cannot prove a unique assignment; this previously accepted game is now withheld."),
    ("401601900", 1, 0, 0, "reconstruction_ambiguity",
     "The event graph permits two different first-half count vectors. Same final owner alone is not enough to certify pace; the ambiguity remains explicit."),
]


def main():
    prior_paths = [HERE / "evaluations/v1_1_0" / f"{cohort}_results.json" for cohort in ["regression", "holdout"]]
    old = {g["game_id"]: g for p in prior_paths for g in json.loads(p.read_text())["games"]}
    current = json.loads((HERE / "regression_results.json").read_text())
    assert len(old) == len(current["games"]) == 600
    assert set(old) == {g["game_id"] for g in current["games"]}
    rows = []
    for g in current["games"]:
        prev = old[g["game_id"]]
        if g["eligible_for_pace"]:
            disposition = "still_accepted" if prev["eligible_for_pace"] else (
                "recovered_with_bounded_clock_repair" if g["uncertain_event_clocks"] else "recovered_by_reconstruction_rules")
        elif prev["eligible_for_pace"]:
            disposition = "newly_withheld_ambiguity"
        elif any(b in g["blockers"] for b in ["score_mismatch", "box_stat_mismatch"]):
            disposition = "confirmed_cross_source_stat_discrepancy"
        else:
            disposition = "unresolved_not_attributed_to_source"
        counts = lambda game: {t["name"]: t["reconstructed_possessions"] for t in game["teams"].values()}
        rows.append({"game_id": g["game_id"], "season": g["season"], "old_eligible": prev["eligible_for_pace"],
                     "new_eligible": g["eligible_for_pace"], "disposition": disposition,
                     "old_counts": counts(prev), "new_counts": counts(g), "old_blockers": prev["blockers"],
                     "new_blockers": g["blockers"], "new_issues": g.get("issues", []),
                     "repair_codes": sorted({x["code"] for x in g.get("repairs", [])}), "artifact": g["artifact"]})
    lookup = {g["game_id"]: g for cohort in ["development", "regression"]
              for g in json.loads((HERE / f"{cohort}_results.json").read_text())["games"]}
    c = duckdb.connect(str(ROOT / "data/bulk/basketball.duckdb"), read_only=True)
    cases = []
    for gid, period, lo, hi, diagnosis, note in CASES:
        g = lookup[gid]
        if gid == "401600346":
            rows_here = read_rows(c, "SELECT * FROM ncaa_pbp WHERE cast(espn_game_id AS VARCHAR)=? AND period=2 AND clock='18:57'", [gid])
            lo = min(e["game_play_number"] for e in rows_here) - 2
            hi = max(e["game_play_number"] for e in rows_here) + 4
        ncaa = read_rows(c, "SELECT game_play_number,period,clock,event_team,event_type,event_description FROM ncaa_pbp WHERE cast(espn_game_id AS VARCHAR)=? AND game_play_number BETWEEN ? AND ? ORDER BY game_play_number", [gid, lo, hi]) if hi else []
        espn = []
        if ncaa:
            clocks = [60 * int(e["clock"].split(":")[0]) + float(e["clock"].split(":")[1]) for e in ncaa]
            espn = read_rows(c, "SELECT game_play_number,period_number,clock_display_value,text FROM espn_pbp WHERE game_id=? AND period_number=? AND start_period_seconds_remaining BETWEEN ? AND ? ORDER BY game_play_number", [int(gid), period, min(clocks), max(clocks)])
        cases.append({"game_id": gid, "diagnosis": diagnosis, "interpretation": note,
                      "whole_game_eligible": g["eligible_for_pace"], "remaining_blockers": g["blockers"],
                      "issues": g.get("issues", []), "box_discrepancies": {t["name"]: t["box_stat_errors"] for t in g["teams"].values()},
                      "ncaa_evidence": ncaa, "espn_evidence": espn})
    inventory = read_rows(c, "SELECT season,count(DISTINCT contest_id) AS ncaa_games,count(*) AS ncaa_event_rows FROM ncaa_pbp GROUP BY season ORDER BY season")
    c.close()
    holdout = json.loads((HERE / "holdout_results.json").read_text())
    assert holdout["engine_sha256"] == current["engine_sha256"]
    artifacts = [json.loads((ROOT / g["artifact"]).read_text()) for g in holdout["games"]]
    approved = [g for g in holdout["games"] if g["eligible_for_pace"]]
    assert all(not g["issues"] and not g["blockers"] and all(t["score_match"] and not t["box_stat_errors"]
               for t in g["teams"].values()) for g in approved)
    fresh_checks = {"games": len(artifacts), "approved_games": len(approved),
                    "internal_point_conservation": sum(a["reconstruction"]["scoring"] == a["reconstruction"]["allocated_scoring"] for a in artifacts),
                    "original_event_assignments": sum(len(a["reconstruction"]["event_assignments"]) for a in artifacts),
                    "approved_games_all_pass_score_stat_issue_gates": True,
                    "unassessed_missing_reference_ids": [g["game_id"] for g in holdout["games"] if "missing_or_ambiguous_box_or_schedule" in g["blockers"]]}
    summary = {"games_compared": len(rows), "previously_accepted": sum(r["old_eligible"] for r in rows),
               "now_accepted": sum(r["new_eligible"] for r in rows), "dispositions": dict(Counter(r["disposition"] for r in rows)),
               "accepted_in_both_with_changed_counts": sum(r["old_eligible"] and r["new_eligible"] and r["old_counts"] != r["new_counts"] for r in rows),
               "targeted_cases_reviewed": len(cases), "downloaded_ncaa_games": sum(r["ncaa_games"] for r in inventory)}
    save(HERE / "exclusion_review.json", {"engine_sha256": current["engine_sha256"],
         "method": "All 600 prior test games compared. Fifteen targeted development/regression cases reviewed; not a random ground-truth accuracy audit. Unresolved control paths are not automatically called bad data.",
         "inputs": [{"path": str(p.relative_to(ROOT)), "sha256": sha(p)} for p in prior_paths + [HERE / "regression_results.json", HERE / "development_results.json", HERE / "holdout_results.json"]],
         "summary": summary, "fresh_holdout_checks": fresh_checks, "inventory": inventory, "targeted_cases": cases, "games": rows})
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
