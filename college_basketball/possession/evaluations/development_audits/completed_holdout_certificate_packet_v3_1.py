"""Prepare every conditional/reference certificate for a completed frozen holdout.

Refuses to read game outcomes without the matching completed1000-game report.
The packet requires manual source review; it does not certify correctness.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import duckdb

HERE = Path(__file__).resolve().parents[2]
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from evaluate_v3_1 import state_hashes


def evidence_ids(value):
    found = set()
    if isinstance(value, dict):
        for key, item in value.items():
            if key in {'event_id', 'foul_event_id', 'made_fg_event_id',
                       'miss_action_id', 'resolution_action_id'} and isinstance(item, int):
                found.add(item)
            elif key.endswith(('event_ids', 'evidence_ids', 'related_miss_ids')) and isinstance(item, list):
                found.update(i for i in item if isinstance(i, int))
            found.update(evidence_ids(item))
    elif isinstance(value, list):
        for item in value:
            found.update(evidence_ids(item))
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, default=HERE / 'v3_1_holdout_results.json')
    parser.add_argument('--output', type=Path,
                        default=ROOT / 'data/possession/audits/fresh_certificate_review_v3_1.json')
    args = parser.parse_args()
    freeze_path = HERE / 'freeze_v3_1.json'
    if not freeze_path.exists() or not args.report.exists():
        raise SystemExit('Requires the completed frozen holdout; no development or partial outcomes may be read.')
    frozen = json.loads(freeze_path.read_text())
    hashes = state_hashes()
    if any(frozen.get(key) != value for key, value in hashes.items()):
        raise SystemExit('Current bundle differs from the holdout freeze.')
    report = json.loads(args.report.read_text())
    selection = json.loads((HERE / 'selection_v3_1.json').read_text())
    if (report.get('cohort') != 'holdout' or len(report.get('games', [])) != 1000
            or {g['game_id'] for g in report['games']} != {g['game_id'] for g in selection['holdout']}
            or any(report.get(key) != value for key, value in hashes.items())):
        raise SystemExit('Report is not the complete matching frozen1000-game holdout.')

    selected = []
    for game in report['games']:
        certificate = game.get('count_certificate') or {}
        reference = game.get('reference_override_certificate') or {}
        reasons = []
        if game['eligible_for_pace'] and game['ordering_status'] == 'count_certified':
            reasons.append('accepted_conditional_count_certificate')
        if game['eligible_for_pace'] and reference:
            reasons.append('accepted_reference_override_certificate')
        if not game['eligible_for_pace'] and (certificate.get('eligible') or reference.get('eligible')):
            reasons.append('excluded_game_with_eligible_certificate')
        if reasons:
            selected.append((game, reasons))

    connection = duckdb.connect(str(ROOT / 'data/bulk/basketball.duckdb'), read_only=True)
    output = {'frozen_bundle': hashes, 'report_sha256': hashlib.sha256(args.report.read_bytes()).hexdigest(),
              'selection_policy': 'Every accepted count-certified or reference-override game, plus every excluded game with an eligible certificate. No random subsampling or outcome replacement.',
              'review_status': 'pending_manual_source_review', 'games': []}
    for game, reasons in sorted(selected, key=lambda pair: pair[0]['game_id']):
        artifact_path = ROOT / game['artifact']
        artifact = json.loads(artifact_path.read_text())
        reconstruction, quality = artifact['reconstruction'], artifact['quality']
        if quality['eligible_for_pace'] != game['eligible_for_pace']:
            raise ValueError('Artifact eligibility differs from its completed report.')
        certificate = reconstruction.get('count_certificate') or {}
        reference = quality.get('reference_override_certificate') or {}
        ids = evidence_ids([certificate, reference, reconstruction.get('issues', []),
                            quality.get('chronology_issues', [])])
        rows = connection.execute('''SELECT game_play_number,period,clock,event_team,event_type,event_description
            FROM ncaa_pbp WHERE cast(espn_game_id as varchar)=? ORDER BY game_play_number''',
                                  [game['game_id']]).fetchall()
        fields = ['id', 'period', 'clock', 'team', 'type', 'description']
        source = [dict(zip(fields, row)) for row in rows]
        for period in sorted({row['period'] for row in source}):
            live = [row for row in source if row['period'] == period and row['type'] not in
                    ['Enters Game', 'Leaves Game', 'Assist', 'Timeout', 'Media Timeout', 'Game Start', 'Game End']]
            ids.update(row['id'] for row in live[:6] + live[-6:])
        windows = [row for row in source if any(abs(row['id'] - eid) <= 4 for eid in ids)]
        output['games'].append({
            'game_id': game['game_id'], 'season': game['season'], 'reasons': reasons,
            'teams': [reconstruction['home'], reconstruction['away']], 'counts': reconstruction['counts'],
            'special_foul_game': game['special_foul_game'], 'eligible_for_pace': quality['eligible_for_pace'],
            'eligible_for_possession_features': quality['eligible_for_possession_features'],
            'blockers': quality['blockers'], 'warnings': quality.get('warnings', []),
            'count_certificate': certificate, 'reference_override_certificate': reference,
            'source_stat_checks': quality.get('teams'), 'source_events': windows,
            'artifact': game['artifact'], 'artifact_sha256': hashlib.sha256(artifact_path.read_bytes()).hexdigest(),
            'review_status': 'pending_manual_source_review'})
    connection.close()
    if state_hashes() != hashes:
        raise SystemExit('Bundle changed while preparing the packet; no final packet written.')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2) + '\n')
    print(json.dumps({'review_games': len(output['games']), 'output': str(args.output),
                      'game_ids': [g['game_id'] for g in output['games']]}, indent=2))


if __name__ == '__main__':
    main()
