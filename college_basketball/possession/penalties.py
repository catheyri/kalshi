"""Associate foul penalties with recorded FTs without using possession labels.

The association is a small exhaustive matching problem. Equal opposing penalties
can offset, ordinary penalties constrain the shooter using a uniquely adjacent
foul-drawn record, and all recorded attempts must be accounted for. Ambiguous
associations pass only when their control-action signatures are identical.
"""
from collections import Counter, defaultdict


def retained(foul):
    return 'flagrant' in foul['text'].lower() or 'contactdeadball' in foul['text'].lower()


def award(foul):
    if foul.get('award'):
        return foul['award']
    lower = foul['text'].lower()
    return 1 if 'classb' in lower else 2


def split_ft_groups(shots, events, issue, repair):
    """Split repeated complete numbered cycles; never infer absent attempts."""
    ordered = sorted(shots, key=lambda e: e['id'])
    numbers = [e['attempt'] for e in ordered]
    n = ordered[0]['attempts']
    if None in numbers or not n or len(set(numbers)) == len(numbers):
        return [shots]
    if n==2 and len(ordered)==4 and numbers==[1,1,2,2] and len({e['result'] for e in ordered[2:]})==1:
        fouls=[e for e in events if e['type']=='Commits Foul' and e['period']==ordered[0]['period']
               and e['time']==ordered[0]['time'] and e['team']!=ordered[0]['team']
               and (e['special'] or e.get('award')==2)]
        if len(fouls)>=2 and any(e['special'] for e in fouls):
            pairings=[[[ordered[0]['id'],ordered[2]['id']],[ordered[1]['id'],ordered[3]['id']]],
                      [[ordered[0]['id'],ordered[3]['id']],[ordered[1]['id'],ordered[2]['id']]]]
            # Both possible partitions contain two complete trips at the same
            # team/clock, with identical terminal outcomes and overlapping
            # source intervals. Their control signatures are identical; no
            # particular first/final-shot or penalty pairing is asserted.
            parts=[[ordered[0],ordered[2]],[ordered[1],ordered[3]]]
            for part in parts:
                part[0]['compound_ft_control_multiset']=True
                part[0]['compound_ft_pairing_options']=pairings
                part[0]['compound_ft_event_ids']=[e['id'] for e in ordered]
                part[0]['ft_pairing_identity_uncertain']=True
            repair('compound_numbered_ft_control_multiset',ordered+fouls,
                   'Interleaved 1,1,2,2 attempts admit exactly two complete partitions. Both share team, clock, overlapping source intervals and identical final-shot outcomes, so the FT control multiset is invariant. Preserve all four attempts and both pairing options; exact pairing and penalty attribution remain unasserted. Require complete graph count agreement.')
            return parts
    chunks = [ordered[i:i+n] for i in range(0, len(ordered), n)]
    complete_prefix = all(sorted(e['attempt'] for e in chunk) == list(range(1,n+1)) for chunk in chunks[:-1])
    final_numbers = sorted(e['attempt'] for e in chunks[-1])
    complete_last = final_numbers == list(range(1,n+1))
    partial_last = final_numbers == list(range(1,len(final_numbers)+1)) and any(
        e['kind']=='ft' and e['period']==ordered[0]['period'] and e['team']==ordered[0]['team']
        and e['player']==ordered[0]['player'] and e['attempts']==n and e['attempt']==len(final_numbers)+1
        and 0 < e['time']-ordered[0]['time'] <= 15 for e in events)
    if len(chunks) > 1 and complete_prefix and (complete_last or partial_last):
        # Require multiple actual foul awards nearby; duplicate event rows alone
        # are not evidence of a second trip.
        fouls = [e for e in events if e['type'] == 'Commits Foul' and e['period'] == ordered[0]['period']
                 and e['team'] != ordered[0]['team'] and abs(e['time'] - ordered[0]['time']) <= 5
                 and (e['special'] or e.get('award') or 'oneandone' in e['text'].lower())]
        if len(fouls) >= len(chunks):
            repair('repeated_numbered_ft_trips', shots,
                   'Multiple recorded foul awards and complete successive numbered cycles (possibly a complementary drifted suffix); preserve every attempt and separate the trips.')
            return chunks
    return [shots]


def repair_numbered_penalty_groups(groups, events, repair):
    """Recover complete source-number cycles split by a replacement shooter.

    This is deliberately limited to one ordinary award followed by one
    retained-ball award. Both complete numbered cycles and their initially
    fouled shooters must be explicit. No shooter name or statistic is changed.
    """
    buckets=defaultdict(list)
    for shots in groups:
        first=shots[0]
        buckets[(first['period'],first['time'],first['team'],first['attempts'])].append(shots)
    result=[]
    for (period,time,team,n),bucket in buckets.items():
        raw=sorted([e for shots in bucket for e in shots],key=lambda e:e['id'])
        fouls=[e for e in events if e['type']=='Commits Foul' and e['period']==period and e['team']!=team
               and abs(e['time']-time)<=2 and (e['special'] or e.get('award') or 'oneandone' in e['text'].lower())]
        ordinary=[f for f in fouls if not f['special']]
        retained_fouls=[f for f in fouls if retained(f)]
        technical=[f for f in fouls if f['special'] and not retained(f)]
        if (n in [2,3] and len(raw)==2*n and len(bucket)>=2 and len(fouls)==2
            and len(ordinary)==len(technical)==1):
            first,second=raw[:n],raw[n:]
            sequence=list(range(1,n+1))
            drawn=_drawn(ordinary[0],events)
            live=any(e['period']==period and raw[0]['id']<e['id']<raw[-1]['id']
                     and e['kind'] in ['fg','oreb','dreb','to','held','jump_win','own_basket'] for e in events)
            if (all([e['attempt'] for e in part]==sequence for part in [first,second])
                and not live and drawn and {e['player'] for e in first}=={drawn}
                and drawn in {e['player'] for e in second} and len({e['player'] for e in second})>1
                and max(ordinary[0]['id'],technical[0]['id'])<raw[0]['id']
                and (ordinary[0].get('award') or (2 if 'oneandone' in ordinary[0]['text'].lower() else None))==n
                and award(technical[0])==n):
                first[0]['numbered_cycle_award_id']=technical[0]['id']
                second[0]['numbered_cycle_award_id']=ordinary[0]['id']
                result.extend([first,second])
                repair('replacement_shooter_after_technical_penalty',raw+fouls,
                       'Two complete consecutive numbered cycles share the uniquely identified ordinary foul-drawn player. Both awards were recorded before either trip; Rule 8-6-3 administers the technical before the resumed ordinary cycle, whose first attempt has a different recorded shooter. Preserve all shooter credits and FT events; replacement cause is unknown.')
                continue
        if n not in [2,3] or len(raw)!=2*n or len(bucket)<2 or len(fouls)!=2 or len(ordinary)!=1 or len(retained_fouls)!=1:
            result.extend(bucket)
            continue
        first,second=raw[:n],raw[n:]
        sequence=list(range(1,n+1))
        complete=all([e['attempt'] for e in part]==sequence for part in [first,second])
        shooters=(_drawn(ordinary[0],events),_drawn(retained_fouls[0],events))
        live=any(e['period']==period and raw[0]['id']<e['id']<raw[-1]['id']
                 and e['kind'] in ['fg','oreb','dreb','to','held','jump_win','own_basket'] for e in events)
        if (not complete or live or shooters!=(first[0]['player'],second[0]['player'])
            or len({e['player'] for e in second})!=1 or first[0]['player']==second[0]['player']
            or any(e['attempts']!=n for e in raw)
            or (ordinary[0].get('award') or (2 if 'oneandone' in ordinary[0]['text'].lower() else None))!=n
            or award(retained_fouls[0])!=n):
            result.extend(bucket)
            continue
        result.extend([first,second])
        repair('replacement_shooter_before_retained_penalty',raw+fouls,
               'Two complete noninterleaved source-number cycles, one ordinary and one retained award, and uniquely associated initial foul-drawn shooters separate the trips. Original replacement shooter credit is retained; its cause is not inferred.')
    return result



