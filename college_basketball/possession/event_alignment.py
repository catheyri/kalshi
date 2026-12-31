"""Exact raw-event identity joins for corroborating clock repair candidates.

No fuzzy player matching, possession fields, running scores or box-fit is used.
A clock difference is a candidate, not proof ESPN is correct. Call only as a
fallback for failed NCAA chronology, then require a complete control path and
all independent score/stat gates before approving pace. Raw rows remain intact.
"""
from collections import defaultdict, Counter
import re
import unicodedata


def _name(value):
    value = unicodedata.normalize('NFKD', value or '').casefold()
    return ''.join(ch for ch in value if ch.isalnum())


def _seconds(clock):
    try:
        minutes, seconds = str(clock).split(':')
        minutes, seconds = int(minutes), float(seconds)
        if minutes < 0 or not 0 <= seconds < 60:
            return None
        return minutes * 60 + seconds
    except (ValueError, TypeError):
        return None


def _family(text):
    lower = text.casefold().replace(' ', '')
    if 'layup' in lower:
        return 'layup'
    if 'dunk' in lower or 'alleyoop' in lower:
        return 'dunk'
    if 'tip' in lower:
        return 'tip'
    if 'hook' in lower:
        return 'hook'
    if 'jump' in lower or 'floater' in lower:
        return 'jumper'
    return None


def _ncaa_identity(row):
    period = row.get('period')
    actor = row.get('event_team')
    side = 'home' if actor == row.get('home') else 'away' if actor == row.get('away') else None
    team = row.get(side + '_espn_team_id') if side else None
    if period is None or team is None:
        return None
    text = row.get('event_description') or ''
    kind = row.get('event_type')
    if kind in ['Three Point Jumper', 'Two Point Jumper', 'Layup', 'Dunk', 'Hook', 'Tip In']:
        match = re.match(r'^(.*?),\s*([23])pt\s+(.+)$', text, re.I)
        if not match:
            return None
        player, value, desc = match.groups()
        value = int(value)
        result = 'made' if re.search(r'\bmade\b', desc, re.I) else 'missed' if re.search(r'\bmissed\b', desc, re.I) else None
        family = _family(desc)
        if result is None or family is None or row.get('shot_value') != value or row.get('event_result') != result:
            return None  # Field/text conflict needs separate review, not a clock join.
        detail = ('fg', family, result, value)
    elif kind=='Free Throw':
        match=re.match(r'^(.*?),\s*freethrow\s+([123])\s*of\s*([123])\b(.*)$',text,re.I)
        if not match:return None
        player,attempt,total,desc=match.groups()
        result='made' if re.search(r'\bmade\b',desc,re.I) else 'missed' if re.search(r'\bmissed\b',desc,re.I) else None
        if result is None or row.get('event_result')!=result or row.get('shot_value')!=1 or int(attempt)>int(total):return None
        detail=('ft',f'{attempt}of{total}',result,1)
    elif kind=='Commits Foul':
        match=re.match(r'^(.*?),\s*foul\s+(personal|offensive)\b',text,re.I)
        if not match or any(x in text.casefold() for x in ['technical','flagrant','double','simultaneous','challenge','classa','classb','fighting','unsportsmanlike']):return None
        player=match[1]
        category='offensive' if 'offensive' in text.casefold() else 'personal'
        detail=('foul',category,None,None)
    elif kind in ['Offensive Rebound', 'Defensive Rebound']:
        match = re.match(r'^(.*?),\s*rebound\s+(offensive|defensive)\b', text, re.I)
        if not match or 'deadball' in text.casefold():
            return None
        player = match[1]
        detail = ('oreb' if kind == 'Offensive Rebound' else 'dreb', None, None, None)
    elif kind == 'Steal':
        match = re.match(r'^(.*?),\s*steal\b', text, re.I)
        if not match:
            return None
        player = match[1]
        detail = ('steal', None, None, None)
    elif kind == 'Turnover':
        match = re.match(r'^(.*?),\s*turnover\b', text, re.I)
        if not match:
            return None
        player = match[1]
        detail = ('to', None, None, None)
    else:
        return None
    player = _name(player)
    if player in ['', 'team', 'coach']:
        return None  # Team-name alias matching is deliberately not guessed.
    return period, str(team), player, *detail


