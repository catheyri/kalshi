"""Constrain ordinary-technical TO interpretations with observed control facts."""


def constrain_technical_turnover_alternatives(actions, events, issue, repair):
    """Permit live TO interpretation only across independently observed ownership.

    This never creates a turnover or selects a count. The same actual source TO
    remains count-neutral or a live transfer; all complete graph paths must agree.
    A prior live bucket must independently end with the fouler owning the ball,
    and the first subsequent live offense must belong to the opponent, without
    another live/control/foul event between those observations. In particular,
    equal opposing technicals alone cannot generate a hypothetical TO loop.
    """
    from additional_control import _prior_bucket_ownership

    candidates=[a for a in actions if a['kind']=='statistical_to'
                and a.get('technical_to_control_candidate')]
    for action in candidates:
        action.pop('technical_to_control_uncertain',None)
    event_by_id={e['id']:e for e in events}
    team_names={e['team'] for e in events if e['team']}
    if len(team_names)!=2:
        for action in candidates:
            if action.get('unadministered_technical_turnover'):
                issue('unadministered_technical_turnover_control_unproven',[action['id']],
                      detail={'reason':'Unknown two-team control identity'})
        return actions
    live={'fg','ft_trip','and_one','and_one_violation','to','oreb','dreb','held','jump_win','retained_ft','foul'}
    offensive={'fg','ft_trip','and_one','and_one_violation','to'}
    for action in candidates:
        teams=[action['team']]+sorted(team_names-{action['team']})
        if len(teams)!=2:
            continue
        proof=_prior_bucket_ownership(actions,action,teams)
        resolving_rebounds=[]
        if proof.get('states')==[[0,0]]:
            resolving_rebounds=[a for a in actions if a['kind']=='oreb'
                                and a['period']==action['period'] and a['time']==action['time']
                                and a['team']==action['team'] and a['player']==action['player']
                                and a['id']<action['id']]
            if len(resolving_rebounds)!=1:
                continue
        elif proof.get('states')!=[[0,-1]] or action.get('technical_rebound_to_control_candidate'):
            continue
        following=[a for a in actions if a['period']==action['period']
                   and a['time']>action['time'] and a['kind'] in live]
        if not following:
            continue
        time=min(a['time'] for a in following)
        after=[a for a in following if a['time']==time]
        offense=[a for a in after if a['kind'] in offensive]
        following_teams={a['team'] for a in offense}
        unadministered=action.get('unadministered_technical_turnover',False)
        if (not offense or (not unadministered and following_teams!={teams[1]})
            or (unadministered and (len(following_teams)!=1 or not following_teams<=set(teams)))):
            continue
        if any(a['kind'] in ['held','jump_win','retained_ft','oreb','dreb'] for a in after):
            continue
        interfering=[a for a in actions if a['period']==action['period']
                     and proof['time']<a['time']<time and a['id']!=action['id']
                     and a not in resolving_rebounds
                     and a['kind'] not in ['technical_ft','statistical_to','deadball']]
        if interfering:
            continue
        action['technical_to_control_uncertain']=True
        if resolving_rebounds:
            action['rebound_technical_to_control_uncertain']=True
            action['must_follow_ids']=sorted(set(action.get('must_follow_ids',[])
                                                 +[a['id'] for a in resolving_rebounds]))
        after_ids=sorted({e['id'] for a in offense for e in a['events']})
        action['technical_to_control_evidence']={
            'prior_bucket':proof,'prior_team_order':teams,
            'next_offense_ids':after_ids,'next_offense_time':time,
            'next_offense_team':next(iter(following_teams)),
            'interpretations':['statistical_only','actual_live_turnover'],
        }
        if resolving_rebounds:
            action['technical_to_control_evidence']['resolving_rebound_ids']=[a['id'] for a in resolving_rebounds]
        ids=set(proof['event_ids']+after_ids+[action['id']])
        ids.update(a['id'] for a in resolving_rebounds)
        if unadministered:ids.add(action['technical_marker_id'])
        repair('technical_turnover_observed_control_alternative',
               [event_by_id[i] for i in sorted(ids) if i in event_by_id],
               ('An independently solved preceding live bucket proves fouler ownership and a pending same-team miss; the unique same-player offensive rebound recorded before the technical TO at the same clock resolves that miss. Require the TO after that actual rebound. '
                if resolving_rebounds else 'An independently solved preceding live bucket proves fouler ownership with no pending miss. ')
               +'The next live offense belongs uniquely to one observed team, with no other intervening live event, foul or held ball. The recorded individual technical offensive turnover may be live or statistical; retain both interpretations and require invariant complete graph counts. An unadministered marker additionally requires external FT/score reconciliation and keeps its administration-unknown warning. No turnover or boundary time is invented.')
    for action in candidates:
        if action.get('unadministered_technical_turnover') and not action.get('technical_to_control_uncertain'):
            issue('unadministered_technical_turnover_control_unproven',
                  [action['id'],action['technical_marker_id']],
                  detail={'reason':'No independent prior-owner/no-miss and uniquely observed next-offense proof',
                          'requires_full_graph_control_proof':True})
    return _contact_technical_during_and_one(actions,events,repair)


