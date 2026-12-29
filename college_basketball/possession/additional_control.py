"""Observed ordinary foul awards; no invented turnover or exact boundary time."""
from copy import deepcopy


def _later_and_one_phase(other, action, actions, events):
    """Identify a separate later one-shot shooting-foul phase."""
    if (other['time']<=action['time'] or other['team']!=action['team'] or other.get('special')
            or other.get('award')!=1 or 'shooting' not in other['text'].lower()
            or any(w in other['text'].lower() for w in ['double','simultaneous'])):return None
    trips=[a for a in actions if a['kind']=='and_one' and a['period']==other['period']
           and a['time']==other['time'] and a['team']!=other['team']]
    if len(trips)!=1:return None
    trip=trips[0];fg=[e for e in trip['events'] if e['kind']=='fg'];ft=[e for e in trip['events'] if e['kind']=='ft']
    if len(fg)!=1 or len(ft)!=1 or fg[0]['player']!=ft[0]['player'] or fg[0]['time']!=other['time']:return None
    drawn=[e for e in events if e['type']=='Draw Foul' and (e['period'],e['team'],e['time'],e['player'])==
           (other['period'],trip['team'],other['time'],ft[0]['player']) and abs(e['id']-other['id'])<=4]
    if len(drawn)!=1:return None
    return {'draw_ids':[drawn[0]['id']], 'events':[other]+fg+ft+drawn}


def _completed_award_before_later_turnover(foul, turnover, actions, events):
    """A fully observed made FT award separates a later live-ball turnover."""
    if (turnover['time']<=foul['time'] or turnover['id']<=foul['id']
            or any(w in turnover['text'].lower() for w in ['offensive','foul','technical'])):return None
    trips=[a for a in actions if a['kind']=='ft_trip' and
           (a['period'],a['time'])==(foul['period'],foul['time']) and a['team']!=foul['team']]
    if len(trips)!=1:return None
    trip=trips[0];shots=trip['events'];award=foul.get('award')
    if (not award or len(shots)!=award or any(e['kind']!='ft' or e['time']!=foul['time'] for e in shots)
            or len({e['player'] for e in shots})!=1
            or sorted(e.get('attempt') or 0 for e in shots)!=list(range(1,award+1))
            or any(e.get('attempts')!=award for e in shots)
            or next(e for e in shots if e['attempt']==award)['result']!='made'
            or not all(foul['id']<e['id']<turnover['id'] for e in shots)):return None
    drawn=[e for e in events if e['type']=='Draw Foul' and
           (e['period'],e['time'],e['team'],e['player'])==(foul['period'],foul['time'],trip['team'],shots[0]['player'])
           and abs(e['id']-foul['id'])<=4]
    if len(drawn)!=1:return None
    return {'events':foul['events']+shots+drawn+turnover.get('events',[turnover])}


def refresh_ordinary_foul_awards(actions, events, issue, repair):
    """Propagate new held/control evidence without regrouping existing actions."""
    result=deepcopy(actions)
    candidates=ordinary_award_evidence(result,events,lambda *a,**kw:None,lambda *a,**kw:None)
    by_id={a['id']:a for a in candidates if a['kind']=='foul'}
    for action in result:
        if action['kind']!='foul' or action.get('observed_foul_award') or action.get('retained_ball_award'):continue
        candidate=by_id.get(action['id'])
        if candidate is None or not candidate.get('observed_foul_award'):continue
        for key,value in candidate.items():
            if key.startswith('foul_award_') or key in ['observed_foul_award','observed_rebound_control','observed_rebound_control_basis','uncertain_control_start']:
                action[key]=deepcopy(value)
        action['must_follow_ids']=sorted(set(action.get('must_follow_ids',[])+candidate.get('must_follow_ids',[])))
        evidence=[e for e in events if e['id'] in action.get('foul_award_evidence',[])]
        repair('ordinary_award_after_independent_control_proof',evidence,
               'Previously unresolved ordinary foul now has a unique incoming owner after independent held/control evidence. Copy only newly established award evidence and causal predecessors; preserve existing groups, action clocks, retained awards, and earlier proven awards.')
    return result


