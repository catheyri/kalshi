"""Classify an already completed frozen holdout; never reconstruct or replace games.

Mechanical categories describe observed blockers, not inferred root causes.
Source defects versus reconstruction gaps still require the listed case evidence.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from evaluate_v3_1 import state_hashes


GROUPS = [
    ('missing_or_inconsistent_reference_identity', {
        'missing_or_ambiguous_box_or_schedule', 'unresolved_team_identity',
        'box_schedule_team_identity_mismatch', 'game_not_completed',
        'period_count_disagreement', 'ambiguous_ncaa_game_mapping'}),
    ('observed_source_statistic_conflict', {
        'box_stat_mismatch', 'score_mismatch', 'ledger_rebound_box_mismatch',
        'held_rebound_box_mismatch', 'rebound_foul_box_mismatch',
        'held_control_box_mismatch', 'deadball_foul_award_conflict'}),
    ('unresolved_penalty_or_free_throw_assignment', {
        'unresolved_penalty_assignment', 'ambiguous_penalty_assignment',
        'incomplete_ft_trip', 'ambiguous_numbered_ft_group', 'ambiguous_and_one',
        'unadministered_ordinary_technical_marker', 'unadministered_technical_turnover_control_unproven',
        'technical_turnover_requires_complete_graph', 'isolated_ft_requires_complete_graph'}),
    ('multiple_feasible_possession_counts', {'ambiguous_possession_count'}),
    ('unresolved_event_order_or_control', {
        'no_consistent_event_order', 'steal_without_unique_turnover',
        'period_possession_imbalance', 'duration_coverage_mismatch'}),
    ('count_proof_search_limit', {'ordering_search_limit'}),
    ('independent_reference_estimate_disagreement', {
        'large_provider_count_gap', 'large_box_estimate_gap'}),
]


def classify(blockers):
    for category, members in GROUPS:
        if set(blockers) & members:
            return category
    return 'other_explicit_blocker'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, default=HERE / 'v3_1_holdout_results.json')
    parser.add_argument('--output', type=Path, default=HERE / 'holdout_exclusion_review_v3_1.json')
    args = parser.parse_args()
    # Existence and frozen identity are checked before any game outcome is read.
    if not args.report.exists() or not (HERE / 'freeze_v3_1.json').exists():
        raise SystemExit('Requires the completed frozen holdout report; do not run during development.')
    frozen = json.loads((HERE / 'freeze_v3_1.json').read_text())
    current = state_hashes()
    if any(frozen.get(key) != value for key, value in current.items()):
        raise SystemExit('Current engine or inputs differ from the holdout freeze.')
    report = json.loads(args.report.read_text())
    if report.get('cohort') != 'holdout' or any(report.get(key) != value for key, value in current.items()):
        raise SystemExit('Report does not match this frozen holdout.')
    games = report['games']
    selected = json.loads((HERE / 'selection_v3_1.json').read_text())['holdout']
    if len(games) != 1000 or {g['game_id'] for g in games} != {g['game_id'] for g in selected}:
        raise SystemExit('Holdout denominator/selection changed; no replacement or omission is allowed.')
    excluded = [game for game in games if not game['eligible_for_pace']]
    categories, rows = Counter(), []
    for game in excluded:
        category = classify(game['blockers'])
        categories[category] += 1
        artifact = ROOT / game['artifact']
        detail = json.loads(artifact.read_text())
        reconstruction, quality = detail['reconstruction'], detail['quality']
        source_errors = {side: {key: team.get(key) for key in [
            'box_stat_errors', 'archived_box_stat_errors', 'rebound_stat_errors']} for side, team in quality.get('teams', {}).items()}
        certificate = reconstruction.get('count_certificate', {})
        rows.append({'game_id': game['game_id'], 'season': game['season'],
                     'home': reconstruction['home'], 'away': reconstruction['away'],
                     'special_foul_game': game.get('special_foul_game', False),
                     'category': category, 'blockers': game['blockers'],
                     'root_cause_status': 'requires_case_evidence_review',
                     'ordering_status': reconstruction.get('ordering_status'),
                     'issues': reconstruction.get('issues', []),
                     'ledger_rejection': certificate.get('ledger_rejection'),
                     'source_stat_errors': source_errors,
                     'reference_corrections': quality.get('box_reference_corrections', []),
                     'artifact': game['artifact'],
                     'evidence_artifact': str(artifact.with_name(artifact.stem + '_evidence.json').relative_to(ROOT))})
    accepted = len(games) - len(excluded)
    output = {'frozen_bundle': current, 'games': len(games), 'accepted': accepted,
              'excluded': len(excluded), 'coverage': accepted / len(games),
              'above_90_percent': accepted / len(games) > .90,
              'additional_games_needed_for_98_percent': max(0, math.ceil(.98 * len(games)) - accepted),
              'disjoint_primary_categories': dict(categories),
              'overlapping_blocker_counts': dict(Counter(code for game in excluded for code in game['blockers'])),
              'special_foul': report['summary']['special_foul'],
              'no_special_foul': report['summary']['no_special_foul'],
              'qualification': 'These mechanical groups do not prove that a failure is a source defect rather than a reconstruction gap. No gate is waived and no excluded game is replaced. Any new code learned from this holdout requires a separately frozen fresh evaluation.',
              'excluded_games': rows}
    args.output.write_text(json.dumps(output, indent=2) + '\n')
    print(json.dumps({key: output[key] for key in ['games', 'accepted', 'excluded', 'coverage',
        'additional_games_needed_for_98_percent', 'disjoint_primary_categories']}, indent=2))


if __name__ == '__main__':
    main()