def _espn_identity(row):
    period, team = row.get('period_number'), row.get('team_id')
    if period is None or team is None:
        return None
    text = row.get('text') or ''
    made = re.match(r'^(.+?)\s+(made|makes|missed|misses)\s+(.+)$', text, re.I)
    free=re.match(r'^(.+?)\s+(made|makes|missed|misses)\s+free\s*throw\s+([123])\s*(?:of|/|-of-)\s*([123])\s*\.?$',text,re.I)
    foul=re.match(r'^(?:Personal\s+|Offensive\s+)?Foul on\s+(.+?)\.?$',text,re.I)
    if free:
        player,verb,attempt,total=free.groups();result='made' if verb.lower() in ['made','makes'] else 'missed'
        if int(attempt)>int(total) or (result=='made' and row.get('score_value') not in [None,1]):return None
        detail=('ft',f'{attempt}of{total}',result,1)
    elif foul and row.get('type_text') in ['PersonalFoul','OffensiveFoul','Offensive Foul']:
        player=foul[1];category='offensive' if 'offensive' in row['type_text'].lower() else 'personal'
        detail=('foul',category,None,None)
    elif made and not re.search(r'free\s*throw',made[3],re.I):
        player, result, desc = made.groups()
        result='made' if result.lower() in ['made','makes'] else 'missed'
        family = _family(desc)
        value = 3 if 'three point' in desc.casefold() else 2
        if family is None:
            return None
        # raw score_value is authoritative only for made shots; do not infer
        # missed-shot value from provider's derived shot_value/points_attempted.
        if result.lower() == 'made' and row.get('score_value') not in [None, value]:
            return None
        detail = ('fg', family, result.lower(), value)
    else:
        rebound = re.match(r'^(.+?)\s+(Offensive|Defensive) Rebound\.?$', text, re.I)
        turnover = re.match(r'^(.+?)\s+Turnover\.?$', text, re.I)
        steal = re.match(r'^(.+?)\s+Steal\.?$', text, re.I)
        if rebound:
            player = rebound[1]
            detail = ('oreb' if rebound[2].lower() == 'offensive' else 'dreb', None, None, None)
        elif steal:
            player = steal[1]
            detail = ('steal', None, None, None)
        elif turnover:
            player = turnover[1]
            detail = ('to', None, None, None)
        else:
            return None
    player = _name(player)
    if not player or player in ['team', 'coach']:
        return None
    return period, str(team), player, *detail


def _valid_clock(row, espn=False):
    period = row.get('period_number' if espn else 'period')
    sec = _seconds(row.get('clock_display_value' if espn else 'clock'))
    return sec is not None and isinstance(period, int) and period >= 1 and sec <= (1200 if period <= 2 else 300)