def ordinary_award_evidence(actions, events, issue, repair):
    result = deepcopy(actions)
    live = {'fg', 'ft', 'to', 'oreb', 'dreb', 'held', 'jump_win'}
    for action in result:
        if action['kind']=='foul' and not action.get('retained_ball_award'):
            action.pop('observed_foul_award',None)
    for action in result:
        if action['kind'] != 'foul':
            continue
        text = action['text'].lower()
        if 'challenge' in text:
            action['kind'] = 'deadball'
            repair('challenge_record_not_personal_foul', action['events'],
                   'Explicit headcoachchallenge description is an administrative replay result; preserve event without creating an additional personal-foul award.')
            continue
        if action.get('special') or any(s in text for s in ['double', 'simultaneous', 'technical', 'flagrant']):
            continue
        neighbors = [e for e in events if e['period'] == action['period']]
        other_fouls = [e for e in neighbors if e['id'] != action['id'] and e['type'] == 'Commits Foul'
                       and abs(e['time'] - action['time']) <= 2 and 'challenge' not in e['text'].lower()]
        separated={e['id']:proof for e in other_fouls if (proof:=_later_and_one_phase(e,action,result,events)) is not None}
        if separated:
            excluded_draws={eid for proof in separated.values() for eid in proof['draw_ids']}
            neighbors=[e for e in neighbors if e['id'] not in excluded_draws]
            other_fouls=[e for e in other_fouls if e['id'] not in separated]
            repair('distinct_ordinary_foul_before_proven_and_one',action['events']+[e for proof in separated.values() for e in proof['events']],
                   'A later displayed clock contains a proved made basket, same-player single FT, explicit one-shot shooting foul and matching drawn player. Its foul/drawn rows belong to that later phase rather than competing with the earlier ordinary foul; retain every action and separately prove incoming ownership.')
        if other_fouls:
            continue
        associated_to = []
        for e in neighbors:
            if e['kind'] != 'to' or e['team'] != action['team'] or abs(e['time'] - action['time']) > 15:
                continue
            lo, hi = sorted([e['time'], action['time']])
            between = [x for x in neighbors if x['id'] != e['id'] and x['kind'] in live and lo < x['time'] < hi]
            if not between:
                later_phase=_completed_award_before_later_turnover(action,e,result,events)
                if later_phase:
                    repair('completed_ordinary_award_precedes_later_turnover',later_phase['events'],
                           'Unique explicit ordinary award, drawn shooter and complete numbered same-clock FT trip ending made establish a completed award before a later non-foul turnover. Preserve the later turnover as its own recorded live event, rather than treating it as a statistical credit for this earlier foul.')
                    continue
                associated_to.append(e)
        if associated_to:
            continue
        drawn = [e for e in neighbors if e['type'] == 'Draw Foul' and e['team'] != action['team']
                 and abs(e['time'] - action['time']) <= 2 and abs(e['id'] - action['id']) <= 4]
        trips = []
        for trip in result:
            if trip['kind'] not in ['ft_trip', 'and_one'] or trip['period'] != action['period'] or trip['team'] == action['team']:
                continue
            if abs(trip['time'] - action['time']) > 15:
                continue
            expected = action.get('award')
            if expected is not None and trip.get('attempts') != expected:
                continue
            if expected is None and not ('oneandone' in text or 'shooting' in text):
                continue
            lo, hi = sorted([trip['time'], action['time']])
            trip_ids = {e['id'] for e in trip['events']}
            between = [e for e in neighbors if e['id'] not in trip_ids and e['kind'] in live and lo < e['time'] < hi]
            if not between:
                trips.append(trip)
        beneficiary = drawn[0]['team'] if len(drawn) == 1 else trips[0]['team'] if len(trips) == 1 else None
        if beneficiary is None or (drawn and any(e['team'] != beneficiary for e in drawn)):
            continue
        action['foul_award_drawn_players']=[e['player'] for e in drawn]
        controlled_rebounds=[a for a in result if 'looseball' in text and a['kind']=='dreb'
                             and (a['period'],a['team'],a['time'])==(action['period'],action['team'],action['time'])
                             and a['id']<action['id'] and len(drawn)==1]
        proof=_prior_bucket_ownership(result,action,[action['team'],beneficiary])
        action['foul_award_prior_control_proof']=proof
        if not controlled_rebounds and action.get('award') is None and not any(x in text for x in ['shooting','oneandone']):
            rebounds=[a for a in result if a['kind']=='dreb' and (a['period'],a['team'],a['time'])==
                      (action['period'],action['team'],action['time'])]
            nearby_fts=[a for a in result if a['kind'] in ['ft_trip','and_one','retained_ft','technical_ft','deadball_ft']
                        and a['period']==action['period'] and abs(a['time']-action['time'])<=15]
            other_live=[a for a in result if a['period']==action['period'] and a['time']==action['time']
                        and a['kind'] in ['fg','ft_trip','and_one','to','oreb','dreb','held','jump_win','retained_ft'] and a not in rebounds]
            if len(rebounds)==1 and len(drawn)==1 and proof.get('states')==[[1,1]] and not nearby_fts and not other_live:
                controlled_rebounds=rebounds
                action['observed_rebound_control_basis']='unique incoming opponent miss; sole live event is fouler DREB; nonshooting award to explicit opponent; no nearby FT'
        if len(controlled_rebounds)==1:
            action['observed_rebound_control']=True
            action['must_follow_ids']=sorted(set(action.get('must_follow_ids',[])+[controlled_rebounds[0]['id']]))
        elif proof.get('owners')!=[0]:
            continue
        if action.get('observed_foul_award'):
            continue
        action['observed_foul_award'] = True
        action['foul_award_evidence'] = [action['id']] + [e['id'] for e in drawn]
        if len(controlled_rebounds)==1:action['foul_award_evidence'].append(controlled_rebounds[0]['id'])
        if len(trips) == 1:
            action['foul_award_evidence'] += [e['id'] for e in trips[0]['events']]
        action['foul_award_beneficiary'] = beneficiary
        action['uncertain_control_start'] = True
        action['foul_award_interpretation'] = 'Observed ordinary award establishes opponent entitlement: prior offense ended at or before the award. No statistical TO is invented; exact change-of-control time is unasserted.'
    consumed = set()
    for trip in result:
        if trip['kind']!='ft_trip' or len(trip['events'])!=1 or trip.get('attempts')!=1 or trip['result']!='missed':continue
        lanes=[a for a in result if a['kind']=='to' and 'laneviolation' in a['text'].lower()
               and (a['period'],a['team'])==(trip['period'],trip['team']) and abs(a['time']-trip['time'])<=5]
        fouls=[a for a in result if a['kind']=='foul' and not a.get('special') and a.get('award')==2
               and a['period']==trip['period'] and a['team']!=trip['team'] and abs(a['time']-trip['time'])<=5]
        if len(lanes)!=1 or len(fouls)!=1:continue
        lane,foul=lanes[0],fouls[0]
        low=min(trip['time'],lane['time'],foul['time']);high=max(trip['time'],lane['time'],foul['time'])
        others=[a for a in result if a is not trip and a is not lane and a is not foul and a['period']==trip['period']
                and low<=a['time']<=high and a['kind'] in ['fg','ft_trip','and_one','technical_ft','retained_ft','to','oreb','dreb','foul']]
        if others:continue
        trip['kind']='to';trip['events']+=lane['events'];trip['time']=high
        trip['ft_violation']=True;trip['award_attempts']=2;trip['uncertain_control_start']=True
        consumed.add(lane['id'])
        repair('explicit_two_shot_award_lane_violation_count_group',trip['events']+foul['events'],
               'Source labels the sole missed FT 1of1, but unique ordinary foul explicitly awards two FTs and offensive lane violation ends the award. Preserve one actual FTA and all source labels; do not invent a nullified second attempt.')
    result=[a for a in result if a['id'] not in consumed]
    consumed = set()
    # A unique explicit one-shot shooting award identifies the and-one even
    # when the recorded shooter changes (replacement/data identity issue).
    # Larger timestamp drift needs the same scorer and no intervening live play.
    for trip in result:
        if trip['kind'] != 'ft_trip' or len(trip['events']) != 1 or trip.get('attempts') != 1:
            continue
        candidates = []
        for fg in result:
            if fg['kind'] != 'fg' or fg['result'] != 'made' or fg['id'] in consumed:
                continue
            if (fg['period'],fg['team']) != (trip['period'],trip['team']):
                continue
            lo,hi=sorted([fg['time'],trip['time']])
            if hi-lo > (60 if fg['player']==trip['player'] else 5):
                continue
            fouls=[e for e in events if e['type']=='Commits Foul' and not e['special']
                   and e['period']==trip['period'] and e['team']!=trip['team'] and e['award']==1
                   and 'oneandone' not in e['text'].lower() and lo-2<=e['time']<=hi+2]
            other_fouls=[e for e in events if e['type']=='Commits Foul' and e['period']==trip['period']
                         and lo-2<=e['time']<=hi+2 and 'challenge' not in e['text'].lower()]
            between=[a for a in result if a is not fg and a is not trip and a['period']==trip['period']
                     and a['kind'] in ['fg','to','oreb','dreb','held','jump_win','ft_trip','and_one','technical_ft','retained_ft']
                     and lo<a['time']<hi]
            separate_specials=False
            if len(fouls)==1 and len(other_fouls)>1 and lo==hi and trip.get('penalty_id')==fouls[0]['id']:
                ordinary=[e for e in other_fouls if not e.get('special')]
                drawn=[e for e in events if e['type']=='Draw Foul' and (e['period'],e['team'],e['player'],e['time'])==
                       (fg['period'],fg['team'],fg['player'],fg['time']) and abs(e['id']-fouls[0]['id'])<=4]
                special_ids={e['id'] for e in other_fouls if e.get('special')}
                complete=set()
                for other in result:
                    if other['kind'] not in ['technical_ft','retained_ft'] or other.get('penalty_id') not in special_ids:continue
                    if (other['period'],other['time'])!=(trip['period'],trip['time']):continue
                    if [e['attempt'] for e in other['events']]==list(range(1,(other.get('attempts') or 0)+1)):
                        complete.add(other['penalty_id'])
                separate_specials=(len(ordinary)==1 and len(drawn)==1 and complete==special_ids)
            if len(fouls)==1 and (len(other_fouls)==1 or separate_specials) and not between:
                candidates.append((fg,fouls[0]))
        if len(candidates)==1:
            fg,foul=candidates[0]
            if fg['player']!=trip['player']:
                trip['penalty_shooter_identity_uncertain']=True
                repair('one_shot_award_shooter_identity_uncertain',fg['events']+trip['events']+[foul],
                       'Unique explicit one-shot shooting award supports possession-count grouping, but scorer and FT shooter differ. Preserve both source identities; do not infer player-level attribution or exact sequence.')
            consumed.add(fg['id'])
            trip['kind']='and_one';trip['events']=fg['events']+trip['events'];trip['time']=max(fg['time'],trip['time'])
            trip['allow_pending_miss']=fg.get('allow_pending_miss',False)
            trip['uncertain_control_start']=True
            trip['resolved_ambiguous_and_one_ids']=[trip['id']]
            repair('unique_one_shot_award_count_group',trip['events']+[foul],
                   'Unique ordinary one-shot award and made basket, no intervening live clock. Different listed shooter requires <=5s; same-scorer drift bounded60s. Retain original player/clock facts, certify count only.')
    result=[a for a in result if a['id'] not in consumed]
    consumed=set()
    for lane in result:
        if lane['kind']!='to' or 'laneviolation' not in lane['text'].lower():continue
        candidates=[fg for fg in result if fg['kind']=='fg' and fg['result']=='made'
                    and (fg['period'],fg['team'])==(lane['period'],lane['team'])
                    and abs(fg['time']-lane['time'])<=2 and fg['id'] not in consumed]
        fouls=[e for e in events if e['type']=='Commits Foul' and not e['special'] and e['period']==lane['period']
               and e['team']!=lane['team'] and 'shooting' in e['text'].lower() and e['award'] in [None,1]
               and abs(e['time']-lane['time'])<=2]
        all_fouls=[e for e in events if e['type']=='Commits Foul' and e['period']==lane['period']
                   and abs(e['time']-lane['time'])<=2 and 'challenge' not in e['text'].lower()]
        fts=[e for e in events if e['kind']=='ft' and e['period']==lane['period'] and abs(e['time']-lane['time'])<=5]
        if len(candidates)==len(fouls)==len(all_fouls)==1 and not fts:
            fg=candidates[0];consumed.add(fg['id']);lane['kind']='and_one_violation';lane['events']=fg['events']+lane['events']
            lane['time']=max(lane['time'],fg['time']);lane['allow_pending_miss']=fg.get('allow_pending_miss',False)
            repair('nullified_and_one_without_award_number',lane['events']+fouls,
                   'Unique made basket, shooting foul and offensive lane violation at same stoppage, with no recorded FT. Nullified FT is not invented; basket/violation end one award.')
    result=[a for a in result if a['id'] not in consumed]
    for fg in result:
        if fg['kind']!='fg' or fg['result']!='made':continue
        retained=[a for a in result if a['kind']=='retained_ft' and (a['period'],a['team'])==(fg['period'],fg['team'])
                  and a['time']==fg['time']]
        if len(retained)==1:
            fg['retention_candidate']=True
            fg['retention_evidence_ids']=[e['id'] for e in retained[0]['events']]
            fg['retention_reason']='Same-clock retained-ball penalty permits basket during interrupted possession; ordinary ending remains an alternative until count proof.'
    _link_foul_awards(result,events,repair)
    _held_second_chance_continuation(result,events,repair)
    for foul in result:
        if foul['kind']!='foul' or foul.get('special'):continue
        drawn=[e for e in events if e['type']=='Draw Foul' and
               (e['period'],e['time'])==(foul['period'],foul['time']) and e['team']!=foul['team']
               and abs(e['id']-foul['id'])<=4]
        if len(drawn)==1:foul['exact_clock_drawn_events']=drawn
    return sorted(result,key=lambda a:(a['period'],a['time'],a['id']))


