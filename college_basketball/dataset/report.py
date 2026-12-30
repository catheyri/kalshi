"""Publish compact, reviewable reports from a completed and verified build."""

import argparse
from pathlib import Path
import shutil

import duckdb

from common import DEFAULT_OUTPUT, HERE, artifact, read, rows, save


def pct(value):
    return f"{100 * value:.2f}%" if value is not None else "n/a"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    out = args.output.resolve()
    summary, slices = read(out / "summary.json"), read(out / "coverage.json")
    identity = read(out / "identity_preflight.json")
    verification = read(out / "verification.json")
    assert verification["passed"]
    overall = summary["overall"]
    c = duckdb.connect(str(out / "dataset.duckdb"), read_only=True)
    unavailable = rows(
        c,
        """select code,count(*) games from games,
        unnest(strict_blockers) t(code) where not usable_for_pace group by 1 order by 2 desc,1""",
    )
    team_stats = rows(
        c,
        """select count(*) team_games,
        count(*) filter(where reliable_seconds>0) with_reliable_stretches,
        count(*) filter(where minute_validation_status='conflict') minute_conflicts
        from lineup_team_quality""",
    )[0]
    player_stats = rows(
        c,
        """select count(*) player_seasons,count(*) filter(where multiple_teams_observed) multiple_teams,
        count(*) filter(where name_variants_observed) name_variants from player_seasons""",
    )[0]
    score_stats = rows(
        c,
        """select count(*) filter(where score_labels_usable) score_targets,
        count(*) filter(where home_regulation_score is not null and away_regulation_score is not null) period_scoring_reconciled,
        count(*) filter(where usable_for_pace and regulation_pace is not null) regulation_pace_targets,
        count(*) filter(where source_home_away_reversed) ncaa_orientation_reversals,
        count(*) filter(where reference_correction_used) reference_corrections from games""",
    )[0]
    source_stats = rows(
        c,
        """select season,count(*) games,
        count(*) filter(where ncaa_pbp_rows>0) ncaa_pbp,
        count(*) filter(where espn_pbp_rows>0) espn_pbp,
        count(*) filter(where player_boxes_rows>0) player_boxes from games group by 1 order by 1""",
    )
    candidate_groups = rows(
        c,
        """select l.season,l.ncaa_player_id,l.espn_player_id,l.team_id,
        list(distinct l.ncaa_name order by l.ncaa_name) ncaa_names,
        list(distinct l.game_id order by l.game_id) game_ids
        from player_identity_links l join player_identity_link_conflicts x using(season,ncaa_player_id)
        group by 1,2,3,4 order by 1,2,3""",
    )
    identity_reviews = []
    for group in candidate_groups:
        if len(group["game_ids"]) != 1:
            continue
        gid = str(group["game_ids"][0])
        result = artifact(
            out / "artifacts/lineups" / str(group["season"]) / (gid + ".json.gz")
        )["result"]
        team = next(t for t in result["teams"] if t["team_id"] == group["team_id"])
        contested_ids = {
            g["espn_player_id"]
            for g in candidate_groups
            if g["season"] == group["season"]
            and g["ncaa_player_id"] == group["ncaa_player_id"]
        }
        exposures = {
            pid: sum(
                s["duration_seconds"]
                for s in result["stints"]
                if s["team_id"] == group["team_id"]
                and s["eligible_for_lineup_features"]
                and pid in s["player_ids"]
            )
            for pid in sorted(contested_ids)
        }
        assert not any(
            exposures.values()
        ), "Disputed identity has accepted exposure; investigate before reporting readiness"
        identity_reviews.append(
            {
                **group,
                "game_id": gid,
                "team": team["team"],
                "minute_validation_status": team.get("minute_validation_status"),
                "joint_reliable_seconds": result["joint_reliable_seconds"],
                "eligible_seconds_by_contested_id": exposures,
                "unmapped_names": sorted({r["name"] for r in team["unmapped_names"]}),
                "action": "Review only; no identity merge or reconstruction change. Existing ambiguity gates prevent these disputed identities from receiving eligible exposure in this game.",
            }
        )
    c.close()
    result_dir = HERE / "results"
    result_dir.mkdir(exist_ok=True)
    save(
        result_dir / "identity_conflict_review.json",
        {
            "candidate_groups": candidate_groups,
            "single_game_link_reviews": identity_reviews,
            "no_automatic_majority_mapping": True,
        },
    )
    for name in [
        "summary.json",
        "coverage.json",
        "identity_preflight.json",
        "run_manifest.json",
        "completed.json",
        "verification.json",
        "unmatched_source_games.json",
    ]:
        shutil.copyfile(out / name, result_dir / name)
    lines = [
        "# Full-season dataset coverage",
        "",
        "Seasons 2023–24, 2024–25 and 2025–26. This is full-corpus production coverage using the frozen reconstruction policies, not a new independent accuracy estimate.",
        "",
        f"**All {overall['games']:,} completed scheduled games are retained. {overall['usable_for_pace']:,} ({pct(overall['pace_coverage'])}) have usable pace labels. Reliable joint lineup stretches cover {pct(overall['joint_reliable_time_coverage'])} of total game-clock time.**",
        "",
        "| Season ending | Games | Strict pace | Estimated pace | Unavailable pace | Usable pace | Reliable joint lineup time |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for year, s in summary["by_season"].items():
        tiers = s["pace_tiers"]
        lines.append(
            f"| {year} | {s['games']:,} | {tiers.get('strict',0):,} | {tiers.get('estimated',0):,} | {tiers.get('unavailable',0):,} | {pct(s['pace_coverage'])} | {pct(s['joint_reliable_time_coverage'])} |"
        )
    lines += [
        "",
        "## What remains usable",
        "",
        f"- Lineups: {overall['fully_retained_lineup_games']:,} full games and {overall['partly_retained_lineup_games']:,} partial games retain eligible joint stretches; {overall['games_without_joint_reliable_stretches']:,} games have no eligible joint stretch. Every provisional/ambiguous result remains saved.",
        f"- {overall['joint_reliable_seconds']:,.0f} of {overall['game_seconds']:,.0f} game-clock seconds have eligible joint lineups. Both lineups are identified before minute validation for {overall['joint_identified_seconds']:,.0f} seconds.",
        f"- {team_stats['with_reliable_stretches']:,} of {team_stats['team_games']:,} team-games have their own reliable stretches. One team's reference problem does not remove the other team's independent result.",
        f"- {score_stats['score_targets']:,} final-score targets remain available; {score_stats['regulation_pace_targets']:,} games have regulation pace targets. Period scores reconcile to the final totals in {score_stats['period_scoring_reconciled']:,} games.",
        "- A pace failure does not discard independently usable lineups, and a lineup failure does not discard a pace label. Missing targets remain null, with reasons.",
        "",
        "## Source availability",
        "",
        "Counts below refer to the completed-game frame. Presence does not certify completeness or accuracy.",
        "",
        "| Season ending | Completed games | NCAA PBP | ESPN PBP | Player boxes |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for s in source_stats:
        lines.append(
            f"| {s['season']} | {s['games']:,} | {s['ncaa_pbp']:,} | {s['espn_pbp']:,} | {s['player_boxes']:,} |"
        )
    missing = identity["missing_player_native_ids"]
    lines += [
        "",
        "## Identity checks",
        "",
        f"- {len(identity['team_crosswalk_conflicts'])} conflicting season-level NCAA-to-ESPN team mappings; {len(identity['team_season_affiliation_conflicts'])} conflicting observed conference affiliations; {len(identity['duplicate_player_game_identities'])} duplicated non-null player IDs within a game.",
        f"- {sum(r['rows'] for r in missing)} player-box rows across {sum(r['games'] for r in missing)} games lack native player IDs. They remain in `unresolved_player_boxes`; actual event actors without a reliable match stay unmapped. They are never merged into a shared null-ID player.",
        f"- {player_stats['multiple_teams']} player-season records appear under multiple teams, and {player_stats['name_variants']} have multiple display-name forms. These are retained as review flags: transfers, roster placeholders and aliases are possible explanations, not automatic errors.",
        f"- {len(summary['player_identity_link_conflicts'])} NCAA player identities have conflicting corroborated ESPN links. The conflict table is preserved; no player merge is inferred from names alone.",
        f"- {score_stats['ncaa_orientation_reversals']:,} assessed games reverse the NCAA source's home/away orientation relative to ESPN. All exported sides are mapped by team ID; original sides are retained on lineup stints.",
        "",
        "Division membership is inferred from observed season-specific conference affiliation, not independently verified against an official membership directory. Unknown affiliations remain unknown rather than being labeled non-D-I or excluded. Coverage is stratified by this distinction.",
        "",
        "The out-of-frame inventories preserve NCAA contest `5737378` (UIC–Aurora, November 30, 2024) without an ESPN mapping, and ESPN game `401726454` (Northwestern State–John Melvin), whose archive has events and boxes while the schedule still says scheduled with zero periods. Neither is silently matched or admitted as a verified completed game.",
        "",
        "## Remaining pace and lineup limitations",
        "",
        "Most frequent strict blockers among games still unavailable for pace (a game may have several):",
        "",
        "| Blocker | Games |",
        "| --- | ---: |",
    ]
    lines.extend(f"| `{r['code']}` | {r['games']:,} |" for r in unavailable[:12])
    lines += [
        "",
        "The [cross-game identity review](results/identity_conflict_review.json) examined the two single-game links that disagree with other games. Both were already blocked by the lineup matcher's roster-identity ambiguity checks: the disputed identities receive **zero eligible exposure** in those games. Hawaii game `401722338` still retains 918 seconds of reliable joint lineups; East Texas A&M game `401726022` retains 1,383 seconds. No global ID merge or reconstruction change was made.",
    ]
    minute = summary["minute_consistency"]
    lines += [
        "",
        f"{team_stats['minute_conflicts']:,} team-games have unresolved minute conflicts. For {minute['fully_identified_played_players']:,} played player-games with fully identified exposure, the mean absolute difference from printed minutes is {minute['mean_absolute_seconds']:.2f} seconds; median {minute['median_absolute_seconds']:.2f}; 95th percentile {minute['p95_absolute_seconds']:.2f}; maximum {minute['max_absolute_seconds']:,.0f} seconds. These statistics include failed teams, not just accepted lineups; large discrepancies remain provisional.",
        "",
        f"{minute['within_display_allowance']:,} pass the display allowance alone and {minute['within_combined_allowance']:,} pass the combined display/clock allowance. Integer minute values use ±60 seconds, fractional values ±1 second, plus 2 seconds per identified stint. These are frozen conservative tolerances, not measured timestamp error or video-ground-truth accuracy.",
        "",
        f"{score_stats['reference_corrections']:,} games use the frozen supplemental reference correction policy. Those caches were collected for earlier validation selections rather than uniformly across this full corpus; the coverage report explicitly separates games with and without cached references. Differences between those groups are descriptive, not causal estimates.",
        "",
        "| Supplemental reference cache | Games | Usable pace |",
        "| --- | ---: | ---: |",
    ]
    for key, value in slices["supplemental_reference"].items():
        lines.append(f"| {key} | {value['games']:,} | {pct(value['pace_coverage'])} |")
    lines += [
        "",
        "## Verification and artifacts",
        "",
        f"All {overall['games']:,} game artifacts passed independent conservation/partition/eligibility checks. Processing errors: **{summary['processing_error_count']}**. The separate verifier checked {verification['artifacts_verified']:,} compressed artifacts, source/code/table/catalog hashes, the full schedule denominator, canonical team sides, null unavailable targets and exact full JSON/Parquet round trips.",
        "",
        "Regression checks reproduce all 1,000 frozen pace labels and all 180 frozen lineup coverage results without differences. Five adapter tests and the existing 15 lineup tests pass. The 96-game initial export smoke test preceded full materialization; it is an integration check, not an accuracy holdout.",
        "",
        "The local catalog is [`data/dataset/v1/dataset.duckdb`](../data/dataset/v1/dataset.duckdb). [Usage and reproduction](README.md) describe its tables, flags and constraints. Tracked reports: [summary](results/summary.json), [full coverage slices](results/coverage.json), [identity checks](results/identity_preflight.json), [run manifest](results/run_manifest.json), and [verification](results/verification.json).",
        "",
        "Full team/conference/month/OT/margin/special-foul/source-availability slices remain in the coverage JSON. Conference and team slices count team-game appearances; intraconference games contribute two appearances. Raw data and full derived tables remain under the basketball folder and outside Git.",
        "",
        "The dataset supports retrospective game-level pace/efficiency research and qualified lineup exposure. It does not yet certify possession timing, same-clock scoring attribution, live/as-of features, official historical division membership, or player stat totals beyond the existing minute/identity checks. No predictive model has been trained by this build.",
    ]
    (HERE / "coverage_report.md").write_text("\n".join(lines) + "\n")
    print("Published dataset/coverage_report.md and dataset/results/")


if __name__ == "__main__":
    main()