def cross_source_scoring_foul_phases(rows, espn_rows):
    """Exact raw-source agreement on basket -> own foul -> opposing FT phase."""
    out=[dict(r) for r in rows];repairs=[]
    left_games={str(r.get('espn_game_id')) for r in rows}
    right_games={str(r.get('game_id')) for r in espn_rows}
    if len(left_games)!=1 or left_games!=right_games or 'None' in left_games:return out,repairs
    left,right=defaultdict(list),defaultdict(list)
    for row in out:
        if _valid_clock(row):left[(row['period'],_seconds(row['clock']))].append(row)
    for row in espn_rows:
        if _valid_clock(row,True):right[(row['period_number'],_seconds(row['clock_display_value']))].append(row)
    for clock,bucket in left.items():
        fouls=[r for r in bucket if r.get('event_type')=='Commits Foul']
        if len(fouls)!=1:continue
        foul=fouls[0];fkey=_ncaa_identity(foul)
        award=re.search(r'([23])freethrow',foul.get('event_description') or '',re.I)
        if not fkey or fkey[3:5]!=('foul','personal') or not award:continue
        total=int(award[1]);fid=foul.get('game_play_number')
        if not isinstance(fid,int):continue
        goals=[r for r in bucket if r.get('event_team')==foul.get('event_team')
               and r.get('event_result')=='made' and (_ncaa_identity(r) or (None,)*4)[3]=='fg'
               and isinstance(r.get('game_play_number'),int) and r['game_play_number']<fid]
        if len(goals)!=1:continue
        goal=goals[0];gkey=_ncaa_identity(goal)
        shots=[r for r in bucket if r.get('event_type')=='Free Throw']
        keys=[_ncaa_identity(r) for r in shots]
        if len(shots)!=total or any(k is None for k in keys):continue
        identities={k[:3] for k in keys}
        if len(identities)!=1 or next(iter(identities))[1]==fkey[1]:continue
        if sorted(k[4] for k in keys)!=[f'{n}of{total}' for n in range(1,total+1)]:continue
        if any(not isinstance(r.get('game_play_number'),int) for r in shots):continue
        drawn=[r for r in bucket if r.get('event_type')=='Draw Foul' and r.get('event_team')==shots[0]['event_team']
               and _name((r.get('event_description') or '').split(',',1)[0])==keys[0][2]]
        if len(drawn)!=1:continue
        refs=right.get(clock,[])
        rf=[r for r in refs if _espn_identity(r)==fkey];rg=[r for r in refs if _espn_identity(r)==gkey]
        if len(rf)!=1 or len(rg)!=1:continue
        if sum('foul' in str(r.get('type_text','')).casefold() for r in refs)!=1:continue
        rshots=[]
        for ref in refs:
            match=re.fullmatch(r'(.+?)\s+(made|makes|missed|misses)\s+free\s*throw(?:\s+[123]\s*(?:of|/|-of-)\s*[123])?\s*\.?',ref.get('text') or '',re.I)
            if not match:continue
            player,verb=match.groups();result='made' if verb.casefold() in ['made','makes'] else 'missed'
            if result=='made' and ref.get('score_value') not in [None,1]:continue
            rshots.append((ref,(ref['period_number'],str(ref.get('team_id')),_name(player)),result))
        if len(rshots)!=total or {x[1] for x in rshots}!=identities:continue
        if Counter(k[5] for k in keys)!=Counter(x[2] for x in rshots):continue
        numbered=[re.search(r'free\s*throw\s+([123])\s*(?:of|/|-of-)\s*([123])',x[0].get('text') or '',re.I) for x in rshots]
        if any(numbered) and (not all(numbered) or sorted(int(n[1]) for n in numbered)!=list(range(1,total+1))
                              or any(int(n[2])!=total for n in numbered)):continue
        if all(numbered) and {f'{n[1]}of{n[2]}':x[2] for n,x in zip(numbered,rshots)}!={k[4]:k[5] for k in keys}:continue
        def sequence(row):
            try:return int(row['sequence_number'])
            except (KeyError,ValueError,TypeError):return None
        sequences=[sequence(rg[0]),sequence(rf[0])]+[sequence(x[0]) for x in rshots]
        if None in sequences or len(set(sequences))!=len(sequences):continue
        if not sequences[0]<sequences[1]<min(sequences[2:]):continue
        foul['_must_follow_ids']=sorted(set(foul.get('_must_follow_ids',[])+[goal['game_play_number']]))
        repairs.append({'code':'cross_source_scoring_foul_phase','event_ids':[goal['game_play_number'],fid]+[r['game_play_number'] for r in shots],
                        'detail':{'espn_event_ids':[rg[0].get('id'),rf[0].get('id')]+[x[0].get('id') for x in rshots],
                                  'period':clock[0],'clock':foul['clock'],
                                  'evidence':'Both raw sources order the uniquely identified made basket by the fouling team before its ordinary foul and the complete opposing FT award. The made basket belongs to the preceding live phase; all clocks and statistics remain unchanged.'}})
    return out,repairs


