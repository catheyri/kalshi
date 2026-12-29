"""Held retention conditional on exact external TO/steal/live-rebound totals.

NCAA Statistics Manual Section 3 Art. 2 A.R. 1 distinguishes simultaneous
miss recovery from losing already established control through the arrow. The
latter requires a turnover and steal. These annotations alone cannot certify
pace; the caller must apply independent, complete per-team statistical gates.
Section 4 Arts. 1–2 also covers established entitlement; the >5s condition
below is a conservative engineering guard for its near-instantaneous exception,
not a time threshold specified by the manual.
"""
from copy import deepcopy
from ordering import solve_bucket

LIVE = {'fg','ft_trip','and_one','and_one_violation','to','oreb','dreb','held',
        'jump_win','retained_ft','technical_ft','own_basket'}


def infer_held_control_retention(actions, events, issue, repair):
    result = deepcopy(actions)
    teams = sorted({a['team'] for a in result if a.get('team')})
    if len(teams) != 2:
        return result
    for held in result:
        if held['kind'] != 'held' or held.get('held_retention_proven') or 'heldball' not in held['text'].casefold():
            continue
        period, time = held['period'], held['time']
        previous = [a for a in result if a['period']==period and a['time']<time and a['kind'] in LIVE]
        if not previous:
            continue
        prior_time = max(a['time'] for a in previous)
        if not 0 < time-prior_time <= 30:
            continue
        bucket = [a for a in result if a['period']==period and a['time']==prior_time]
        rebounds = [a for a in bucket if a['kind'] in ['oreb','dreb']]
        made=[a for a in bucket if a['kind']=='fg' and a['result']=='made']
        made_fts=[a for a in bucket if a['kind'] in ['ft_trip','and_one'] and a['result']=='made']
        turnovers=[a for a in bucket if a['kind']=='to' and not a.get('ft_violation')
                   and not any(e['kind']=='ft' for e in a['events'])]
        matched_fouls=set();anchor_stats=set();extra_evidence=[];proof=None;winner=None
        if len(rebounds)==1:
            rebound=rebounds[0];player=(rebound.get('player') or '').strip().casefold()
            team_rebound=player=='team' or 'team;' in rebound['text'].casefold()
            if not player or player=='coach' or (team_rebound and time-prior_time<=5):continue
            if any(a['kind'] in LIVE-{'fg','oreb','dreb','ft_trip'} or
                   (a['kind'] in ['fg','ft_trip'] and a['result']!='missed') for a in bucket):continue
            matched_fouls={fid for a in bucket if a['kind']=='ft_trip' for fid in a.get('must_follow_ids',[])}
            if any(a['kind']=='foul' and (a['id'] not in matched_fouls or a.get('special')) for a in bucket):continue
            winner=rebound['team'];proof='established_team_rebound_entitlement' if team_rebound else 'named_live_rebound'
        elif len(made)==1 and time-prior_time>5:
            if any(a['kind']=='foul' or (a['kind'] in LIVE and a['id']!=made[0]['id']) for a in bucket):continue
            if made[0].get('retention_candidate'):continue
            winner=next(t for t in teams if t!=made[0]['team']);proof='established_post_basket_entitlement'
        elif len(made_fts)==1 and time-prior_time>5:
            trip=made_fts[0];matched_fouls=set(trip.get('must_follow_ids',[]))
            shots=[e for e in trip['events'] if e['kind']=='ft']
            if [e['attempt'] for e in shots]!=list(range(1,(trip.get('attempts') or 0)+1)):continue
            if any((a['kind'] in LIVE and a['id']!=trip['id']) or
                   (a['kind']=='foul' and (a['id'] not in matched_fouls or a.get('special'))) for a in bucket):continue
            winner=next(t for t in teams if t!=trip['team']);proof='established_post_ordinary_ft_entitlement'
        elif len(turnovers)==1:
            turnover=turnovers[0]
            if any(a['kind']=='foul' or (a['kind'] in LIVE and a['id']!=turnover['id']) for a in bucket):continue
            steals=[e for e in events if (e['period'],e['time'],e['kind'])==(period,prior_time,'steal')]
            if len(steals)!=1 or steals[0]['team']==turnover['team'] or (steals[0].get('player') or '').strip().casefold() in ['','team','coach']:continue
            winner=steals[0]['team'];proof='live_turnover_with_named_opposing_steal'
            anchor_stats={turnover['id'],steals[0]['id']};extra_evidence=steals
        else:continue
        interval = [e for e in events if e['period']==period and prior_time<=e['time']<=time+5]
        if any(e['kind'] in ['to','steal'] and e['id'] not in anchor_stats for e in interval):
            continue
        if any((e['type'] in ['Commits Foul','Draw Foul'] and not (e['time']==prior_time and matched_fouls)) or e.get('special') or
               any(word in e['text'].casefold() for word in ['technical','flagrant','violation'])
               for e in interval if e['time']<=time):
            continue
        if any(a['period']==period and prior_time<a['time']<=time and a['kind'] in LIVE
               and not (a['time']==time and a['kind']=='held' and 'heldball' in a['text'].casefold()) for a in result):
            continue
        outcomes, limited = set(), False
        for incoming in [(-1,-1),(0,-1),(0,0),(1,-1),(1,1)]:
            solved = solve_bucket(incoming,bucket,teams,1200 if period<=2 else 300)
            if solved is None:
                limited=True
                break
            outcomes.update(key[:2] for key in solved)
        if limited or outcomes!={(teams.index(winner),-1)}:
            continue
        evidence = [e for a in bucket for e in a['events']]+extra_evidence+held['events']
        if held.get('held_awarded_team') not in [None,winner]:
            issue('held_control_turnover_evidence_conflict',[e['id'] for e in evidence],
                  {'prior_named_control':winner,'explicit_held_winner':held['held_awarded_team']})
            continue
        held['held_retention_proven']=True
        held['held_retention_team']=winner
        held['held_control_requires_stat_match']=True
        held['held_control_proof']=proof
        held['held_control_evidence_ids']=[e['id'] for e in evidence]
        repair('named_control_held_retention_requires_stat_match',evidence,
               f'Prior {proof} within30s establishes one owner without a pending miss under every feasible incoming state, without intervening control, foul or another turnover/steal. Entitlement-only anchors require more than5s elapsed as a conservative guard against the near-instantaneous exception. Losing established control/entitlement through a held-ball award requires turnover accounting. Retention is conditional on independent exact per-team turnover, steal and live-rebound box reconciliation; held-row team and arrow parity are not used. Every held row remains present.')
    return result