def _prior_bucket_ownership(actions,foul,teams):
    """Prefer a local proof, then try every complete earlier control path."""
    local = _local_prior_bucket_ownership(actions, foul, teams)
    if local.get('owners') == [0]:
        return local
    from prefix_control_evidence import causal_prefix_ownership
    prefix = causal_prefix_ownership(actions, foul, teams)
    return prefix if prefix.get('states') == [[0, -1]] else local


def _local_prior_bucket_ownership(actions,foul,teams):
    """Prove incoming ownership independently of optional held-ball outcomes."""
    from ordering import solve_bucket
    live={'fg','ft_trip','and_one','and_one_violation','to','oreb','dreb','held','jump_win','retained_ft'}
    earlier=[a for a in actions if a['period']==foul['period'] and a['kind'] in live and a['time']<foul['time']]
    if not earlier:return {'owners':[],'reason':'no_earlier_live_bucket'}
    time=max(a['time'] for a in earlier)
    bucket=[]
    for a in actions:
        if a['period']!=foul['period'] or a['time']!=time:continue
        item=dict(a)
        if item['kind']=='foul' and not item.get('retained_ball_award'):item.pop('observed_foul_award',None)
        bucket.append(item)
    owners=set();states=set()
    for initial in [(-1,-1),(0,-1),(0,0),(1,-1),(1,1)]:
        outcomes=solve_bucket(initial,bucket,teams,1200 if foul['period']<=2 else 300)
        if outcomes is None:return {'owners':[],'reason':'local_search_limit','time':time}
        owners.update(key[0] for key in outcomes)
        states.update(tuple(key[:2]) for key in outcomes)
    return {'owners':sorted(owners),'states':[list(s) for s in sorted(states)],'time':time,'event_ids':[e['id'] for a in bucket for e in a['events']]}


