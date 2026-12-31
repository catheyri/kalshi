"""Narrow cross-source clock corrections with explicit source-event evidence.

No provider possession fields are read. Original NCAA rows, play IDs and clocks
remain unchanged; a private canonical-clock field supplies independently matched
clock metadata to the reconstructor. Missing or non-unique matches fail closed.
"""
import re
import unicodedata


def _name(value):
    value = unicodedata.normalize('NFKD', value or '').casefold()
    return ''.join(c for c in value if c.isalnum())


def _seconds(value):
    try:
        m,s = str(value).split(':')
        m,s = int(m),float(s)
        return 60*m+s if m>=0 and 0<=s<60 else None
    except (ValueError,TypeError):
        return None


def _ncaa_key(row):
    text = row.get('event_description') or ''
    if row.get('event_type')!='Commits Foul' or ',' not in text:
        return None
    kind = 'technical' if 'technical' in text.casefold() else 'flagrant' if 'flagrant' in text.casefold() else None
    if not kind:
        return None
    actor = row.get('event_team')
    side = 'home' if actor==row.get('home') else 'away' if actor==row.get('away') else None
    team_id = row.get(side+'_espn_team_id') if side else None
    if team_id is None:
        return None
    name = _name(text.split(',',1)[0])
    if name in ['team','coach','']:
        return None
    return row.get('period'),str(team_id),name,kind


def _espn_key(row):
    text = row.get('text') or ''
    match = re.fullmatch(r'\s*(Technical|Flagrant(?:\s+[12])?)\s+Foul\s+on\s+(.+?)\.?\s*',text,re.I)
    if not match or row.get('team_id') is None:
        return None
    kind = 'technical' if match[1].lower()=='technical' else 'flagrant'
    return row.get('period_number'),str(row['team_id']),_name(match[2]),kind


def cross_source_penalty_clocks(rows, espn_rows):
    """Return copied rows plus repair records; use unique event-identity joins.

    Only apply a differing reference clock when the original clock has no
    opposite-team FT or offsetting technical nearby, and the reference clock
    supplies such a penalty-administration context. A score/box mismatch cannot
    motivate or select a correction.
    """
    ncaa,espn = {},{}
    for row in rows:
        key = _ncaa_key(row)
        if key:
            ncaa.setdefault(key,[]).append(row)
    for row in espn_rows:
        key = _espn_key(row)
        if key:
            espn.setdefault(key,[]).append(row)
    proposals = {}
    for key, candidates in ncaa.items():
        if len(candidates)!=1 or len(espn.get(key,[]))!=1:
            continue
        original,reference=candidates[0],espn[key][0]
        old,new=_seconds(original.get('clock')),_seconds(reference.get('clock_display_value'))
        limit=1200 if key[0] in [1,2] else 300
        if old is None or new is None or new>limit or new==old:
            continue
        proposals[original['game_play_number']] = (original,reference,new)
    repairs, replacements = [],{}
    for eid,(row,ref,new) in proposals.items():
        old=_seconds(row['clock'])
        others=[x for x in rows if x.get('period')==row['period'] and x.get('event_team')!=row.get('event_team')]
        def has_context(clock, canonical):
            for other in others:
                sec=proposals[other['game_play_number']][2] if canonical and other['game_play_number'] in proposals else _seconds(other.get('clock'))
                if sec is None:
                    continue
                if other.get('event_type')=='Free Throw' and abs(sec-clock)<=5:
                    return True
                desc=(other.get('event_description') or '').casefold()
                if other.get('event_type')=='Commits Foul' and 'technical' in desc and abs(sec-clock)<=2:
                    return True
            return False
        if has_context(old,False) or not has_context(new,True):
            continue
        replacements[eid] = ref['clock_display_value']
        repairs.append({'code':'cross_source_penalty_clock','event_ids':[eid],
                        'detail':{'match':'unique player/team/foul-type/period in both sources',
                                  'original_ncaa_clock':row['clock'],'canonical_clock':ref['clock_display_value'],
                                  'espn_game_play_number':ref.get('game_play_number'),'espn_play_id':ref.get('id'),
                                  'espn_text':ref.get('text'),
                                  'reason':'Reference clock restores an observed FT or opposing-technical administration context absent at the source clock.'}})
    copied=[{**row,**({'_canonical_clock':replacements[row['game_play_number']]} if row['game_play_number'] in replacements else {})} for row in rows]
    return copied,repairs
