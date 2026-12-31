"""Recorded defensive lane credits during an actual ordinary FT award.

Keep the raw turnover statistic. A lane violation by the non-shooting side
inside a uniquely identified complete FT administration is not a live control
transfer. No nullified shot, replacement attempt, or extra possession is added.
"""
from copy import deepcopy


def classify_defensive_lane_credits(actions, events, repair):
    result = deepcopy(actions)
    for turnover in result:
        if turnover['kind'] != 'to' or 'laneviolation' not in turnover['text'].casefold():
            continue
        key = turnover['period'], turnover['time']
        bucket = [a for a in result if (a['period'], a['time']) == key]
        trips = [a for a in bucket if a['kind'] == 'ft_trip' and a['team'] != turnover['team']]
        if len(trips) != 1:
            continue
        trip = trips[0]
        shots = trip.get('events', [])
        total = trip.get('attempts')
        if (total not in (1, 2, 3) or len(shots) != total
                or any(e['kind'] != 'ft' or e.get('attempts') != total or e['time'] != key[1] for e in shots)
                or sorted(e.get('attempt') or 0 for e in shots) != list(range(1, total + 1))):
            continue
        fouls = [e for e in events if e['type'] == 'Commits Foul' and not e.get('special')
                 and (e['period'], e['time'], e['team']) == (*key, turnover['team'])
                 and (e.get('award') == total or (total in (1, 2) and 'oneandone' in e['text'].casefold()))]
        if len(fouls) != 1:
            continue
        foul = fouls[0]
        drawn = [e for e in events if e['type'] == 'Draw Foul'
                 and (e['period'], e['time'], e['team'], e['player']) == (*key, trip['team'], trip['player'])
                 and abs(e['id'] - foul['id']) <= 4]
        if len(drawn) != 1:
            continue
        if any(a['id'] not in [trip['id'], turnover['id']] and a['kind'] in
               {'fg', 'ft_trip', 'and_one', 'to', 'held', 'technical_ft', 'retained_ft', 'statistical_to'} for a in bucket):
            continue
        if any(e['period'] == key[0] and e['time'] == key[1] and e.get('special') for e in events):
            continue
        if not min(foul['id'], min(e['id'] for e in shots)) <= turnover['id'] <= max(e['id'] for e in shots):
            continue
        turnover['kind'] = 'statistical_to'
        turnover['defensive_lane_administration'] = True
        turnover['defensive_lane_award_ids'] = [foul['id']] + [e['id'] for e in shots]
        repair('defensive_lane_violation_statistical_credit', turnover['events'] + shots + fouls + drawn,
               'Explicit defensive lane violation lies within one same-clock complete numbered ordinary FT award with a uniquely matched drawn shooter. Preserve the actual TO/FTA/points; the violation does not end another live possession. Competing phases, special penalties and incomplete attempts do not qualify.')
    return result