def merge_numbered_partials(trips, events, repair):
    """Join same-clock complementary numbered attempts across replacement shooters.

    All actual shooter identities remain on their original events. This proves
    one complete team FT trip, not why a replacement shooter was selected.
    """
    groups = defaultdict(list)
    for t in trips:
        if t['attempts']:
            groups[(t['period'],t['time'],t['team'],t['attempts'])].append(t)
    used = set()
    added = []
    for (period,time,team,n),group in groups.items():
        if len(group)<2 or len({t['player'] for t in group})<2:
            continue
        shots = [e for t in group for e in t['events']]
        if sorted(e['attempt'] or 0 for e in shots)!=list(range(1,n+1)):
            continue
        fouls = [f for f in events if f['period']==period and f['type']=='Commits Foul'
                 and f['team']!=team and abs(f['time']-time)<=2
                 and (f.get('award')==n or (n==2 and 'oneandone' in f['text'].lower()))]
        if len(fouls)!=1 or fouls[0]['special']:
            continue
        shots.sort(key=lambda e:e['attempt'])
        added.append({**group[0],'events':shots,'result':shots[-1]['result']})
        used.update(id(t) for t in group)
        repair('replacement_shooter_numbered_trip',shots+fouls,
               'Complementary explicitly numbered same-team attempts and unique ordinary foul prove one complete trip despite different recorded shooters; no attempt is invented.')
    return [t for t in trips if id(t) not in used]+added

def _drawn(foul, events):
    nearby = [e for e in events if e['type'] == 'Draw Foul' and e['period'] == foul['period']
              and e['team'] != foul['team'] and abs(e['time'] - foul['time']) <= 2
              and abs(e['id'] - foul['id']) <= 3]
    nearby = [e for e in nearby if not any(g['type']=='Commits Foul' and g['id']!=foul['id']
               and (not g['special'] or 'foul personal' in g['text'].lower())
               and g['period']==foul['period'] and g['team']==foul['team'] and abs(g['time']-e['time'])<=2
               and abs(g['id']-e['id'])<abs(foul['id']-e['id']) for g in events)]
    if not nearby:
        return None
    distance = min(abs(e['id'] - foul['id']) for e in nearby)
    names = {e['player'] for e in nearby if abs(e['id'] - foul['id']) == distance}
    return next(iter(names)) if len(names) == 1 else None


def _kind(foul):
    return 'retained_ft' if retained(foul) else 'technical_ft' if foul['special'] else 'ft_trip'


def _near(foul, trip, events):
    if foul['period']!=trip['period']:
        return False
    if foul['special'] and trip['time']<foul['time']:
        last=max(e['id'] for e in trip['events'])
        earlier=[g for g in events if g['type']=='Commits Foul' and not g['special']
                 and g['period']==trip['period'] and g['time']==trip['time']
                 and g['team']!=trip['team'] and g.get('award')==trip['attempts']
                 and g['id']<last<foul['id'] and _drawn(g,events)==trip['player']]
        resumed=any(e['period']==trip['period'] and last<e['id']<foul['id']
                    and e['kind'] in ['fg','oreb','dreb','to','held','jump_win','own_basket'] for e in events)
        if len(earlier)==1 and resumed:
            return False
    if foul['special'] and trip['time']>foul['time']:
        # A complete, unique exact-clock penalty trip followed by a new
        # independently identified ordinary award is a second stoppage, even
        # if only a few seconds elapsed. Do not let the earlier retained award
        # absorb the later ordinary FTs merely through a proximity window.
        earlier=[e for e in events if e['kind']=='ft' and e['period']==foul['period']
                 and e['time']==foul['time'] and e['team']!=foul['team']]
        complete=(len(earlier)==award(foul) and len({e['player'] for e in earlier})==1
                  and sorted(e['attempt'] or 0 for e in earlier)==list(range(1,award(foul)+1))
                  and all(e['attempts']==award(foul) for e in earlier))
        if complete:
            last=max(e['id'] for e in earlier)
            later=[g for g in events if g['type']=='Commits Foul' and not g['special']
                   and g['period']==trip['period'] and g['time']==trip['time']
                   and g['team']==foul['team']
                   and (g.get('award') or (2 if 'oneandone' in g['text'].lower() else None))==trip['attempts']
                   and max(last,foul['id'])<g['id']<max(e['id'] for e in trip['events'])
                   and _drawn(g,events)==trip['player']]
            if len(later)==1:
                return False
    if abs(foul['time']-trip['time'])<=5:
        return True
    if not foul['special'] or abs(foul['time']-trip['time'])>120:
        return False
    low,high=sorted([foul['id'],min(e['id'] for e in trip['events'])])
    # Clock drift during an otherwise uninterrupted dead-ball administration.
    # Steals/TOs and live rebounds may signal a different possession; do not
    # bridge them. Original source event order supplies this narrow evidence.
    return not any(low<e['id']<high and e['period']==foul['period'] and
                   (e['type']=='Commits Foul' or e['kind'] in ['fg','ft','oreb','dreb','to','steal','held','jump_win','own_basket']) for e in events)


def _other_complete_ordinary_awards(competing, trip, events):
    """Positive complete awards keep a retained replacement identity separate."""
    consumed = {e['id'] for e in trip['events']}
    used = set()
    for foul in competing:
        n = foul.get('award') or (2 if 'oneandone' in foul['text'].lower() else None)
        player = _drawn(foul, events)
        if foul['special'] or n not in [1, 2, 3] or player is None:
            return False
        groups = defaultdict(list)
        for e in events:
            if (e['kind'] == 'ft' and e['id'] not in consumed and e['period'] == foul['period']
                    and e['team'] != foul['team'] and e['player'] == player
                    and e.get('attempts') == n and abs(e['time'] - foul['time']) <= 5):
                groups[e['time']].append(e)
        complete = [shots for shots in groups.values() if len(shots) == n
                    and sorted(e.get('attempt') or 0 for e in shots) == list(range(1, n + 1))]
        if len(complete) != 1 or used.intersection(e['id'] for e in complete[0]):
            return False
        used.update(e['id'] for e in complete[0])
    return True


def _ordinary_cluster_near(foul, trip, events):
    if abs(foul['time'] - trip['time']) <= 2:
        return True
    n = foul.get('award') or (2 if 'oneandone' in foul['text'].lower() else None)
    if (abs(foul['time'] - trip['time']) > 5 or n != trip.get('attempts')
            or _drawn(foul, events) != trip['player']):
        return False
    low, high = sorted((foul['id'], min(e['id'] for e in trip['events'])))
    return not any(e['period'] == foul['period'] and low < e['id'] < high
                   and (e['kind'] in ['fg', 'oreb', 'dreb', 'to', 'held', 'jump_win', 'own_basket']
                        or (e['type'] == 'Commits Foul' and not e['special'])) for e in events)