def cross_source_event_clocks(rows, espn_rows):
    """Return copied rows with _canonical_clock candidates and repair records.

    Match unique identities per period first. Repeated identities are joined
    only at a unique equal clock, or uniquely between two already matched
    non-crossing raw event anchors. No ordinal/fuzzy join of remaining duplicate
    actions is permitted. Changed clocks require full downstream validation.
    """
    ncaa_ids = {str(r['espn_game_id']) for r in rows if r.get('espn_game_id') is not None}
    espn_ids = {str(r['game_id']) for r in espn_rows if r.get('game_id') is not None}
    if len(ncaa_ids) > 1 or len(espn_ids) > 1 or (ncaa_ids and espn_ids and ncaa_ids != espn_ids):
        return [dict(r) for r in rows], []
    left = [r for r in sorted(rows, key=lambda r: r.get('game_play_number') or 0) if _valid_clock(r)]
    right = [r for r in sorted(espn_rows, key=lambda r: r.get('game_play_number') or 0) if _valid_clock(r, True)]
    lk, rk = [_ncaa_identity(r) for r in left], [_espn_identity(r) for r in right]
    lgroup, rgroup = defaultdict(list), defaultdict(list)
    for i, key in enumerate(lk):
        if key:
            lgroup[key].append(i)
    for i, key in enumerate(rk):
        if key:
            rgroup[key].append(i)
    matches, methods = {}, {}
    for key, indices in lgroup.items():
        other = rgroup.get(key, [])
        if len(indices) == len(other) == 1:
            matches[indices[0]], methods[indices[0]] = other[0], 'unique_identity_in_period'
            continue
        # Clock anchors do not repair anything themselves but disambiguate
        # surrounding repeated events without comparing provider ownership.
        clocks = {_seconds(left[i]['clock']) for i in indices}
        for clock in clocks:
            a = [i for i in indices if _seconds(left[i]['clock']) == clock]
            b = [j for j in other if _seconds(right[j]['clock_display_value']) == clock]
            if len(a) == len(b) == 1:
                matches[a[0]], methods[a[0]] = b[0], 'unique_identity_and_equal_clock'
    # Crossed source ordering is not evidence for ordinal disambiguation. Use
    # only neighboring anchors whose source order agrees in both streams.
    for _ in range(4):
        added = {}
        used = set(matches.values())
        for period in sorted({r['period'] for r in left}):
            anchors = sorted((i, j) for i, j in matches.items() if left[i]['period'] == period)
            for (li, ri), (lj, rj) in zip(anchors, anchors[1:]):
                if ri >= rj:
                    continue
                ls, rs = defaultdict(list), defaultdict(list)
                for i in range(li + 1, lj):
                    if i not in matches and lk[i] and left[i]['period'] == period:
                        ls[lk[i]].append(i)
                for j in range(ri + 1, rj):
                    if j not in used and rk[j] and right[j]['period_number'] == period:
                        rs[rk[j]].append(j)
                for key, candidates in ls.items():
                    if len(candidates) == len(rs.get(key, [])) == 1 and len(lgroup[key]) == len(rgroup.get(key, [])):
                        i, j = candidates[0], rs[key][0]
                        if i not in added and j not in added.values():
                            added[i] = j
        if not added:
            break
        for i, j in added.items():
            matches[i], methods[i] = j, 'unique_identity_between_matched_source_anchors'
    replacements, repairs = {}, []
    for i, j in sorted(matches.items()):
        original, reference = left[i], right[j]
        old, new = _seconds(original['clock']), _seconds(reference['clock_display_value'])
        if old == new:
            continue
        eid = original['game_play_number']
        replacements[eid] = reference['clock_display_value']
        repairs.append({'code': 'cross_source_event_clock', 'event_ids': [eid], 'detail': {
            'match': methods[i], 'identity': lk[i], 'original_ncaa_clock': original['clock'],
            'canonical_clock': reference['clock_display_value'], 'clock_difference_seconds': new - old,
            'ncaa_text': original.get('event_description'), 'espn_game_play_number': reference.get('game_play_number'),
            'espn_play_id': reference.get('id'), 'espn_text': reference.get('text'),
            'acceptance_requirement': 'Candidate only: retain original raw clock; require a complete event graph, invariant counts, and independent score/stat checks. Never approve solely because ESPN differs.'}})
    return [{**r, **({'_canonical_clock': replacements[r['game_play_number']]} if r['game_play_number'] in replacements else {})} for r in rows], repairs
