"""Compare already completed development runs; never read the new holdout."""
from collections import Counter
import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
ROOT = HERE.parent


def counts(game):
    return {team['name']: team['reconstructed_possessions'] for team in game['teams'].values()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--previous', nargs='+', type=Path,
                        default=[ROOT/'data/possession/development_audits/v3_1_known6_results.json', HERE/'v3_1_holdout_results.json'])
    parser.add_argument('--current', type=Path, default=HERE/'v3_2_known_results.json')
    parser.add_argument('--output', type=Path, default=HERE/'v3_2_vs_v3_comparison.json')
    args = parser.parse_args()
    old_reports = [json.loads(path.read_text()) for path in args.previous]
    new = json.loads(args.current.read_text())
    previous = {g['game_id']: g for r in old_reports for g in r['games']}
    current = {g['game_id']: g for g in new['games']}
    assert len(previous) == len(current) == 3671 and previous.keys() == current.keys()
    known = set(json.loads((HERE/'selection_v3_2.json').read_text())['excluded_game_ids'])
    assert previous.keys() == known, 'Only the previously inspected3671 games may be compared.'
    records = {'gained': [], 'lost': [], 'changed_accepted_counts': []}
    unchanged = both = 0
    for gid, before in previous.items():
        after = current[gid]
        record = {'game_id': gid, 'season': before['season'], 'special_foul_game': before.get('special_foul_game', False),
                  'before_eligible': before['eligible_for_pace'], 'after_eligible': after['eligible_for_pace'],
                  'before_blockers': before['blockers'], 'after_blockers': after['blockers'],
                  'before_counts': counts(before), 'after_counts': counts(after),
                  'before_ordering_status': before.get('ordering_status'), 'after_ordering_status': after.get('ordering_status'),
                  'before_artifact': before['artifact'], 'after_artifact': after['artifact']}
        if before['eligible_for_pace'] and after['eligible_for_pace']:
            both += 1
            if record['before_counts'] == record['after_counts']:
                unchanged += 1
            else:
                records['changed_accepted_counts'].append(record)
        elif before['eligible_for_pace']:
            records['lost'].append(record)
        elif after['eligible_for_pace']:
            records['gained'].append(record)
    summary = {'games': 3671, 'before_eligible': sum(g['eligible_for_pace'] for g in previous.values()),
               'after_eligible': new['summary']['eligible'], 'after_coverage': new['summary']['coverage'],
               'accepted_in_both': both, 'unchanged_counts': unchanged,
               'gained': len(records['gained']), 'lost': len(records['lost']),
               'changed_accepted_counts': len(records['changed_accepted_counts']),
               'lost_blockers': dict(Counter(b for g in records['lost'] for b in g['after_blockers']))}
    result = {'scope': 'Development comparison only: all3671 previously inspected games, including both former1000-game holdouts. New v3.2 holdout not loaded.',
              'previous_engine_sha256': [r['engine_sha256'] for r in old_reports],
              'current_engine_sha256': new['engine_sha256'], 'summary': summary, **records}
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