def _matches(foul, trip, events, *, allow_replacement=False):
    if foul['team'] == trip['team'] or foul['period'] != trip['period'] or not _near(foul,trip,events):
        return False
    expected = award(foul) if foul['special'] else foul.get('award') or (2 if 'oneandone' in foul['text'].lower() else None)
    if expected is None and not foul['special'] and _drawn(foul,events)==trip['player']:
        expected=trip['attempts']
    front_end_miss = not foul['special'] and 'oneandone' in foul['text'].lower() and trip['attempts']==1 and trip['result']=='missed' and len(trip['events'])==1
    if expected is None or (expected != trip['attempts'] and not front_end_miss):
        return False
    if trip.get('numbered_cycle_award_id') is not None:
        return trip['numbered_cycle_award_id']==foul['id']
    if not foul['special'] or 'foul personal' in foul['text'].lower():
        shooter = _drawn(foul, events)
        if shooter is not None and trip['player'] != shooter:
            if allow_replacement and not foul['special'] and abs(foul['time']-trip['time'])<=2:
                low, high = sorted((foul['time'], trip['time']))
                if not any(e['period']==foul['period'] and low<e['time']<high
                           and e['kind'] in ['fg','ft','oreb','dreb','to','held','jump_win','own_basket'] for e in events):
                    return True
            competing = [e for e in events if e['id']!=foul['id'] and e['type']=='Commits Foul'
                         and e['period']==foul['period'] and e['team']==foul['team']
                         and abs(e['time']-foul['time'])<=5
                         and (e['special'] or e.get('award') or 'oneandone' in e['text'].lower())]
            replacement_proven = (retained(foul) and foul['time'] == trip['time']
                and len(trip['events']) == trip['attempts']
                and sorted(e['attempt'] or 0 for e in trip['events']) == list(range(1, trip['attempts'] + 1))
                and _other_complete_ordinary_awards(competing, trip, events))
            if not retained(foul) or (competing and not replacement_proven):
                return False
    return True


def _class_a_award_override(specials, personals, trips, events):
    """Reconcile one contradictory Class A count using two complete awards.

    The effective two-shot award is supported by Rule 10-3 and actual numbered
    attempts. A separate ordinary one-shot trip must have a distinct, uniquely
    identified foul-drawn shooter. This never changes a source foul or FT row.
    """
    if len(specials)!=1 or len(personals)!=1 or len(trips)!=2:
        return {}
    foul,ordinary=specials[0],personals[0]
    text=foul['text'].lower()
    if retained(foul) or foul.get('award')!=1 or 'classa' not in text or 'admintechnical' in text:
        return {}
    if ordinary.get('award')!=1 or ordinary['team']!=foul['team']:
        return {}
    one=[t for t in trips if t['attempts']==1 and len(t['events'])==1
         and t['events'][0]['attempt']==1]
    two=[t for t in trips if t['attempts']==2 and len(t['events'])==2
         and sorted(e['attempt'] or 0 for e in t['events'])==[1,2]]
    if len(one)!=1 or len(two)!=1:
        return {}
    one,two=one[0],two[0]
    if one['team']!=two['team'] or one['team']==foul['team'] or one['player']==two['player']:
        return {}
    if any((e['period'],e['time'])!=(foul['period'],foul['time'])
           for e in [ordinary]+one['events']+two['events']):
        return {}
    if _drawn(ordinary,events)!=one['player'] or not _matches(ordinary,one,events):
        return {}
    return {foul['id']: {'award':2,'ordinary_foul':ordinary,'ordinary_trip':one,'technical_trip':two}}


def _bonus_marked_technical_override(specials,personals,trips,events):
    """Associate actual FT groups despite an internally contradictory T label.

    An administrative Class B marker annotated one-and-one is not a coherent
    rule description. When a distinct ordinary bonus shooter identifies one
    complete trip, the only remaining complete trip belongs to the technical
    administration for control accounting. Preserve the unknown technical class
    and every source field; do not claim that Class B normally awards two FTs.
    """
    if len(specials)!=1 or len(personals)!=1 or len(trips)!=2:
        return {}
    foul,ordinary=specials[0],personals[0]
    if (retained(foul) or foul.get('award') is not None or 'classb' not in foul['text'].lower()
        or 'oneandone' not in foul['text'].lower() or ordinary['team']!=foul['team']
        or 'oneandone' not in ordinary['text'].lower()
        or (ordinary['period'],ordinary['time'])!=(foul['period'],foul['time'])):
        return {}
    identified=[t for t in trips if _drawn(ordinary,events)==t['player'] and _matches(ordinary,t,events)]
    if len(identified)!=1:
        return {}
    ordinary_trip=identified[0]
    technical_trip=next(t for t in trips if t is not ordinary_trip)
    if (technical_trip['team']!=ordinary_trip['team'] or technical_trip['team']==foul['team']
        or technical_trip['player']==ordinary_trip['player']
        or any(t['attempts']!=2 or sorted(e['attempt'] or 0 for e in t['events'])!=[1,2] for t in trips)
        or any((e['period'],e['time'])!=(foul['period'],foul['time']) for t in trips for e in t['events'])):
        return {}
    return {foul['id']:{'award':2,'ordinary_foul':ordinary,'ordinary_trip':ordinary_trip,
                       'technical_trip':technical_trip,'class_uncertain':True}}


def _multiple_coach_actual_ft_multiset(specials,personals,trips,events):
    """Identify four neutral actual attempts without inventing their pairing.

    Two explicit coach Class A charges contradict their one-shot award labels.
    A distinct, uniquely named ordinary two-shot award leaves exactly four
    same-shooter attempts in complete original groups 1,1 and 1-of-2/2-of-2.
    Every possible allocation of those attempts to the coach charges has the
    same neutral control effect. The original FT groups/labels remain intact.
    """
    if len(specials)!=2 or len(personals)!=1:
        return None
    first=specials[0];key=(first['period'],first['time'],first['team'])
    if any((f['period'],f['time'],f['team'])!=key or f['player']!='team'
           or 'coachtechnical classa' not in f['text'].lower() or retained(f)
           or f.get('award')!=1 for f in specials):
        return None
    ordinary=personals[0]
    if ((ordinary['period'],ordinary['time'],ordinary['team'])!=key
            or ordinary.get('award')!=2):
        return None
    here=[e for e in events if e['period']==key[0] and abs(e['time']-key[1])<=2]
    if {e['id'] for e in here if e['type']=='Commits Foul'}!={f['id'] for f in specials+[ordinary]}:
        return None
    if any(e['kind'] in ['fg','oreb','dreb','to','held','jump_win','own_basket'] for e in here):
        return None
    if any(t['kind']!='ft_trip' or t['time']!=key[1] or t['team']==key[2] for t in trips):
        return None
    player=_drawn(ordinary,events)
    normal=[t for t in trips if t['player']==player and t['attempts']==2
            and sorted(e['attempt'] or 0 for e in t['events'])==[1,2]]
    if len(normal)!=1:
        return None
    normal=normal[0];technical=[t for t in trips if t is not normal]
    shots=[e for t in technical for e in t['events']]
    if (len(shots)!=4 or len({e['player'] for e in shots})!=1
            or any(e['player']==player for e in shots)
            or sorted((t['attempts'],len(t['events'])) for t in technical)!=[(1,1),(1,1),(2,2)]):
        return None
    for trip in trips:
        if (sorted(e['attempt'] or 0 for e in trip['events'])!=list(range(1,trip['attempts']+1))
                or any((e['period'],e['time'],e['team'],e['player'],e['attempts'])!=
                       (key[0],key[1],normal['team'],trip['player'],trip['attempts'])
                       for e in trip['events'])):
            return None
    if {e['id'] for e in here if e['kind']=='ft'}!={e['id'] for t in trips for e in t['events']}:
        return None
    return normal,technical,ordinary


def _steal_corroborates(turnover, steal, events):
    """Do not attach an already identified live-ball steal to a technical TO."""
    alternatives=[e for e in events if e['kind']=='to' and e['id']!=turnover['id']
                  and e['period']==steal['period'] and e['team']==turnover['team']
                  and e['time']==steal['time'] and abs(e['id']-steal['id'])<=2
                  and any(word in e['text'].lower() for word in ['badpass','lostball'])]
    # A unique adjacent, exact-clock bad-pass/lost-ball TO supplies positive
    # independent evidence. Merely having another possible turnover is not
    # enough to erase steal corroboration for the candidate technical TO.
    return not (len(alternatives)==1 and abs(turnover['id']-steal['id'])>2
                and alternatives[0]['player']!=turnover['player'])


