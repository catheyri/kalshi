"""Corroborate a missing NCAA foul type with a unique native ESPN event."""
from copy import deepcopy
import re
from event_alignment import _name, _seconds


def corroborate_untyped_fouls(rows, references):
    result, repairs = deepcopy(rows), []
    games = {str(r.get('espn_game_id')) for r in rows}
    if len(games) != 1 or games != {str(r.get('game_id')) for r in references} or 'None' in games:
        return result, repairs
    for row in result:
        if row.get('event_type') != 'ERROR CHECK THE EVENT':
            continue
        match = re.fullmatch(r'(.+),\s*foul\s*;?\s*', row.get('event_description') or '', re.I)
        if not match or row.get('_canonical_clock') is not None:
            continue
        player, clock = _name(match[1]), _seconds(row.get('clock'))
        sides = [s for s in ['home', 'away'] if row.get(s) == row.get('event_team')]
        if len(sides) != 1 or clock is None:
            continue
        team = row.get(sides[0] + '_espn_team_id')
        if team is None:
            continue
        peers = []
        for other in rows:
            m = re.fullmatch(r'(.+),\s*foul(?:\s.*)?', other.get('event_description') or '', re.I)
            if not m or _name(m[1]) != player:
                continue
            if (other.get('period'), _seconds(other.get('clock')), other.get('event_team')) != (row['period'], clock, row['event_team']):
                continue
            text = (other.get('event_description') or '').casefold()
            if other.get('event_type') == 'ERROR CHECK THE EVENT' or (other.get('event_type') == 'Commits Foul' and not any(x in text for x in ['technical', 'flagrant'])):
                peers.append(other)
        if len(peers) != 1:
            continue
        candidates = []
        for ref in references:
            m = re.fullmatch(r'Foul on (.+)\.', ref.get('text') or '', re.I)
            if (ref.get('type_text') == 'PersonalFoul' and m and _name(m[1]) == player and
                (ref.get('period_number'), _seconds(ref.get('clock_display_value')), str(ref.get('team_id'))) == (row['period'], clock, str(team))):
                candidates.append(ref)
        if len(candidates) != 1:
            continue
        ref = candidates[0]
        row['event_type'] = 'Commits Foul'
        repairs.append({'code': 'cross_source_missing_foul_type', 'event_ids': [row['game_play_number']],
                        'detail': {'source_type': 'ERROR CHECK THE EVENT', 'canonical_type': 'Commits Foul',
                                   'source_description': row['event_description'], 'reference_event_id': ref.get('id'),
                                   'reference_type': ref['type_text'], 'reference_text': ref['text'],
                                   'rule': 'Unique exact player/team/period/original-clock match to native PersonalFoul. Preserve text, counts and every source row; no award or penalty class is invented.'}})
    return result, repairs
