"""Select a seeded, bounded manual audit from a completed known-game report.

This utility never reconstructs games or reads the untouched v3.1 holdout.
Its output is an evidence packet, not an automatic declaration of correctness.
"""
import json
import argparse
import hashlib
from pathlib import Path
import sys
import duckdb

HERE = Path(__file__).resolve().parents[2]
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from evaluate_v3_1 import state_hashes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, default=HERE/'v3_1_known_results.json')
    parser.add_argument('--output', type=Path, default=HERE/'evaluations/development_audits/current_certificate_review_v3_1.json')
    parser.add_argument('--historical', action='store_true', help='Review an archived known report; current source inputs must still match.')
    args = parser.parse_args()
    report = json.loads(args.report.read_text())
    selection = json.loads((HERE/'selection_v3_1.json').read_text())
    known = set(selection['excluded_game_ids'])
    assert len(report['games']) == 2671
    assert {g['game_id'] for g in report['games']} == known
    current_hashes = state_hashes()
    check = {k:v for k,v in current_hashes.items() if not args.historical or k not in ['engine_sha256','validator_sha256']}
    assert all(report[k] == value for k, value in check.items()), 'Wait for the completed matching-bundle report.'
    hashes = {k:report[k] for k in current_hashes}
    candidates = sorted([g for g in report['games'] if g['eligible_for_pace']
                         and g['ordering_status'] == 'count_certified'], key=lambda g:g['game_id'])
    seed = 20270105
    chosen = sorted(candidates, key=lambda g:hashlib.sha256(f'{seed}:{g["game_id"]}'.encode()).digest())[:15]
    output = {'scope': 'Previously inspected2671 known games only; no new holdout loaded.',
              'frozen_bundle': hashes, 'seed': seed, 'candidate_games': len(candidates),
              'selection_method': 'Lowest15 SHA256(seed:game_id) ranks among accepted count-certified games; fixed before source review.',
              'historical_report': args.historical,
              'selected_game_ids': [g['game_id'] for g in chosen],
              'review_status': 'source_evidence_packet_requires_manual_review', 'games': []}
    c = duckdb.connect(str(ROOT/'data/bulk/basketball.duckdb'), read_only=True)
    for game in chosen:
        artifact = json.loads((ROOT/game['artifact']).read_text())
        reconstruction, quality = artifact['reconstruction'], artifact['quality']
        certificate = reconstruction['count_certificate']
        evidence_ids = set()
        periods = []
        for proof in certificate.get('proofs', []):
            compact = {'period': proof['period'], 'method': proof['method'], 'counts': proof['counts']}
            compact['chronology_issues'] = proof.get('chronology_issues', [])
            for issue in compact['chronology_issues']:
                evidence_ids.update(issue.get('event_ids', []))
            supports = []
            for ledger in proof.get('ledger_evidence', []):
                for support in ledger.get('support', []):
                    adjustments = support.get('local_adjustments', [])
                    for adjustment in adjustments:
                        evidence_ids.update([adjustment['miss_action_id'], adjustment['resolution_action_id']])
                    control = [a for a in support.get('local_control_adjustments', [])
                               if any(a['attempt_adjustment']) or any(a['endpoint_adjustment'])]
                    for adjustment in control:
                        evidence_ids.add(adjustment['foul_event_id'])
                        evidence_ids.update(adjustment.get('related_miss_ids', []))
                    evidence_ids.update(support.get('retained_fg_event_ids', []))
                    supports.append({k:support[k] for k in ['attempt_base','endpoint_base','attempt_correction',
                                     'endpoint_correction','first_owner_candidates','last_owner','retained_fg_event_ids']})
                    supports[-1].update(local_adjustments=adjustments, nonzero_control_adjustments=control)
            compact['support'] = supports
            periods.append(compact)
        rows = c.execute('''select game_play_number,period,clock,event_team,event_type,event_description
                            from ncaa_pbp where espn_game_id=? order by game_play_number''', [game['game_id']]).fetchall()
        fields = ['id','period','clock','team','type','description']
        source = [dict(zip(fields, row)) for row in rows]
        boundaries = []
        for period in sorted({row['period'] for row in source}):
            live = [row for row in source if row['period'] == period and
                    (row['type'] in ['Three Point Jumper','Two Point Jumper','Layup','Dunk','Hook','Tip In',
                                     'Free Throw','Turnover','Offensive Rebound','Defensive Rebound',
                                     'Deadball Rebound','Commits Foul'] or 'Jumpball' in (row['type'] or ''))]
            boundaries.extend(live[:6]+live[-6:])
        ids = evidence_ids | {row['id'] for row in boundaries}
        source_window = [row for row in source if any(abs(row['id'] - eid) <= 3 for eid in ids)]
        output['games'].append({'game_id': game['game_id'], 'season': game['season'],
            'teams': [reconstruction['home'], reconstruction['away']], 'counts': reconstruction['counts'],
            'special_foul_game': game['special_foul_game'], 'artifact': game['artifact'],
            'blockers': quality['blockers'], 'warnings': quality.get('warnings', []),
            'periods': periods, 'source_events': source_window,
            'review_status': 'pending_manual_review'})
    c.close()
    assert state_hashes() == current_hashes, 'Bundle changed while preparing the manual audit.'
    target = args.output
    target.write_text(json.dumps(output, indent=2)+'\n')
    print(json.dumps({'selected_games': output['selected_game_ids'], 'candidate_games': len(candidates),
                      'special_foul_games': sum(g['special_foul_game'] for g in chosen),
                      'output': str(target)}, indent=2))


if __name__ == '__main__':
    main()
