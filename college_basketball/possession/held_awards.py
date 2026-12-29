"""Attach explicitly reported held-ball winners from independent raw events.

Matching uses game, period and the exact displayed clock, never a provider's
possession labels. NCAA event teams and clocks remain unchanged. Ambiguous,
missing or contradictory identities leave the held-ball outcome unresolved.
"""

from collections import defaultdict
from decimal import Decimal, InvalidOperation
import re
import unicodedata


def _name(value):
    return ''.join(c for c in unicodedata.normalize('NFKD', str(value or '')).casefold() if c.isalnum())


def _identifier(value):
    if isinstance(value, bool) or value is None:
        return None
    value = str(value).strip()
    return str(int(value)) if re.fullmatch(r'\d+', value) else None


def _clock(value, period):
    match = re.fullmatch(r'(\d{1,2}):(\d{1,2}(?:\.\d+)?)', str(value or ''))
    if not match:
        return None
    try:
        seconds = Decimal(match[2])
        total = 60 * Decimal(match[1]) + seconds
        return total if 0 <= seconds < 60 and total <= (1200 if period <= 2 else 300) else None
    except InvalidOperation:
        return None


def _key(row, ncaa):
    gid = _identifier(row.get('espn_game_id' if ncaa else 'game_id'))
    period = _identifier(row.get('period' if ncaa else 'period_number'))
    if gid is None or period is None or int(period) < 1:
        return None
    period = int(period)
    clock = _clock(row.get('clock' if ncaa else 'clock_display_value'), period)
    return (gid, period, clock) if clock is not None else None


def _held(row):
    return ('jumpball' in _name(row.get('event_type')) and
            re.search(r'\bjumpball\s+heldball\b', row.get('event_description') or '', re.I) is not None)


def _jump(row):
    return (_identifier(row.get('type_id')) == '615' or _name(row.get('type_text')) == 'jumpball' or
            re.match(r'\s*Jump\s+Ball\b', row.get('text') or '', re.I) is not None)


def _explicit(row):
    if _identifier(row.get('type_id')) != '615' or _name(row.get('type_text')) != 'jumpball':
        return None
    match = re.fullmatch(r'\s*Jump\s+Ball\s+(won|lost)\s+by\s+(.+?)\s*[.!]?\s*', row.get('text') or '', re.I)
    team = _identifier(row.get('team_id'))
    if match is None or team is None or _identifier(row.get('id')) is None:
        return None
    sides = [side for side in ['home', 'away'] if _identifier(row.get(side + '_team_id')) == team]
    if len(sides) != 1:
        return None
    side = sides[0]
    names = set()
    for suffix in ['_team_name', '_team_name_alt', '_team_abbrev']:
        value = row.get(side + suffix)
        if value:
            names.add(_name(value))
            if row.get(side + '_team_mascot'):
                names.add(_name(str(value) + ' ' + str(row[side + '_team_mascot'])))
    if _name(match[2]) not in names:
        return None
    return match[1].lower(), team


def cross_source_held_awards(rows, espn_rows):
    """Return row copies with ``_held_awarded_team`` and audited repair records.

    A unique NCAA held-ball row must have a unique explicit ESPN winner at the
    same game/period/exact clock. An optional loser row must name the opponent.
    The winner text must agree with ESPN's team identity, and both source team
    sets must agree. There is no inference from the NCAA held event's team.
    """
    identities = defaultdict(set)
    ncaa, references = defaultdict(list), defaultdict(list)
    for row in rows:
        key = _key(row, True)
        if key is None:
            continue
        identities[key[0]].add((row.get('home'), row.get('away'),
                                _identifier(row.get('home_espn_team_id')),
                                _identifier(row.get('away_espn_team_id'))))
        if _held(row):
            ncaa[key].append(row)
    for row in espn_rows:
        key = _key(row, False)
        if key is not None and _jump(row):
            references[key].append(row)
    replacements, repairs = {}, []
    for key, candidates in ncaa.items():
        if len(candidates) != 1 or len(identities[key[0]]) != 1:
            continue
        row = candidates[0]
        home, away, home_id, away_id = next(iter(identities[key[0]]))
        if not home or not away or home == away or home_id is None or away_id is None or home_id == away_id:
            continue
        ref_rows = references.get(key, [])
        parsed = [_explicit(ref) for ref in ref_rows]
        if not parsed or any(item is None for item in parsed):
            continue
        winners = [(ref, item[1]) for ref, item in zip(ref_rows, parsed) if item[0] == 'won']
        losers = [item[1] for item in parsed if item[0] == 'lost']
        if len(winners) != 1 or len(losers) > 1:
            continue
        ref, winner_id = winners[0]
        source_teams = {_identifier(ref.get('home_team_id')), _identifier(ref.get('away_team_id'))}
        if source_teams != {home_id, away_id} or any(loser not in source_teams - {winner_id} for loser in losers):
            continue
        if any({_identifier(r.get('home_team_id')), _identifier(r.get('away_team_id'))} != source_teams for r in ref_rows):
            continue
        awarded_team = home if winner_id == home_id else away
        if row.get('_held_awarded_team') not in [None, awarded_team]:
            continue
        event_id = row.get('game_play_number')
        if _identifier(event_id) is None:
            continue
        replacements[id(row)] = awarded_team
        repairs.append({'code': 'cross_source_held_ball_award', 'event_ids': [event_id],
                        'detail': {'match': 'unique game/period/exact clock and explicit raw winner text with verified team identity',
                                   'game_id': key[0], 'period': key[1], 'ncaa_clock': row.get('clock'),
                                   'ncaa_event_team': row.get('event_team'), 'awarded_team': awarded_team,
                                   'espn_play_id': ref.get('id'), 'espn_game_play_number': ref.get('game_play_number'),
                                   'espn_clock': ref.get('clock_display_value'), 'espn_text': ref.get('text'),
                                   'source_event_team_differs': row.get('event_team') != awarded_team}})
    return ([{**row, **({'_held_awarded_team': replacements[id(row)]} if id(row) in replacements else {})}
             for row in rows], repairs)