def _held_second_chance_continuation(actions,events,repair):
    for held in actions:
        if held['kind']!='held':continue
        bucket=[a for a in actions if (a['period'],a['time'])==(held['period'],held['time'])
                and a['kind'] in ['fg','ft_trip','and_one','to','oreb','dreb','held','retained_ft']]
        rebounds=[a for a in bucket if a['kind']=='oreb' and a['id']<held['id']]
        shots=[a for a in bucket if a['kind']=='fg' and a['id']>held['id'] and '2ndchance' in a['text'].lower()]
        if 'heldball' in held['text'].lower() and len(bucket)==3 and len(rebounds)==len(shots)==1 and rebounds[0]['team']==shots[0]['team']:
            rebound,shot=rebounds[0],shots[0]
            prior=[a for a in actions if a['period']==held['period'] and a['kind'] in ['fg','ft_trip','and_one','to','oreb','dreb','held','retained_ft']
                   and 0<held['time']-a['time']<=5]
            latest=max((a['time'] for a in prior),default=None);previous=[a for a in prior if a['time']==latest]
            if len(previous)==1 and previous[0]['kind']=='fg' and previous[0]['result']=='missed' and previous[0]['team']==shot['team']:
                held['held_retention_proven']=True;held['held_retention_team']=shot['team']
                support=previous[0]['events']+rebound['events']+held['events']+shot['events']
                held['held_retention_evidence']=[{'event_id':e['id'],'period':e['period'],'time':e['time']} for e in support]
                held['must_follow_ids']=sorted(set(held.get('must_follow_ids',[])+[rebound['id']]))
                shot['must_follow_ids']=sorted(set(shot.get('must_follow_ids',[])+[held['id']]))
                repair('held_retained_by_explicit_second_chance_shot',previous[0]['events']+rebound['events']+held['events']+shot['events'],
                       'Unique prior same-team miss and source-ordered same-clock offensive rebound, held marker, and explicit second-chance shot identify continuation of that offense. Preserve all three actions and require rebound→held→shot; no intervening transfer is inserted.')
                continue
        following=[a for a in actions if a['period']==held['period'] and a['kind'] in ['fg','ft_trip','and_one','to','oreb','dreb','retained_ft']
                   and held['time']<a['time']<=held['time']+5]
        if not following:continue
        time=min(a['time'] for a in following);first=[a for a in following if a['time']==time]
        trips=[a for a in first if a['kind'] in ['ft_trip','and_one'] and any(e['kind']=='ft' and '2ndchance' in e['text'].lower() for e in a['events'])]
        if len(trips)!=1 or any(a['team']!=trips[0]['team'] and a['kind'] in ['fg','to','oreb','dreb'] for a in first):continue
        trip=trips[0]
        rebounds=[a for a in actions if a['kind']=='oreb' and (a['period'],a['team'])==(held['period'],trip['team'])
                  and a['time']==held['time'] and a['id']<held['id']]
        if len(rebounds)!=1:continue
        held['held_retention_proven']=True;held['held_retention_team']=trip['team']
        support=rebounds[0]['events']+held['events']+trip['events']
        held['held_retention_evidence']=[{'event_id':e['id'],'period':e['period'],'time':e['time']} for e in support]
        held['must_follow_ids']=sorted(set(held.get('must_follow_ids',[])+[rebounds[0]['id']]))
        repair('held_retained_by_explicit_second_chance_ft',rebounds[0]['events']+held['events']+trip['events'],
               'Offensive rebound precedes held ball; next live award within5s is explicitly second-chance FTs for same team. Source continuation excludes an intervening transfer; preserve held event and raw clocks.')


