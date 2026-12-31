"""Recover explicit raw-description facts when upstream structured fields disagree."""
import re

FG = {'Three Point Jumper', 'Two Point Jumper', 'Layup', 'Dunk', 'Hook', 'Tip In'}


def canonicalize(rows):
    result, repairs = [], []
    for raw in rows:
        row = dict(raw)
        text = (row.get('event_description') or '').lower()
        match = re.search(r'\b([23])pt\b', text)
        if row.get('event_type') in FG and match and 'wrongbasket' not in text:
            value = int(match[1])
            changes = {}
            if row.get('shot_value') != value:
                changes['shot_value'] = {'source': row.get('shot_value'), 'canonical': value}
                row['shot_value'] = value
            if value == 3 and row['event_type'] != 'Three Point Jumper':
                changes['event_type'] = {'source': row['event_type'], 'canonical': 'Three Point Jumper'}
                row['event_type'] = 'Three Point Jumper'
            elif value == 2 and row['event_type'] == 'Three Point Jumper':
                changes['event_type'] = {'source': row['event_type'], 'canonical': 'Two Point Jumper'}
                row['event_type'] = 'Two Point Jumper'
            if changes:
                repairs.append({'code': 'explicit_description_shot_value', 'event_ids': [row.get('game_play_number')],
                                'detail': {'description': raw.get('event_description'), 'changes': changes}})
        result.append(row)
    return result, repairs