def _contact_technical_during_and_one(actions,events,repair):
    """Retain two TO interpretations only within a proved and-one stoppage.

    The made basket and its separately evidenced sole FT already form one
    scoring action. An exact-player contact technical/TO recorded between them
    can be a statistical credit. Its retained-ball award independently transfers
    control. Keep the live alternative as well and require the entire graph to
    agree; do not use this inference for a count-ledger certificate.
    """
    for action in actions:
        if (action['kind']!='to' or 'turnover offensive' not in action['text'].lower()
            or 'offensivegoaltending' in action['text'].lower() or action['player']=='team'):
            continue
        awards=[f for f in actions if f.get('retained_ball_award') and f['period']==action['period']
                and f['time']==action['time'] and f['team']==action['team'] and f['player']==action['player']
                and 'contactdeadball' in f['text'].lower()]
        if len(awards)!=1:
            continue
        foul=awards[0]
        retained=[t for t in actions if t['kind']=='retained_ft' and t.get('penalty_id')==foul['id']]
        andones=[t for t in actions if t['kind']=='and_one' and t['period']==action['period']
                 and t['time']==action['time'] and t['team']==action['team']]
        if len(retained)!=1 or len(andones)!=1:
            continue
        andone=andones[0]
        goals=[e for e in andone['events'] if e['kind']=='fg']
        attempts=[e for e in andone['events'] if e['kind']=='ft']
        if (len(goals)!=1 or len(attempts)!=1
            or not goals[0]['id']<min(action['id'],foul['id'])<=max(action['id'],foul['id'])<attempts[0]['id']):
            continue
        other_live=[b for b in actions if b is not action and b is not andone and b is not retained[0]
                    and b['period']==action['period'] and b['time']==action['time']
                    and b['kind'] in ['fg','ft_trip','and_one','retained_ft','technical_ft','to',
                                      'oreb','dreb','held','jump_win','own_basket']]
        corroboration=[e for e in events if e['period']==action['period'] and abs(e['time']-action['time'])<=2
                       and ((e['kind']=='steal' and e['team']!=action['team'])
                            or (e['type']=='Commits Foul' and not e['special'] and e['team']==action['team']
                                and 'offensive' in e['text'].lower()))]
        if other_live or corroboration:
            continue
        action['kind']='statistical_to'
        action['technical_to_control_uncertain']=True
        action['retained_technical_to_control_uncertain']=True
        repair('contact_technical_with_pending_and_one',[action,foul]+andone['events']+retained[0]['events'],
               'An exact-player contact technical/offensive-turnover pair lies between the made FG and sole FT of an independently identified and-one. No competing live action, steal or ordinary offensive foul exists. The separately recorded retained penalty awards control; preserve both live and statistical turnover interpretations and require complete graph count agreement. All baskets, free throws and turnover credits remain unchanged.')
    return actions
