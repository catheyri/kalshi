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
        if proof.get('states')!=[[0,-1]]:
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
                     and a['kind'] not in ['technical_ft','statistical_to','deadball']]
        if interfering:
            continue
        action['technical_to_control_uncertain']=True
        after_ids=sorted({e['id'] for a in offense for e in a['events']})
        action['technical_to_control_evidence']={
            'prior_bucket':proof,'prior_team_order':teams,
            'next_offense_ids':after_ids,'next_offense_time':time,
            'next_offense_team':next(iter(following_teams)),
            'interpretations':['statistical_only','actual_live_turnover'],
        }
        ids=set(proof['event_ids']+after_ids+[action['id']])
        if unadministered:ids.add(action['technical_marker_id'])
        repair('technical_turnover_observed_control_alternative',
               [event_by_id[i] for i in sorted(ids) if i in event_by_id],
               'An independently solved preceding live bucket proves fouler ownership with no pending miss. The next live offense belongs uniquely to one observed team, with no intervening live event, foul or held ball. The recorded individual Class A offensive turnover may be live or statistical; retain both interpretations and require invariant complete graph counts. An unadministered marker additionally requires external FT/score reconciliation and keeps its administration-unknown warning. No turnover or boundary time is invented.')
    for action in candidates:
        if action.get('unadministered_technical_turnover') and not action.get('technical_to_control_uncertain'):
            issue('unadministered_technical_turnover_control_unproven',
                  [action['id'],action['technical_marker_id']],
                  detail={'reason':'No independent prior-owner/no-miss and uniquely observed next-offense proof',
                          'requires_full_graph_control_proof':True})
    return actions