def _link_foul_awards(actions,events,repair):
    """Require the unique awarding foul before administration of its FTs.

    A foul processed after its terminal FT could incorrectly award a second
    possession. Raw event clocks remain unchanged when aligning action clocks.
    """
    proposals=[]
    terminal_kinds={'ft_trip','and_one','and_one_violation'}
    live_kinds={'fg','ft','to','oreb','dreb','held','jump_win'}
    for trip in actions:
        if trip['kind'] not in terminal_kinds and not trip.get('ft_violation'):continue
        low=min(e['time'] for e in trip['events']);high=max(e['time'] for e in trip['events'])
        trip_ids={e['id'] for e in trip['events']}
        candidates=[]
        for foul in actions:
            if foul['kind']!='foul' or foul.get('special') or foul['period']!=trip['period'] or foul['team']==trip['team']:continue
            text=foul['text'].lower()
            if any(x in text for x in ['double','simultaneous','challenge','technical','flagrant']):continue
            if trip['kind']=='and_one_violation':
                compatible='shooting' in text and foul.get('award') in [None,1]
            else:
                bonus_front_miss=(trip.get('attempts')==1 and len(trip['events'])==1
                                  and trip['events'][0]['result']=='missed')
                drawn=[e for e in events if e['type']=='Draw Foul' and e['period']==foul['period']
                       and e['team']==trip['team'] and e['player']==trip['player']
                       and abs(e['time']-foul['time'])<=2 and abs(e['id']-foul['id'])<=4]
                unnumbered_award=(foul.get('award') is None and len(drawn)==1
                                  and low-5<=foul['time']<=high+5)
                compatible=(foul.get('award')==trip.get('award_attempts',trip.get('attempts')) or unnumbered_award or
                            (foul.get('award') is None and 'oneandone' in text
                             and (trip.get('attempts')==2 or bonus_front_miss)))
            if not compatible or (not low-15<=foul['time']<=high+15 and foul['id'] not in trip.get('stoppage_award_ids',[])):continue
            administered=[a for a in actions if a is not trip and a['kind']=='ft_trip'
                          and (a['period'],a['team'],a['time'])==(foul['period'],trip['team'],foul['time'])
                          and foul['time']<low and a.get('attempts')==foul.get('award')
                          and foul['id']<min(e['id'] for e in a['events'])<min(trip_ids)
                          and [e['attempt'] for e in a['events']]==list(range(1,(a.get('attempts') or 0)+1))]
            if len(administered)==1:continue  # This earlier ordinary award was already completed.
            interval_low=min(low,foul['time']);interval_high=max(high,foul['time'])
            between=[e for e in events if e['period']==trip['period'] and e['id'] not in trip_ids
                     and e['kind'] in live_kinds and interval_low<e['time']<interval_high]
            others=[a for a in actions if a['kind']=='foul' and a['id']!=foul['id']
                    and a['period']==foul['period'] and abs(a['time']-foul['time'])<=2]
            if not between and not others:candidates.append(foul)
        if len(candidates)==1:proposals.append((trip,candidates[0]))
    for trip,foul in proposals:
        if sum(other['id']==foul['id'] for _,other in proposals)!=1:continue
        trip['must_follow_ids']=sorted(set(trip.get('must_follow_ids',[])+[foul['id']]))
        drawn=[e for e in events if e['type']=='Draw Foul' and e['period']==foul['period']
               and (e['team'],e['player'])==(trip['team'],trip['player']) and abs(e['time']-foul['time'])<=2]
        defensive=[a for a in actions if a['kind']=='dreb' and (a['period'],a['team'],a['player'])==
                   (trip['period'],trip['team'],trip['player']) and abs(a['time']-foul['time'])<=2]
        if trip['kind']=='ft_trip' and len(drawn)==len(defensive)==1:
            rebound=defensive[0];exclude={e['id'] for e in trip['events']}|{rebound['id']}
            prior=[e for e in events if e['period']==trip['period'] and e['kind'] in live_kinds
                   and e['id'] not in exclude and e['time']<=rebound['time']]
            latest=max((e['time'] for e in prior),default=None);misses=[e for e in prior if e['time']==latest]
            # A same-clock offensive rebound followed by an explicitly
            # second-chance miss can establish the final miss unambiguously.
            if len(misses)==2:
                ordered=sorted(misses,key=lambda e:e['id']);oreb,miss=ordered
                if (oreb['kind']=='oreb' and miss['kind']=='fg' and miss['result']=='missed'
                        and oreb['team']==miss['team']!=trip['team'] and '2ndchance' in miss['text'].lower()
                        and miss['id']<rebound['id']):
                    miss_action=next((a for a in actions if a['id']==miss['id']),None)
                    if miss_action is not None:
                        miss_action['must_follow_ids']=sorted(set(miss_action.get('must_follow_ids',[])+[oreb['id']]))
                        misses=[miss]
            before_award=(len(misses)==1 and (misses[0]['time']<foul['time'] or
                          (misses[0]['time']==foul['time'] and misses[0]['id']<foul['id']
                           and misses[0]['id']<min(e['id'] for e in trip['events']))))
            if before_award and misses[0]['kind']=='fg' and misses[0]['result']=='missed' and misses[0]['team']!=trip['team']:
                rebound['must_follow_ids']=sorted(set(rebound.get('must_follow_ids',[])+[misses[0]['id']]))
                foul['must_follow_ids']=sorted(set(foul.get('must_follow_ids',[])+[rebound['id']]))
                repair('named_defensive_rebounder_fouled_before_fts',misses+rebound['events']+[drawn[0]]+foul['events']+trip['events'],
                       'Unique opposing miss and defensive rebound by the explicitly fouled FT shooter identify miss→rebound→foul→FT causal order; preserve every original event and clock.')
        if any(e['kind']=='ft' and '2ndchance' in e['text'].lower() for e in trip['events']):
            rebounds=[a for a in actions if a['kind']=='oreb' and (a['period'],a['team'])==
                      (trip['period'],trip['team']) and a['time']==foul['time']
                      and a['id']<min(e['id'] for e in trip['events'])]
            if len(rebounds)==1:
                rebound=rebounds[0]
                before=[e for e in events if e['period']==trip['period'] and e['kind'] in live_kinds
                        and (e['time']<rebound['time'] or (e['time']==rebound['time'] and e['id']<rebound['id']))]
                latest=max((e['time'] for e in before),default=None)
                previous=[e for e in before if e['time']==latest]
                if not (len(previous)==1 and previous[0]['kind']=='fg' and previous[0]['result']=='missed' and previous[0]['team']==trip['team']):
                    previous=[e for e in events if e['kind']=='fg' and e['result']=='missed' and e['team']==trip['team']
                              and e['period']==trip['period'] and e['time']==rebound['time']
                              and e['id'] not in {x['id'] for x in trip['events']}
                              and e['id']<min(x['id'] for x in trip['events'])]
                if len(previous)==1 and previous[0]['kind']=='fg' and previous[0]['result']=='missed' and previous[0]['team']==trip['team']:
                    rebound['must_follow_ids']=sorted(set(rebound.get('must_follow_ids',[])+[previous[0]['id']]))
                    foul['must_follow_ids']=sorted(set(foul.get('must_follow_ids',[])+[rebound['id']]))
                    repair('second_chance_ft_after_named_offensive_rebound',previous+rebound['events']+foul['events']+trip['events'],
                           'FT source explicitly marks second-chance offense after unique preceding same-team FG miss. Unique same-clock offensive rebound by that team precedes award in source records; the rebounder may pass before the foul. Require rebound before foul, preserving every player identity and statistic.')
        if foul['time']>trip['time']:
            foul['time']=trip['time']
            foul['uncertain_control_start']=True
            repair('awarding_foul_before_own_ft_group',foul['events']+trip['events'],
                   'Unique ordinary award must precede its own FT administration. Align later action clock to matched group while preserving all raw event clocks and requiring causal order.')


def resolved_one_shot_ambiguities(actions):
    """Preparatory ambiguity IDs resolved by a uniquely evidenced actual group."""
    return {event_id for action in actions if action['kind'] == 'and_one'
            for event_id in action.get('resolved_ambiguous_and_one_ids', [])}
