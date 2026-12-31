"""Explicit source clauses that establish order without a count assumption."""
from copy import deepcopy


def _non_turnover_origin(actions, events, shot):
    """Prove the offense entering this clock cannot carry an earlier TO tag.

    A unique ordinary opposing basket grants the offense its entitlement.
    Until the current bucket, only that offense's misses and offensive rebounds
    may follow. Any turnover, other award/control phase or retained basket
    leaves the earlier-origin interpretation open and supplies no dependency.
    """
    earlier = [a for a in actions if a['period'] == shot['period'] and a['time'] < shot['time']]
    anchors = [a for a in earlier if a['kind'] == 'fg' and a['team'] != shot['team']
               and a.get('result') == 'made' and not a.get('retention_candidate')
               and len(a.get('events', [])) == 1 and not a['events'][0].get('canonical_clock')]
    if not anchors:
        return None
    anchor_time = max(a['time'] for a in anchors)
    bucket = [a for a in earlier if a['time'] == anchor_time]
    if len(bucket) != 1 or bucket[0] not in anchors:
        return None
    anchor = bucket[0]
    middle = [a for a in earlier if a['time'] > anchor_time]
    if any(a['team'] != shot['team'] or not (a['kind'] == 'oreb' or
           (a['kind'] == 'fg' and a.get('result') == 'missed')) for a in middle):
        return None
    evidence = [e for a in [anchor] + middle for e in a.get('events', [])]
    if any(e.get('canonical_clock') or e['time'] >= shot['time'] for e in evidence):
        return None
    # A grouped/prealigned action cannot smuggle a later constituent or a
    # future predecessor into an apparent earlier control proof.
    action_index = {e['id']: a for a in actions for e in a.get('events', [])}
    pending = [anchor] + middle
    seen = set()
    while pending:
        current = pending.pop()
        if current['id'] in seen:
            continue
        seen.add(current['id'])
        for predecessor in current.get('must_follow_ids', []):
            prior = action_index.get(predecessor)
            if (prior is None or prior is current or prior['time'] >= shot['time']
                    or any(e['time'] >= shot['time'] or e.get('canonical_clock') for e in prior.get('events', []))):
                return None
            pending.append(prior)
    if any(e['kind'] == 'ft' and e['team'] == anchor['team'] and e['player'] == anchor['player']
           and e['period'] == shot['period'] and anchor_time <= e['time'] <= shot['time']
           and e['time'] - anchor_time <= 15 and e.get('attempts') == 1 for e in events):
        return None  # An ungrouped possible and-one cannot be a definite endpoint.
    # Drawn fouls/steals are omitted from ordinary action lists, but undermine
    # this simple uninterrupted-origin proof even without their partner row.
    if any(e['period'] == shot['period'] and anchor_time <= e['time'] < shot['time']
           and (e['kind'] == 'steal' or e.get('type') == 'Draw Foul') for e in events):
        return None
    return evidence


def constrain_from_turnover_shots(actions, events, repair):
    """Bind an explicitly tagged shot to its unique named same-clock steal.

    Require a positively established non-turnover origin before this bucket,
    one actual opposing turnover and one actual steal by the shot's named
    player. A tag can carry forward from an earlier turnover; clock/name
    coincidence alone never identifies its source. No count selects the edge.
    No event, possession endpoint, or turnover statistic is added or removed.
    """
    result = deepcopy(actions)
    for shot in events:
        if shot['kind'] != 'fg' or 'fromturnover' not in shot['text'].casefold():
            continue
        if shot.get('canonical_clock') or shot['player'].strip().casefold() in ['', 'team', 'coach']:
            continue
        bucket = [e for e in events if (e['period'], e['raw_time']) == (shot['period'], shot['raw_time'])]
        turnovers = [e for e in bucket if e['kind'] == 'to']
        steals = [e for e in bucket if e['kind'] == 'steal' and e['team'] == shot['team']]
        if len(turnovers) != 1 or len(steals) != 1:
            continue
        turnover, steal = turnovers[0], steals[0]
        if turnover['team'] == shot['team'] or steal['player'] != shot['player']:
            continue
        if turnover.get('canonical_clock') or steal.get('canonical_clock'):
            continue
        if any(word in turnover['text'].casefold() for word in
               ['technical', 'deadball', 'laneviolation', 'shotclock', 'offensive']):
            continue
        origin = _non_turnover_origin(result, events, shot)
        if origin is None:
            continue
        targets = [a for a in result if shot['id'] in {e['id'] for e in a.get('events', [])}]
        if len(targets) != 1:
            continue
        target = targets[0]
        if turnover['id'] in {e['id'] for e in target.get('events', [])}:
            continue
        target['must_follow_ids'] = sorted(set(target.get('must_follow_ids', []) + [turnover['id']]))
        repair('explicit_from_turnover_shot_dependency', origin + [turnover, steal, shot],
               {'origin_event_ids': [e['id'] for e in origin],
                'turnover_event_id': turnover['id'], 'steal_event_id': steal['id'], 'shot_event_id': shot['id'],
                'rule': 'A unique prior ordinary opposing made basket followed only by own misses/offensive rebounds establishes a non-turnover origin for the offense entering this clock. The explicitly tagged shot must therefore follow the unique current opposing turnover and named same-shooter steal. Earlier-turnover-origin possibilities, other control/award phases, retained baskets and corrected clocks block this inference. No event or statistic is changed.'})
    return result
