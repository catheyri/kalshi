"""Recheck prior accepted arithmetic proofs; never select new holdout games."""
import hashlib
import json
from pathlib import Path
import sys

import duckdb

HERE = Path(__file__).resolve().parents[2]
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import hybrid_counts
from count_ledger import certify_counts
from cross_source import cross_source_penalty_clocks
from held_awards import cross_source_held_awards
from source_type_repairs import corroborate_untyped_fouls
from event_alignment import cross_source_scoring_foul_phases
from native_rebound_intervals import cross_source_rebound_intervals
from source_normalization import canonicalize
from evaluate_v3_1 import bundle_hash, engine_files

reports = [ROOT / 'data/possession/development_audits/v3_1_known6_results.json',
           HERE / 'v3_1_holdout_results.json']
selected = {}
for path in reports:
    report = json.loads(path.read_text())
    for game in report['games']:
        if not game['eligible_for_pace']:
            continue
        tasks = []
        for proof in (game.get('count_certificate') or {}).get('proofs', []):
            if proof['method'] == 'attempt_endpoint_ledgers':
                tasks.append({'period': proof['period'], 'counts': proof['counts'], 'source': 'conditional_period'})
        for period, counts in enumerate((game.get('reference_override_certificate') or {}).get('period_counts', []), 1):
            tasks.append({'period': period, 'counts': counts, 'source': 'reference_override'})
        if tasks:
            selected[game['game_id']] = tasks

start = bundle_hash(engine_files())
connection = duckdb.connect(str(ROOT / 'data/bulk/basketball.duckdb'), read_only=True)
results = []
for game_id, tasks in sorted(selected.items()):
    def rows(table, key):
        cursor = connection.execute(f'SELECT * FROM {table} WHERE CAST({key} AS VARCHAR)=? ORDER BY game_play_number', [game_id])
        columns = [column[0] for column in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]

    raw, reference = rows('ncaa_pbp', 'espn_game_id'), rows('espn_pbp', 'game_id')
    raw, _ = corroborate_untyped_fouls(raw, reference)
    raw, _ = cross_source_penalty_clocks(raw, reference)
    raw, _ = cross_source_held_awards(raw, reference)
    raw, _ = cross_source_scoring_foul_phases(raw, reference)
    raw, _ = cross_source_rebound_intervals(raw, reference)
    raw, _ = canonicalize(raw)
    captured = {}
    original = hybrid_counts.certify_counts

    def capture(actions, events, teams, periods, **kwargs):
        captured.update(actions=actions, events=events, teams=teams)
        return {}

    hybrid_counts.certify_counts = capture
    try:
        preparation = hybrid_counts.independent_ledger(raw, reference)
    finally:
        hybrid_counts.certify_counts = original
    for task in tasks:
        result = (certify_counts(captured['actions'], captured['events'], captured['teams'],
                                [task['period']], accounted_held_awards=True) if captured else preparation)
        record = {'game_id': game_id, **task, 'current_eligible': result['eligible'],
                  'current_reason': result.get('reason'), 'current_counts': result.get('period_counts'),
                  'evidence': result.get('evidence') if not result['eligible'] else None}
        results.append(record)
        if not result['eligible']:
            print(game_id, task['period'], result.get('reason'), flush=True)
end = bundle_hash(engine_files())
summary = {'games': len(selected), 'periods': len(results),
           'retained': sum(record['current_eligible'] for record in results),
           'rejected': sum(not record['current_eligible'] for record in results),
           'count_changes': [record for record in results if record['current_eligible'] and
                             [list(counts) for counts in record['current_counts']] != [record['counts']]]}
output = {'scope': 'Exploratory current-preparation recheck of arithmetic-only periods and reference certificates accepted in completed v3.1 known6/holdout. These games are already inspected. No new holdout outcomes loaded.',
          'start_engine_sha256': start, 'end_engine_sha256': end, 'bundle_unchanged': start == end,
          'reports': [{'path': str(path.relative_to(ROOT)), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()} for path in reports],
          'summary': summary, 'periods': results}
(HERE / 'evaluations/development_audits/v3_2_certificate_guard_recheck.json').write_text(json.dumps(output, indent=2) + '\n')
print('SUMMARY', json.dumps(summary), flush=True)