def _same_penalty_stoppage(f,g,events):
    if f['period']!=g['period']:
        return False
    if f['time']==g['time']:
        return True
    if abs(f['time']-g['time'])>2:
        return False
    low,high=sorted([f['id'],g['id']])
    for e in events:
        if e['period']!=f['period'] or not low<e['id']<high:
            continue
        if e['kind']=='to' and 'offensive' in e['text'].lower():
            partners=[x for x in [f,g] if x['team']==e['team'] and e['player'] in [x['player'],'team']]
            corroborated=any(x['period']==e['period'] and abs(x['time']-e['time'])<=2
                             and ((x['kind']=='steal' and x['team']!=e['team'])
                                  or (x['type']=='Commits Foul' and not x['special'] and x['team']==e['team']
                                      and x['player']==e['player'] and 'offensive' in x['text'].lower())) for x in events)
            if partners and not corroborated:
                continue
        if e['kind'] in ['fg','ft','oreb','dreb','to','steal','held','jump_win','own_basket'] or e['type']=='Commits Foul':
            return False
    return True


def _cancellation_options(specials,events):
    """Disjoint equal opposing penalties in one evidenced stopped-clock interval."""
    def visit(remaining, canceled):
        if not remaining:
            yield canceled
            return
        f, *rest = remaining
        yield from visit(rest, canceled)
        for i,g in enumerate(rest):
            if _same_penalty_stoppage(f,g,events) and f['team'] != g['team'] and award(f) == award(g):
                # Mixed flagrant/non-flagrant penalties carry an additional ball
                # award; leave those cases unresolved rather than cancel control.
                family = lambda x: 'contact' if 'contactdeadball' in x['text'].lower() else 'flagrant' if 'flagrant' in x['text'].lower() else 'ordinary'
                if family(f) == family(g):
                    yield from visit(rest[:i]+rest[i+1:], canceled + [(f,g)])
    seen = set()
    for pairs in visit(specials, []):
        key = tuple(sorted(tuple(sorted([f['id'],g['id']])) for f,g in pairs))
        if key not in seen:
            seen.add(key)
            yield pairs


def _unadministered_turnover_context(foul,events,specials):
    """Identify actual TO facts without inventing technical administration."""
    nearby=[e for e in events if e['kind']=='to' and e['period']==foul['period']
            and e['team']==foul['team'] and (abs(e['time']-foul['time'])<=5 or abs(e['id']-foul['id'])<=3)
            and 'offensive' in e['text'].lower() and e['player'] in [foul['player'],'team']]
    if not nearby:return {'mode':'none','turnovers':[],'evidence':[]}
    if ('foul technical classa' not in foul['text'].lower() or foul['player']=='team'
        or len(nearby)!=1 or nearby[0]['player']!=foul['player'] or nearby[0]['time']!=foul['time']
        or not 0<foul['time']<(1200 if foul['period']<=2 else 300)):
        return None
    partners=[f for f in specials if f['period']==foul['period'] and f['team']==foul['team']
              and f['player']==foul['player'] and abs(f['time']-foul['time'])<=2]
    if len(partners)!=1:return None
    turnover=nearby[0]
    corroboration=[e for e in events if e['period']==foul['period'] and abs(e['time']-turnover['time'])<=2
                   and ((e['kind']=='steal' and e['team']!=foul['team'] and _steal_corroborates(turnover,e,events))
                        or (e['type']=='Commits Foul' and not e['special'] and e['team']==foul['team']
                            and e['player']==turnover['player'] and 'offensive' in e['text'].lower()))]
    return {'mode':'corroborated_live' if corroboration else 'conditional_alternatives',
            'turnovers':nearby,'evidence':corroboration}


def _explicit_putback_resolves(miss,recovery,events):
    """A recorded OREB and made putback resolve this particular earlier miss.

    Limit this proof to one player and an uninterrupted source sequence. This
    does not discard any rebound: the live OREB remains, while a later Team
    rebound can independently be associated with the technical FT miss.
    """
    if miss['kind']!='fg' or miss['result']!='missed':
        return False
    terminal=[x for x in events if x['kind']=='fg' and x['result']=='made'
              and x['period']==miss['period'] and x['team']==miss['team']
              and x['player']==miss['player'] and x['time']==recovery['time']
              and miss['id']<x['id']<recovery['id'] and '2ndchance' in x['text'].lower()]
    if len(terminal)!=1:
        return False
    made=terminal[0]
    preceding=[x for x in events if x['kind']=='oreb' and x['period']==miss['period']
               and x['team']==miss['team'] and x['player']==miss['player']
               and x['time']==made['time'] and miss['id']<x['id']<made['id']]
    if len(preceding)!=1:
        return False
    live=[x for x in events if x['period']==miss['period'] and miss['id']<x['id']<made['id']
          and x['kind'] in ['fg','ft','oreb','dreb','to','held','jump_win','own_basket']]
    return len(live)==1 and live[0]['id']==preceding[0]['id']


def _compound_technical_credit(turnover,specials,events):
    """Identify a technical TO record within a complete pending FT stoppage."""
    if ('turnover offensive' not in turnover['text'].lower()
        or 'offensivegoaltending' in turnover['text'].lower()):
        return False
    matched=[f for f in specials if f['special']=='technical' and f['period']==turnover['period']
             and f['time']==turnover['time'] and f['team']==turnover['team']
             and f['player']==turnover['player']]
    if len(matched)!=1:
        return False
    return not any(e['period']==turnover['period'] and abs(e['time']-turnover['time'])<=2
                   and ((e['kind']=='steal' and e['team']!=turnover['team'])
                        or (e['type']=='Commits Foul' and not e['special'] and e['team']==turnover['team']
                            and e['player']==turnover['player'] and 'offensive' in e['text'].lower())) for e in events)


