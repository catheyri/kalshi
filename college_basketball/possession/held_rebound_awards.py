"""Identify a simultaneous held-ball award from NCAA rebound accounting.

Section3 Art2 A.R.1 credits the individual rebound to the arrow winner when
opponents retrieve a miss simultaneously. Prior control followed by an opponent
held-ball award requires a turnover and steal. External live rebound/turnover
box reconciliation is required; no source row or rebound statistic is removed.
"""
from copy import deepcopy


def infer_held_rebound_awards(actions, events, issue, repair):
    result = deepcopy(actions)
    live = {'fg', 'ft_trip', 'and_one', 'and_one_violation', 'to', 'oreb', 'dreb', 'retained_ft', 'held'}
    for held in result:
        if held['kind'] != 'held':
            continue
        period, time = held['period'], held['time']
        bucket = [a for a in result if a['period'] == period and a['time'] == time]
        if not any(a['kind'] in ['oreb', 'dreb'] for a in bucket):
            bucket = [a for a in result if a['period'] == period and abs(a['time'] - time) <= 1]
        if sum(a['kind'] == 'held' for a in bucket) != 1:
            continue
        rebounds = [a for a in bucket if a['kind'] in ['oreb', 'dreb']]
        if len(rebounds) != 1:
            continue
        rebound = rebounds[0]
        player = (rebound.get('player') or '').strip().casefold()
        if not player or player == 'team' or rebound['text'].split(',',1)[0].strip().casefold() == 'team' or 'team;' in rebound['text'].casefold():
            continue  # Team rebounds mean out-of-bounds, not this named award.
        lo, hi = sorted([time, rebound['time']])
        if lo != hi and 'heldball' not in ''.join(held['text'].casefold().split()):
            continue  # An out-of-bounds arrow can follow separately controlled rebound.
        if lo != hi and any(a['period'] == period and lo <= a['time'] <= hi
                            and a['id'] not in [held['id'], rebound['id']]
                            and a['kind'] in live | {'foul', 'deadball', 'technical_ft', 'deadball_ft'}
                            for a in result):
            continue
        nearby = [e for e in events if e['period'] == period and lo - 5 <= e['time'] <= hi + 5]
        if any(e['kind'] == 'to' or e['type'] == 'Steal' or e.get('special')
               or any(word in e['text'].casefold() for word in ['technical', 'flagrant']) for e in nearby):
            continue
        recent = [a for a in result if a['period'] == period and lo - 5 <= a['time'] <= hi
                  and a['kind'] in live and a['id'] not in [held['id'], rebound['id']]]
        if len(recent) != 1:
            continue
        miss = recent[0]
        if miss['time'] > lo or miss['kind'] not in ['fg', 'ft_trip', 'and_one'] or miss['result'] != 'missed':
            continue
        if (miss['team'] == rebound['team']) != (rebound['kind'] == 'oreb'):
            continue
        winner = rebound['team']
        evidence = miss['events'] + rebound['events'] + held['events']
        explicit = held.get('held_awarded_team')
        retained = held.get('held_retention_team') if held.get('held_retention_proven') else None
        if explicit not in [None, winner] or retained not in [None, winner]:
            issue('held_rebound_winner_conflict', [e['id'] for e in evidence],
                  {'rebound_team': winner, 'explicit_winner': explicit, 'retention_team': retained})
            continue
        if lo != hi:
            # Preserve raw event clocks; align only the control-action window.
            held['time'] = rebound['time'] = hi
            held['held_rebound_clock_window'] = [lo, hi]
        held['held_awarded_team'] = winner
        held['must_follow_ids'] = sorted(set(held.get('must_follow_ids', []) + [rebound['id']]))
        held['held_rebound_award_requires_box_match'] = True
        held['held_rebound_award_evidence_ids'] = [e['id'] for e in evidence]
        repair('named_rebound_identifies_simultaneous_held_award', evidence,
               'Unique named live rebound and held marker share a clock or differ by at most1s after one compatible miss within5s of the earlier clock. A displaced pair has no intervening live action, foul or deadball; raw clocks stay intact. No nearby turnover, steal, special penalty or competing live event. NCAA Section3 Art2 A.R.1 credits the arrow winner. Rebound and held describe one award, not two transfers. Requires external live-rebound and turnover box reconciliation.')
    return result
