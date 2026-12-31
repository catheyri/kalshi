"""Conditional count evidence; original FT numbering and incomplete issue remain.

Only external validation can qualify this evidence after core-stat reconciliation
and a complete invariant graph. No attempt, event, or administration is invented.
"""
from additional_control import _prior_bucket_ownership
from penalties import _drawn

CONTROL={'fg','ft_trip','and_one','to','oreb','dreb','held','jump_win','own_basket','technical_ft','retained_ft'}

def _complete_other_trip(action,events):
    shots=[e for e in action['events'] if e['kind']=='ft']
    if not shots:return True
    n=shots[0].get('attempts');numbers=sorted(e['attempt'] or 0 for e in shots)
    if n and numbers==list(range(1,n+1)):return True
    return (len(shots)==1 and numbers==[1] and n==2 and shots[0]['result']=='missed'
            and any(f['type']=='Commits Foul' and not f['special'] and f['period']==action['period']
                    and f['team']!=action['team'] and abs(f['time']-action['time'])<=2
                    and 'oneandone' in f['text'].lower() for f in events))

def mark_isolated_made_ft_counts(actions,events,repair):
    teams=sorted({e['team'] for e in events if e['team']})
    if len(teams)!=2:return actions
    event_by_id={e['id']:e for e in events}
    for trip in actions:
        shots=[e for e in trip['events'] if e['kind']=='ft']
        if (trip['kind']!='ft_trip' or len(shots)!=1 or shots[0]['attempt']!=1
            or shots[0]['attempts']!=2 or trip['result']!='made'):continue
        if any(e['kind']=='ft' and e['period']==trip['period'] and e['team']==trip['team']
               and e['player']==trip['player'] and e['attempt']==2 and e['attempts']==2 for e in events):continue
        stopped=[e for e in events if e['kind']=='ft' and e['period']==trip['period']
                 and abs(e['time']-trip['time'])<=2 and e['team']==trip['team']]
        if len(stopped)!=1:continue
        fouls=[e for e in events if e['type']=='Commits Foul' and e['period']==trip['period']
               and abs(e['time']-trip['time'])<=2]
        if len(fouls)!=1:continue
        foul=fouls[0]
        if (foul['special'] or foul['team']==trip['team'] or foul['time']!=trip['time']
            or foul.get('award')!=2 or _drawn(foul,events)!=trip['player']):continue
        drawn=[e for e in events if e['type']=='Draw Foul' and e['period']==trip['period']
               and e['time']==trip['time'] and e['team']==trip['team'] and e['player']==trip['player']
               and abs(e['id']-foul['id'])<=3]
        if len(drawn)!=1:continue
        if any(e['kind']=='fg' and e['result']=='made' and e['team']==trip['team']
               and e['period']==trip['period'] and abs(e['time']-trip['time'])<=15
               and (e['time']<=trip['time'] or e['id']<shots[0]['id']) for e in events):continue
        team_order=[trip['team']]+[x for x in teams if x!=trip['team']]
        prior=_prior_bucket_ownership(actions,trip,team_order)
        if prior.get('states')!=[[0,-1]]:continue
        if any(a is not trip and a['period']==trip['period'] and a['time']==trip['time']
               and a['kind'] in CONTROL for a in actions):continue
        following=[a for a in actions if a['period']==trip['period'] and a['time']>trip['time']
                   and a['kind'] in CONTROL|{'foul'}]
        if not following:continue
        next_time=min(a['time'] for a in following);following=[a for a in following if a['time']==next_time]
        if not all(a['kind'] in ['fg','to'] and a['team']==team_order[1] for a in following):continue
        if any(e['type']=='Commits Foul' and e['period']==trip['period']
               and trip['time']<e['time']<=next_time for e in events):continue
        if not all(_complete_other_trip(a,events) for a in actions if a is not trip):continue
        trip['isolated_made_ft_requires_reference']=True;trip['uncertain_control_start']=True
        ids={shots[0]['id'],foul['id'],drawn[0]['id'],*prior['event_ids']}
        next_ids=sorted({e['id'] for a in following for e in a['events']});ids.update(next_ids)
        repair('isolated_made_ft_count_evidence',[event_by_id[i] for i in sorted(ids)],{
            'candidate_ft_ids':[shots[0]['id']],'ordinary_foul_id':foul['id'],'drawn_foul_id':drawn[0]['id'],
            'prior_owner_proof':prior,'prior_team_order':team_order,'next_offense_ids':next_ids,
            'requires_full_graph':True,'requires_external_all_core':True,'numbering_status':'unresolved',
            'scope':'One observed ordinary award ends before next opponent offense. Original attempt numbering and incomplete-trip issue remain; no missing attempt, cancellation, or penalty administration is inferred.'})
    return actions