def classify_trips(events, trips, issue, repair):
    """Mutate trip kinds/metadata and return non-live statistical turnover IDs."""
    specials = [e for e in events if e['special'] and e['type'] == 'Commits Foul']
    if not specials:
        return set()
    indirect = set()
    for f in specials:
        if 'admintechnical' in f['text'].lower() and 'coachclassb' in f['text'].lower() and not f.get('award'):
            opposing_charges=[g for g in specials if g['period']==f['period'] and g['time']==f['time']
                              and g['team']!=f['team'] and 'admintechnical' in g['text'].lower()
                              and 'coachclassb' in g['text'].lower() and not g.get('award')]
            if opposing_charges:
                # Preserve an explicitly equal opposing charge for the joint
                # cancellation solve. Dropping just one as indirect would
                # manufacture an unmatched penalty on the other team.
                continue
            partners = [g for g in specials if g['period'] == f['period'] and g['time'] == f['time']
                        and g['team'] == f['team'] and 'benchtechnical' in g['text'].lower()]
            if len(partners) == 1:
                indirect.add(f['id'])
                repair('indirect_coach_technical_charge', [f]+partners,
                       'Unawarded administrative coach charge accompanies the same bench technical; it is not an additional FT penalty.')
    active = [e for e in specials if e['id'] not in indirect]
    clusters = []
    for f in sorted(active,key=lambda e:(e['period'],e['time'],e['id'])):
        linked=[]
        for i,cluster in enumerate(clusters):
            if any(g['period']==f['period'] and ((abs(g['time']-f['time'])<=10 and not any(
                   e['period']==f['period'] and min(g['time'],f['time'])<e['time']<max(g['time'],f['time'])
                   and e['kind'] in ['fg','oreb','dreb','to','held','jump_win','own_basket'] for e in events)) or
                   any(t['kind']!='and_one' and _near(g,t,events) and _near(f,t,events) for t in trips)) for g in cluster):
                linked.append(i)
        merged=[f]+[g for i in linked for g in clusters[i]]
        clusters=[group for i,group in enumerate(clusters) if i not in linked]+[merged]
    statistical = set()
    unadministered = []
    unadministered_contexts = {}
    matched_fouls = {}
    canceled_fouls = set()
    for special in clusters:
        p = special[0]['period']
        group_trips = [t for t in trips if t['period'] == p and t['kind'] != 'and_one'
                       and any(_near(f,t,events) for f in special)]
        personals = [e for e in events if e['type'] == 'Commits Foul' and not e['special'] and e['period'] == p
                     and (e.get('award') or 'oneandone' in e['text'].lower() or
                          ('offensive' not in e['text'].lower() and any(_drawn(e,events)==t['player'] for t in group_trips)))
                     and any(_ordinary_cluster_near(e,t,events) for t in group_trips)]
        # And-one FTs have already been consumed by their scoring action.
        personals = [f for f in personals if not any(t['kind']=='and_one' and _matches(f,t,events) for t in trips)]
        # A later ordinary foul may be close in clock time while its exact
        # complete trip belongs to a separate, already-demarcated stoppage.
        # It is not an additional unrepresented award in this penalty cluster.
        personals = [f for f in personals if not (
            any(t['time']==f['time'] and _matches(f,t,events) for t in trips)
            and not any(t['time']==f['time'] and _matches(f,t,events) for t in group_trips))]
        if len(special) > 8 or len(group_trips) > 8:
            issue('penalty_assignment_search_limit', [f['id'] for f in special])
            continue
        coach_multiset=_multiple_coach_actual_ft_multiset(special,personals,group_trips,events)
        if coach_multiset:
            normal,technical,ordinary=coach_multiset
            source_awards={f['id']:f['award'] for f in special}
            for trip in technical:
                trip['kind']='technical_ft'
                trip['penalty_ids']=sorted(source_awards)
                trip['penalty_source_awards']=dict(source_awards)
                trip['penalty_effective_awards']={f['id']:2 for f in special}
                trip['multiple_coach_technical_count_multiset']=True
                trip['penalty_assignment_identity_uncertain']=True
                trip['penalty_award_metadata_uncertain']=True
            normal['penalty_id']=ordinary['id']
            for foul in special+[ordinary]:
                matched_fouls[foul['id']]=foul
            drawn=[e for e in events if e['type']=='Draw Foul' and e['period']==ordinary['period']
                   and e['time']==ordinary['time'] and e['team']==normal['team']
                   and e['player']==normal['player'] and abs(e['id']-ordinary['id'])<=3]
            repair('multiple_coach_actual_ft_count_multiset',special+[ordinary]+drawn+
                   [e for t in group_trips for e in t['events']],
                   'Two same-clock Team coach Class A charges each have a contradictory one-FT label. A separately named ordinary two-FT award and four actual distinct-shooter technical attempts account for every FT. Preserve the original complete groups1of1,1of1,1of2/2of2, all attempt results and the original foul labels. All four technical attempts are control-neutral; no particular attempt-to-coach-charge pairing is asserted. The effective two-FT Class A multiplicity is association metadata only. Require a complete invariant graph; no count-ledger fallback.')
            continue
        award_overrides=_class_a_award_override(special,personals,group_trips,events)
        award_overrides.update(_bonus_marked_technical_override(special,personals,group_trips,events))
        solutions = []
        for pairs in _cancellation_options(special,events):
            canceled = {f['id'] for pair in pairs for f in pair}
            mandatory = [f for f in special if f['id'] not in canceled]
            fouls = mandatory + personals
            # Explicit FT awards must all be represented when free throws exist;
            # a canceled special cannot absorb the ordinary foul's actual shots.
            def administration_matches(f, t):
                # When one ordinary trip and ordinary technical trip use the
                # same shooter, FT administration determines the order. A
                # technical already assessed before shooting is administered
                # before resuming ordinary FTs. A later technical interrupts
                # the ordinary trip that has already begun. Only use complete,
                # noninterleaved explicit cycles, not guessed event chronology.
                techs = [x for x in mandatory if not retained(x)]
                if len(mandatory)==1 and retained(mandatory[0]) and len(personals)==1 and len(group_trips)==2:
                    a,b=sorted(group_trips,key=lambda x:min(e['id'] for e in x['events']))
                    pending=max(mandatory[0]['id'],personals[0]['id'])<max(e['id'] for e in a['events'])
                    if pending and a['player']==b['player'] and a['team']==b['team'] and max(e['id'] for e in a['events'])<min(e['id'] for e in b['events']):
                        return (t is b)==bool(f['special'])
                if len(techs)!=1 or len(personals)!=1 or len(group_trips)!=2:
                    return True
                a,b = sorted(group_trips,key=lambda x:min(e['id'] for e in x['events']))
                if a['player']!=b['player'] or a['team']!=b['team']:
                    return True
                if a['attempts']!=b['attempts']:
                    # Explicitly different awards already identify their
                    # respective trips. A delayed foul record between the
                    # technical's own numbered shots must not override that
                    # positive evidence (e.g. 2 technical FTs then a missed
                    # one-and-one front end recorded as 1of1).
                    return True
                if max(e['id'] for e in a['events']) >= min(e['id'] for e in b['events']):
                    return True
                tid = techs[0]['id']
                first = min(e['id'] for e in a['events'])
                second = min(e['id'] for e in b['events'])
                ordinary = b if tid < first else a if tid < second else None
                if ordinary is None:
                    return True
                return (t is ordinary) == (not f['special'])
            def match(i, used, assignment):
                if i == len(group_trips):
                    if all(f['id'] in used for f in mandatory + [x for x in personals if x.get('award') or 'oneandone' in x['text'].lower()]):
                        solutions.append((assignment,pairs))
                    return
                t = group_trips[i]
                for f in fouls:
                    matching_foul={**f,'award':award_overrides[f['id']]['award']} if f['id'] in award_overrides else f
                    replacement=(not f['special'] and (f.get('award') or 'oneandone' in f['text'].lower())
                                 and len([g for g in personals if g['team']==f['team']])==1
                                 and not any(_matches(f,other,events) for other in group_trips)
                                 and len(t['events'])==t['attempts']
                                 and sorted(e['attempt'] or 0 for e in t['events'])==list(range(1,t['attempts']+1)))
                    if f['id'] not in used and _matches(matching_foul,t,events,allow_replacement=replacement) and administration_matches(f,t):
                        match(i+1, used|{f['id']}, assignment+[(t,f)])
            match(0,set(),[])
        if not solutions:
            contexts={f['id']:_unadministered_turnover_context(f,events,active) for f in special}
            if not group_trips and all(not retained(f) and contexts[f['id']] is not None for f in special):
                unadministered.extend(special)
                unadministered_contexts.update(contexts)
                continue
            issue('unresolved_penalty_assignment', [f['id'] for f in special],
                  detail={'trip_event_ids':[[e['id'] for e in t['events']] for t in group_trips]})
            continue
        def effective_kind(t,f,assignment):
            if f['special']:
                return _kind(f)
            following=[(other,penalty) for other,penalty in assignment if retained(penalty)]
            if len(following)!=1:
                return 'ft_trip'
            other,penalty=following[0]
            shots=t['events']+other['events']
            first,last=min(e['id'] for e in shots),max(e['id'] for e in shots)
            final_ordinary=max(t['events'],key=lambda e:e['attempt'] or 0)
            final_retained=max(other['events'],key=lambda e:e['attempt'] or 0)
            # Both awards must still be pending when the earlier trip ends.
            # A new ordinary foul after the retained trip completed is a
            # separate live award, even when its clock is only seconds later.
            if max(f['id'],penalty['id'])>=min(final_ordinary['id'],final_retained['id']):
                return 'ft_trip'
            low=min(f['time'],penalty['time'],*(e['time'] for e in shots))
            high=max(e['time'] for e in shots)+5
            intervening_tos=[e for e in events if e['period']==f['period'] and low<=e['time']<=high and e['kind']=='to']
            if intervening_tos and not (t.get('compound_ft_control_multiset')
                and other.get('compound_ft_control_multiset')
                and all(_compound_technical_credit(e,special,events) for e in intervening_tos)):
                return 'ft_trip'
            if any(first<e['id']<last and e['period']==f['period'] and e['kind'] in ['fg','oreb','dreb','held','jump_win','own_basket'] for e in events):
                return 'ft_trip'
            return 'deadball_ft'
        def signature(solution):
            assignment,pairs = solution
            controls = sorted((t['team'],t['time'],effective_kind(t,f,assignment),t['result'] if effective_kind(t,f,assignment)=='ft_trip' else 'deadball') for t,f in assignment)
            def role_key(f):
                # Two separately recorded Class A technicals against the same
                # individual at exactly the same clock may have interchangeable
                # administered/offset roles. Their identities cannot affect
                # player/time-based statistical-TO matching. Preserve both
                # events and penalty multiplicity without claiming which row
                # was offset. Distinct players, clocks and penalty classes stay
                # separate, as do all retained-ball award identities.
                if not retained(f) and 'foul technical classa' in f['text'].lower():
                    return ('individual_class_a',f['period'],f['time'],f['team'],f['player'],award(f))
                if not retained(f) and f['player']=='team' and 'coachtechnical classa' in f['text'].lower():
                    # The same argument applies to otherwise identical coach
                    # charges represented by Team: every assignment preserves
                    # the same paid/canceled multiplicities and Team TO facts.
                    return ('coach_class_a',f['period'],f['time'],f['team'],award(f))
                return ('source_id',f['id'])
            canceled = sorted(role_key(f) for pair in pairs for f in pair)
            # Foul identity among equal technical awards is immaterial; its
            # cancellation vs administration is material to statistical TOs.
            administered = sorted(role_key(f) for _,f in assignment if f['special'])
            return (tuple(controls),tuple(canceled),tuple(administered))
        variant_required = len({signature(s) for s in solutions}) != 1
        chosen_index = None
        if len(solutions) > 1:
            from penalty_variants import select_assignment
            chosen_index = select_assignment(special, solutions, effective_kind)
        if variant_required and chosen_index is None:
            issue('ambiguous_penalty_assignment', [f['id'] for f in special], detail={'feasible_assignments':len(solutions)})
            continue
        graph_branch = chosen_index is not None
        chosen_index = 0 if chosen_index is None else chosen_index
        assignment,pairs = solutions[chosen_index]
        if (len(assignment)==2 and len({t['player'] for t,_ in assignment})==1
            and {t['kind'] for t,_ in assignment}=={'ft_trip'} and {bool(f['special']) for _,f in assignment}=={True,False}
            and not any(t.get('compound_ft_control_multiset') for t,_ in assignment)
            and any(f['special'] and not retained(f) for _,f in assignment)):
            repair('penalty_administration_order',[e for t,_ in assignment for e in t['events']]+[f for _,f in assignment],
                   'NCAA Rule 8-6-3 resumes ordinary personal free throws after ordinary technical administration; source-numbered cycles and foul occurrence position disambiguate same-shooter trips.')
        if graph_branch:
            repair('penalty_assignment_graph_branch', [e for t,_ in assignment for e in t['events']]+special,
                   'One explicit branch of the complete source penalty-assignment tree. This branch alone cannot qualify counts; the reconstruction wrapper must evaluate every complete assignment and retain all feasible per-period count vectors. No ledger fallback.')
        elif len(solutions)>1:
            repair('penalty_assignment_control_invariant', [e for t,_ in assignment for e in t['events']],
                   'All complete foul-to-trip matchings yield the same team/time/control/final-result multiset; exact shooter trip chronology is not asserted.')
        for t,f in assignment:
            if graph_branch:
                t['penalty_assignment_requires_full_graph']=True
                t['penalty_assignment_identity_uncertain']=True
            if not f['special'] and abs(f['time']-t['time'])>2 and _ordinary_cluster_near(f,t,events):
                repair('ordinary_award_stoppage_clock_drift',t['events']+[f],
                       'A unique named ordinary foul award matches the complete recorded attempt count within5s. Only stopped-clock administration lies between the foul and the first actual FT in source order; no live shot, rebound, turnover, held ball or other ordinary foul is crossed. Preserve raw clocks and attempt facts.')
            if t.get('compound_ft_control_multiset'):
                t['penalty_assignment_identity_uncertain']=True
            t['kind'] = effective_kind(t,f,assignment)
            if not f['special'] and _drawn(f,events) not in [None,t['player']]:
                t['penalty_shooter_identity_uncertain']=True
                repair('ordinary_penalty_shooter_identity_uncertain',t['events']+[f],
                       'A unique explicit ordinary award for this team and complete recorded attempt count identify this FT trip within a fully solved special-penalty administration. At most2s of FT clock drift has no intervening live clock. The foul-drawn player differs from the shooter; preserve both identities without inferring replacement cause. Every supported complete assignment must satisfy the full count proof.')
            if t['kind']=='deadball_ft':
                repair('ordinary_ft_before_retained_award',t['events']+[f],
                       'Ordinary and retained-ball awards were both assessed before either explicitly final FT; no live interleaving or turnover across administration. Ordinary FTs remain deadball until the retained award completes.')
            t['penalty_id'] = f['id']
            if f['id'] in award_overrides:
                override=award_overrides[f['id']]
                t['penalty_source_award']=f.get('award')
                t['penalty_effective_award']=override['award']
                if override.get('class_uncertain'):
                    t['penalty_class_uncertain']=True
                    repair('technical_bonus_label_count_reconciled',t['events']+[f,override['ordinary_foul']]+override['ordinary_trip']['events'],
                           'The source administrative technical is inconsistently labeled Class B and one-and-one. A uniquely identified ordinary bonus shooter and two distinct complete numbered trips account for every actual FT; the remaining actual trip is control-neutral technical administration. Exact technical class remains unknown. No source text, award, shooter, attempt or point is changed.')
                else:
                    repair('class_a_award_count_metadata_reconciled',t['events']+[f,override['ordinary_foul']]+override['ordinary_trip']['events'],
                           'Source Class A technical says one FT, but a complete numbered two-shot trip and separate ordinary one-shot award with uniquely identified distinct foul-drawn shooter account for every actual FT. Rule 10-3 supports an effective two-shot technical award for association only; original text, award field, attempts and points remain unchanged.')
            matched_fouls[f['id']] = f
            if f['special']:
                if retained(f) and _drawn(f,events) not in [None,t['player']]:
                    repair('retained_penalty_replacement_shooter',t['events']+[f],
                           'Unique retained-ball foul and complete opposite-team FT award; different recorded shooter cannot change team control. Preserve both player identities without asserting injury or substitution cause.')
                if abs(f['time']-t['time'])>5:
                    repair('uninterrupted_penalty_clock_drift',t['events']+[f],
                           'Recorded penalty and FT administration are consecutive in source-event order with no intervening live event; clock drift is retained as uncertainty.')
                repair('retained_penalty_assigned' if retained(f) else 'technical_penalty_assigned', t['events']+[f],
                       'Complete penalty matching uses awarded attempts and personal/contact-foul shooter evidence; retain original events and points.')
        for pair in pairs:
            canceled_fouls.update(f['id'] for f in pair)
            if pair[0]['time']!=pair[1]['time']:
                repair('offsetting_penalty_clock_drift',list(pair),
                       'Equal opposing penalties differ by at most two clock seconds, with only administration or their own uncorroborated technical statistical turnovers between them in source order; preserve both raw clocks.')
            repair('offsetting_penalties_with_other_fts', list(pair),
                   'Equal opposing penalties in one evidenced stopped-clock interval cancel while separately matched ordinary foul shots remain live.')
    coach_groups=defaultdict(list)
    for f in active:
        if (f['id'] in matched_fouls and not retained(f) and f['player']=='team'
            and 'coachtechnical classa' in f['text'].lower()):
            coach_groups[(f['period'],f['time'],f['team'])].append(f)
    for (period,time,team),fouls in coach_groups.items():
        turnovers=[e for e in events if e['kind']=='to' and e['period']==period and e['time']==time
                   and e['team']==team and e['player']=='team'
                   and 'turnover offensive team' in e['text'].lower()]
        other_fouls=[e for e in events if e['type']=='Commits Foul' and e['period']==period
                     and abs(e['time']-time)<=2 and e['team']==team and e not in fouls]
        steals=[e for e in events if e['kind']=='steal' and e['period']==period and abs(e['time']-time)<=2]
        if len(fouls)>=2 and len(turnovers)==len(fouls) and not other_fouls and not steals:
            statistical.update(e['id'] for e in turnovers)
            repair('coach_technical_turnover_control_multiset',fouls+turnovers,
                   'Exact-clock equally numerous administered coach Class A awards and Team offensive turnover credits, with no competing foul or steal, prove statistical turnover credits. Preserve all source records; the particular foul-to-turnover pairing is unasserted because all pairings have the same control effect.')
    for f in active:
        ordinary = not retained(f)
        canceled = f['id'] in canceled_fouls
        compound_retained=f['special']=='technical' and any(
            t.get('compound_ft_control_multiset') and t.get('penalty_id')==f['id']
            and t['kind']=='retained_ft' for t in trips)
        if not canceled and ((not ordinary and not compound_retained) or f['id'] not in matched_fouls):
            continue
        candidates = [e for e in events if e['kind']=='to' and e['team']==f['team'] and e['period']==f['period']
                      and abs(e['time']-f['time'])<=2 and 'offensive' in e['text'].lower()
                      and 'offensivegoaltending' not in e['text'].lower()
                      and (e['player']==f['player'] or e['player']=='team')]
        exact=[e for e in candidates if e['player']==f['player']]
        if f['player']!='team' and exact:
            # A separate coach/team technical can produce its own Team TO at
            # the same clock. Prefer the explicitly matching individual; the
            # generic Team row must not make that individual match ambiguous.
            candidates=exact
        if len(candidates)==1:
            turnover = candidates[0]
            opposing_steal = any(e['kind']=='steal' and e['period']==f['period'] and e['team']!=f['team']
                                  and abs(e['time']-turnover['time'])<=2 and _steal_corroborates(turnover,e,events) for e in events)
            offensive_foul = any(e['type']=='Commits Foul' and not e['special'] and e['period']==f['period']
                                 and e['team']==f['team'] and e['player']==turnover['player']
                                 and abs(e['time']-turnover['time'])<=2 and 'offensive' in e['text'].lower() for e in events)
            if opposing_steal or offensive_foul:
                continue  # Positive evidence of a live turnover takes precedence.
            if compound_retained and not canceled:
                turnover['technical_to_control_uncertain']=True
                turnover['retained_technical_to_control_uncertain']=True
                repair('compound_retained_technical_turnover_alternative',[turnover,f],
                       'A uniquely matched technical turnover accompanies the retained award in a fully recorded compound FT stoppage. The retained foul independently awards control; preserve both statistical-credit and actual-live-turnover interpretations and require a complete invariant graph. No turnover or extra possession is invented.')
            statistical.add(candidates[0]['id'])
            individual_class_a=(ordinary and 'foul technical classa' in f['text'].lower()
                                and turnover['player']==f['player'] and f['player']!='team'
                                and 0<f['time']<(1200 if f['period']<=2 else 300))
            rebound_class_b=(ordinary and 'foul admintechnical classb' in f['text'].lower()
                             and turnover['player']==f['player'] and f['player']!='team'
                             and 0<f['time']<(1200 if f['period']<=2 else 300)
                             and any(e['kind']=='oreb' and e['period']==turnover['period']
                                     and e['time']==turnover['time'] and e['team']==turnover['team']
                                     and e['player']==turnover['player'] and e['id']<turnover['id']
                                     for e in events))
            if individual_class_a:
                turnover['technical_to_control_candidate']=True
                repair('individual_technical_turnover_control_candidate',[turnover,f],
                       'A uniquely matched individual ordinary Class A technical has a same-player offensive turnover but no corroborating steal or ordinary offensive foul. A separate post-preparation check must prove prior fouler ownership and subsequent opponent offense before retaining a live-control alternative. Team, coach, bench, administrative, retained-ball, pregame and horn penalties are excluded.')
            elif rebound_class_b:
                turnover['technical_to_control_candidate']=True
                turnover['technical_rebound_to_control_candidate']=True
                repair('individual_class_b_rebound_turnover_candidate',[turnover,f],
                       'A uniquely matched individual Class B technical/offensive-turnover pair follows the same player\'s recorded offensive rebound at the same clock. A separate control proof must establish the prior miss and that unique recovery, preserve both TO interpretations, and require a complete invariant graph. Team, coach, bench and opening/horn penalties remain excluded.')
            separate_steals=[e for e in events if e['kind']=='steal' and e['period']==f['period']
                             and e['team']!=f['team'] and abs(e['time']-turnover['time'])<=2
                             and not _steal_corroborates(turnover,e,events)]
            if separate_steals:
                separate_tos=[e for e in events if e['kind']=='to' and e['id']!=turnover['id']
                              and any(e['period']==s['period'] and e['time']==s['time']
                                      and abs(e['id']-s['id'])<=2 for s in separate_steals)
                              and e['team']==turnover['team']
                              and any(word in e['text'].lower() for word in ['badpass','lostball'])]
                repair('technical_turnover_distinct_live_steal_pair',[turnover,f]+separate_steals+separate_tos,
                       'Nearby opposing steal has its own unique adjacent exact-clock bad-pass/lost-ball turnover by another player. That positive live pair is preserved and does not veto the separately matched technical statistical turnover.')
            if ordinary or canceled:
                repair('technical_statistical_turnover',candidates+[f],
                       'Matched ordinary or offsetting technical permits a statistical-turnover interpretation; the raw box turnover is preserved. An explicitly flagged individual Class A turnover additionally retains the live-control interpretation.')
    # A Team rebound after a technical miss is statistical unless a live miss
    # in the right direction can explain it. Nearby misses by the wrong team
    # are not evidence of live control for this rebound. A final ordinary miss
    # already resolved by an explicit opposing DREB cannot also support an
    # additional offensive rebound without another intervening live shot.
    for t in trips:
        if t['kind'] not in ['technical_ft','retained_ft','deadball_ft'] or not any(e['result']=='missed' for e in t['events']):
            continue
        for e in events:
            if e['kind'] not in ['oreb','dreb'] or e['period']!=t['period'] or abs(e['time']-t['time'])>2:
                continue
            # Some feeds credit the technical shooter himself with the
            # dead-ball recovery. Do not generalize to other individual
            # rebounders: the identical shooter and exact clock are evidence.
            shooter_recovery=(e['kind']=='oreb' and e['team']==t['team'] and e['player']==t['player']
                              and e['time']==t['time'])
            if e['player']!='team' and not shooter_recovery:
                continue
            def direction(team):
                return team==e['team'] if e['kind']=='oreb' else team!=e['team']
            live_miss=any(x['kind']=='fg' and x['result']=='missed' and x['period']==e['period']
                          and direction(x['team']) and abs(x['time']-e['time'])<=5
                          and (x['time']<=e['time'] or x['id']<e['id'])
                          and not _explicit_putback_resolves(x,e,events) for x in events)
            technical_ids={shot['id'] for trip in trips if trip['kind'] in ['technical_ft','retained_ft','deadball_ft'] for shot in trip['events']}
            prior=[x for x in events if x['period']==e['period'] and x['time']<e['time']
                   and x['kind'] in ['fg','ft','oreb','dreb','to'] and x['id'] not in technical_ids]
            if prior:
                latest=max(prior,key=lambda x:(x['time'],x['id']))
                covered_trip=any(x['kind'] in ['ft_trip','and_one'] and abs(x['time']-e['time'])<=2
                                 and latest['id'] in [shot['id'] for shot in x['events']] for x in trips)
                live_miss |= (latest['kind'] in ['fg','ft'] and latest['result']=='missed'
                              and direction(latest['team']) and not covered_trip
                              and not _explicit_putback_resolves(latest,e,events))
            ordinary=[x for x in trips if x is not t and x['kind'] in ['ft_trip','and_one']
                      and x['period']==e['period'] and x['result']=='missed' and direction(x['team'])
                      and abs(x['time']-e['time'])<=2]
            for ordinary_trip in ordinary:
                covered=(e['kind']=='oreb' and len(ordinary)==1 and len([x for x in events if x['kind']=='dreb'
                         and x['period']==e['period'] and x['team']!=ordinary_trip['team'] and x['player']!='team'
                         and abs(x['time']-ordinary_trip['time'])<=2])==1)
                if not covered:
                    live_miss=True
            if not live_miss:
                e['kind']='deadball'
                repair('technical_ft_statistical_rebound',[e]+t['events'],
                       'Team rebound or exact-clock penalty-shooter recovery accompanies a deadball penalty FT; no direction-consistent unresolved field-goal miss, and any ordinary final miss is separately resolved by its explicit opposing defensive rebound. Original rebound credit is retained as a source statistic.')
    # Two indistinguishable Team OREBs may represent one live FG recovery and
    # one penalty-FT deadball recovery. Prove the control multiset rather than
    # guessing a player or removing a source rebound. A prior unresolved miss
    # or any other live action could justify both OREBs and blocks this repair.
    for t in trips:
        if t['kind']!='technical_ft' or not any(e['result']=='missed' for e in t['events']):
            continue
        here=[e for e in events if (e['period'],e['time'])==(t['period'],t['time'])]
        rebounds=[e for e in here if e['kind']=='oreb' and e['team']==t['team'] and e['player']=='team']
        misses=[e for e in here if e['kind']=='fg' and e['team']==t['team'] and e['result']=='missed']
        technical_misses=sum(e['result']=='missed' for e in t['events'])
        labeled=[e for e in here if e['kind']=='deadball' and e['team']==t['team']
                 and e['type'] in ['Offensive Rebound','Deadball Rebound']
                 and 'offensivedeadball' in e['text'].lower()]
        if len(rebounds)!=2 or len(misses)!=1 or technical_misses-len(labeled)!=1:
            continue
        others=[e for e in here if e not in rebounds+misses+t['events']
                and e['kind'] in ['fg','ft','oreb','dreb','to','held','jump_win','own_basket']]
        if others or any(x is not t and x['period']==t['period'] and abs(x['time']-t['time'])<=2 for x in trips):
            continue
        earlier=[e for e in events if e['period']==t['period'] and e['time']<t['time']
                 and e['kind'] in ['fg','ft','oreb','dreb','to']]
        if not earlier:
            continue
        prior=max(earlier,key=lambda e:(e['time'],e['id']))
        if prior['kind'] in ['fg','ft'] and prior['result']=='missed':
            continue
        rebounds.sort(key=lambda e:e['id'])
        for e in rebounds:e['rebound_control_identity_uncertain']=True
        rebounds[-1]['kind']='deadball'
        repair('technical_rebound_control_multiset',rebounds+misses+t['events']+labeled+[prior],
               'Exactly two same-clock same-team Team OREBs, one live FG miss, and one otherwise unrepresented ordinary-technical FT miss prove one live OREB plus one deadball recovery. No prior unresolved miss or competing live action exists. Preserve both source rebounds and every shot; exact rebound-row identity is unasserted because the two Team records are control-equivalent.')
    # An ordinary technical marker is count-neutral only conditionally: every
    # actual FT in the period must already have a unique ordinary/matched-special
    # explanation, and the external validator must prove both teams' FTA/FTM and
    # points complete. Keep this as an engine issue until that validation occurs.
    for marker in unadministered:
        claimed=set()
        supported=[]
        complete=True
        for trip in [t for t in trips if t['period']==marker['period']]:
            if trip.get('penalty_id'):
                candidates=[f for f in events if f['id']==trip['penalty_id']]
            else:
                candidates=[f for f in events if f['type']=='Commits Foul' and not f['special']
                            and _matches(f,trip,events)]
            if len(candidates)!=1 or candidates[0]['id'] in claimed:
                complete=False
                break
            claimed.add(candidates[0]['id'])
            supported.append({'ft_event_ids':[e['id'] for e in trip['events'] if e['kind']=='ft'],
                              'supporting_foul_id':candidates[0]['id']})
        if complete:
            context=unadministered_contexts[marker['id']]
            for turnover in context['turnovers']:
                turnover['unadministered_technical_turnover']=True
                turnover['technical_marker_id']=marker['id']
                if context['mode']=='corroborated_live':
                    turnover['unadministered_technical_turnover_live_corroborated']=True
                    repair('unadministered_technical_with_corroborated_live_turnover',
                           [marker,turnover]+context['evidence'],
                           'The ordinary technical has no associated FT administration, but its same-player offensive turnover is independently corroborated by an actual ordinary offensive foul or steal. Keep the turnover live. Every actual period FT has a unique other award; external FTA/FTM/score and a complete invariant graph are still required. Penalty administration remains unknown.')
                else:
                    statistical.add(turnover['id'])
                    turnover['technical_to_control_candidate']=True
                    repair('unadministered_technical_turnover_candidate',[marker,turnover],
                           'Unique exact-clock individual ordinary Class A technical/offensive-turnover pair with no associated FT trip. Every actual period FT has a unique other award. The TO may be statistical or live only after independent prior/next control proof, both alternatives and a complete invariant graph; external FTA/FTM/score checks remain mandatory. No canceled penalty or missing FT is inferred.')
            issue('unadministered_ordinary_technical_marker',[marker['id']],
                  detail={'count_effect':'none under ordinary-technical point-of-interruption rule',
                          'requires_external_fta_reconciliation':True,
                          'requires_external_ftm_reconciliation':True,
                          'requires_external_score_reconciliation':True,
                          'requires_full_graph_control_proof':bool(context['turnovers']),
                          'associated_turnover_ids':[e['id'] for e in context['turnovers']],
                          'turnover_context':context['mode'],
                          'period':marker['period'],'actual_ft_trips_supported':supported,
                          'penalty_administration':'unresolved; no cancellation or missing attempt inferred'})
        else:
            issue('unresolved_penalty_assignment',[marker['id']],
                  detail={'reason':'Unadministered marker and not every actual FT has a unique supporting award'})
    return statistical
