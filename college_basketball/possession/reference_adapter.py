"""Reconcile a conflicting turnover reference using independently cached boxes.

No event or possession is altered. Athlete box scores and the explicitly named
ESPN teamTurnovers field independently decompose the total; existing aggregates
that already include Team turnovers are never incremented. The source schemas
are corroborated against three archived official school box scores in
source_conflict_review.json. Missing, contradictory or incomplete evidence fails
closed. Fetching is a separate, explicit operation, never part of validation.
"""
from collections import Counter
from copy import deepcopy
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re


ROOT=Path(__file__).resolve().parents[1]
FG_TYPES={'Three Point Jumper','Two Point Jumper','Layup','Dunk','Hook','Tip In'}
PAIR_KEYS={'fieldGoalsMade-fieldGoalsAttempted':('fgm','fga'),
           'threePointFieldGoalsMade-threePointFieldGoalsAttempted':('tpm','tpa'),
           'freeThrowsMade-freeThrowsAttempted':('ftm','fta')}
BOX_KEYS={'fgm':'field_goals_made','fga':'field_goals_attempted',
          'tpm':'three_point_field_goals_made','tpa':'three_point_field_goals_attempted',
          'ftm':'free_throws_made','fta':'free_throws_attempted','points':'team_score'}
OTHER_STATS={'offensiveRebounds':('offensive_rebounds','Offensive Rebound'),
             'defensiveRebounds':('defensive_rebounds','Defensive Rebound'),
             'steals':('steals','Steal')}


def _number(value):
    if isinstance(value,bool) or not re.fullmatch(r'\d+(?:\.0+)?',str(value)):
        raise ValueError('non_integer_statistic')
    return int(float(value))


def _identity(value):
    return str(_number(value))


def _time(value):
    return datetime.fromisoformat(str(value).replace('Z','+00:00'))


def _core(values):
    result={}
    for key,(made,attempted) in PAIR_KEYS.items():
        parts=str(values[key]).split('-')
        if len(parts)!=2:raise ValueError('invalid_shooting_pair')
        result[made],result[attempted]=map(_number,parts)
        if result[made]>result[attempted]:raise ValueError('invalid_shooting_totals')
    result['points']=_number(values['points'])
    if result['points']!=2*result['fgm']+result['tpm']+result['ftm']:
        raise ValueError('inconsistent_shooting_points')
    return result


def _event_stats(rows):
    fgs=[e for e in rows if e['event_type'] in FG_TYPES]
    fts=[e for e in rows if e['event_type']=='Free Throw']
    tos=[e for e in rows if e['event_type']=='Turnover'
         and 'wrongbasket' not in (e.get('event_description') or '').lower()]
    team=[e for e in tos if (e.get('event_description') or '').split(',',1)[0].strip().lower()=='team']
    result={'fgm':sum(e['event_result']=='made' for e in fgs),'fga':len(fgs),
            'tpm':sum(e['event_type']=='Three Point Jumper' and e['event_result']=='made' for e in fgs),
            'tpa':sum(e['event_type']=='Three Point Jumper' for e in fgs),
            'ftm':sum(e['event_result']=='made' for e in fts),'fta':len(fts)}
    result['points']=2*result['fgm']+result['tpm']+result['ftm']
    return result,tos,team


def _player_box(block):
    statistics=block.get('statistics',[])
    if len(statistics)!=1:raise ValueError('ambiguous_player_box')
    block=statistics[0];keys=block.get('keys',[])
    required=set(PAIR_KEYS)|{'points','turnovers'}
    if len(keys)!=len(set(keys)) or not required<=set(keys):
        raise ValueError('missing_player_stat_columns')
    totals=block.get('totals',[])
    if len(totals)!=len(keys):raise ValueError('missing_player_totals')
    total_values=dict(zip(keys,totals));summed=Counter();players=[];seen=set()
    for athlete in block.get('athletes',[]):
        if not athlete.get('stats') and athlete.get('didNotPlay') is True:
            continue
        if len(athlete.get('stats',[]))!=len(keys):raise ValueError('incomplete_athlete_row')
        ident=_identity(athlete['athlete']['id'])
        if ident in seen:raise ValueError('duplicate_athlete')
        seen.add(ident)
        values=dict(zip(keys,athlete['stats']));stats=_core(values)
        stats['turnovers']=_number(values['turnovers']);summed.update(stats)
        other={key:_number(values[key]) for key in OTHER_STATS if key in values}
        summed.update(other)
        players.append({'athlete_id':ident,'name':athlete['athlete'].get('displayName'),
                        'turnovers':stats['turnovers'],'core':{k:v for k,v in stats.items() if k!='turnovers'},
                        'other_stats':other})
    if not players:raise ValueError('missing_athlete_rows')
    expected=_core(total_values)
    if any(summed[k]!=v for k,v in expected.items()):raise ValueError('athlete_core_totals_disagree')
    other_sums={key:summed[key] for key in OTHER_STATS if key in total_values}
    other_totals={key:_number(total_values[key]) for key in OTHER_STATS if key in total_values}
    return expected,summed['turnovers'],_number(total_values['turnovers']),players,other_sums,other_totals


def reconcile_turnover_reference(summary, ncaa_rows, boxes, schedule, provenance=None):
    """Return copied boxes, auditable corrections and rejected-proof diagnostics."""
    corrected=deepcopy(boxes);certificates=[];diagnostics=[]
    if not ncaa_rows or len(boxes)!=2:
        return corrected,certificates,[{'reason':'missing_two_team_reference'}]
    try:
        gid=_identity(schedule['game_id']);header=summary['header']
        if _identity(header['id'])!=gid or len(header.get('competitions',[]))!=1:
            raise ValueError('summary_game_identity_mismatch')
        if header.get('league',{}).get('id') not in ['41',41]:
            raise ValueError('summary_not_mens_college_basketball')
        competition=header['competitions'][0]
        if (_identity(competition['id'])!=gid or _time(competition['date'])!=_time(schedule['date'])
            or competition['status']['type'].get('completed') is not True
            or not schedule.get('status_type_completed')):
            raise ValueError('summary_date_or_completion_mismatch')
        if any(_identity(e['espn_game_id'])!=gid for e in ncaa_rows):
            raise ValueError('event_game_identity_mismatch')
        competitors=competition.get('competitors',[])
        if len(competitors)!=2:raise ValueError('ambiguous_competitors')
        by_competitor={_identity(c['id']):c for c in competitors}
        by_box={_identity(b['team_id']):b for b in boxes}
        team_blocks=summary['boxscore'].get('teams',[])
        player_blocks=summary['boxscore'].get('players',[])
        by_team={_identity(b['team']['id']):b for b in team_blocks}
        by_player={_identity(b['team']['id']):b for b in player_blocks}
        if (len(by_competitor)!=2 or len(by_box)!=2 or len(team_blocks)!=2 or len(player_blocks)!=2
            or set(by_competitor)!=set(by_box) or set(by_team)!=set(by_box) or set(by_player)!=set(by_box)):
            raise ValueError('reference_team_identity_mismatch')
        names={}
        for side in ['home','away']:
            value=ncaa_rows[0].get(side+'_espn_team_id')
            if value is not None and _identity(value) in by_box:names[_identity(value)]=ncaa_rows[0][side]
        if len(names)==1:
            other=next(iter(set(by_box)-set(names)))
            remaining={ncaa_rows[0]['home'],ncaa_rows[0]['away']}-set(names.values())
            if len(remaining)==1:names[other]=remaining.pop()
        if len(names)!=2:raise ValueError('unresolved_event_team_identity')
        facts={}
        for team_id,box in by_box.items():
            comp=by_competitor[team_id];side=comp['homeAway']
            if side not in ['home','away'] or _identity(schedule[side+'_id'])!=team_id:
                raise ValueError('schedule_competitor_mismatch')
            if (_number(comp['score'])!=_number(box['team_score'])
                or _number(comp['score'])!=_number(schedule[side+'_score'])
                or len(comp.get('linescores',[]))!=_number(schedule['status_period'])):
                raise ValueError('score_or_period_mismatch')
            stat_rows=by_team[team_id].get('statistics',[])
            values={s['name']:s.get('displayValue') for s in stat_rows}
            if len(values)!=len(stat_rows):raise ValueError('duplicate_team_statistic')
            values['points']=comp['score']
            source_core=_core(values)
            player_core,player_tos,table_tos,players,other_sums,other_totals=_player_box(by_player[team_id])
            event_rows=[e for e in ncaa_rows if e['event_team']==names[team_id]]
            event_core,tos,team_tos=_event_stats(event_rows)
            archived_core={k:_number(box[v]) for k,v in BOX_KEYS.items()}
            if not source_core==player_core==event_core==archived_core:
                raise ValueError('reference_core_shooting_or_score_mismatch')
            facts[team_id]={'core':source_core,'player_tos':player_tos,'table_tos':table_tos,
                'players':players,'source_total':_number(values['totalTurnovers']),
                'source_turnovers':_number(values['turnovers']),
                'source_team':_number(values['teamTurnovers']),
                'event_tos':tos,'event_team_tos':team_tos,'event_name':names[team_id],
                'event_rows':event_rows,'other_sums':other_sums,'other_totals':other_totals,
                'source_other':{key:_number(values[key]) for key in OTHER_STATS if key in values}}
    except (KeyError,ValueError,TypeError,IndexError) as exc:
        return corrected,[],[{'reason':str(exc)}]
    for box in corrected:
        team_id=_identity(box['team_id']);f=facts[team_id]
        original=_number(box['total_turnovers']);actual=len(f['event_tos'])
        if original==actual:continue
        total=f['player_tos']+f['source_team']
        reason=None
        if not f['source_total']==f['source_turnovers']==f['table_tos']:
            reason='live_aggregate_fields_disagree'
        elif len(f['event_team_tos'])!=f['source_team']:
            reason='explicit_team_turnovers_disagree'
        elif len(f['event_tos'])-len(f['event_team_tos'])!=f['player_tos'] or actual!=total:
            reason='individual_turnover_sum_disagrees'
        elif f['source_total']==total:
            method='refreshed_espn_team_total'
        elif f['source_team']>0 and original==f['source_total']==f['player_tos']:
            method='espn_player_plus_explicit_team_turnovers'
        else:
            reason='no_supported_reference_correction'
        if reason:
            diagnostics.append({'team_id':team_id,'reason':reason,'original_total':original,
                                'event_total':actual,'source_total':f['source_total'],
                                'player_sum':f['player_tos'],'explicit_team_turnovers':f['source_team']})
            continue
        box['total_turnovers']=total
        certificates.append({'code':'independent_turnover_reference_reconciled','method':method,
            'field':'total_turnovers',
            'game_id':gid,'team_id':team_id,'team':f['event_name'],
            'original_reference_total':original,'reconciled_reference_total':total,
            'source_aggregate_fields':{'turnovers':f['source_turnovers'],
                'totalTurnovers':f['source_total'],'player_table_total':f['table_tos']},
            'athlete_turnovers_sum':f['player_tos'],'explicit_team_turnovers':f['source_team'],
            'event_turnover_ids':[e['game_play_number'] for e in f['event_tos']],
            'event_team_turnover_ids':[e['game_play_number'] for e in f['event_team_tos']],
            'athlete_rows':f['players'],'both_teams_core_verified':{tid:v['core'] for tid,v in facts.items()},
            'source_provenance':deepcopy(provenance or {}),
            'schema_evidence':'possession/source_conflict_review.json#espn_turnover_decomposition_evidence',
            'source_events_changed':False,'original_source_conflict_preserved':True})
    # Rebound aggregates in archived athlete-derived boxes can omit Team
    # rebounds. Refresh only to an explicitly published live aggregate that
    # independently equals both the player-table total and all actual source
    # credits. Never create a Team rebound from an unexplained difference.
    for box in corrected:
        team_id=_identity(box['team_id']);f=facts[team_id]
        for key,(field,event_type) in OTHER_STATS.items():
            if field not in box or box[field] is None:continue
            credits=[e for e in f['event_rows'] if e['event_type']==event_type
                     and 'deadball' not in (e.get('event_description') or '').lower()]
            team_credits=[e for e in credits if (e.get('event_description') or '').split(',',1)[0].strip().lower()=='team']
            original=_number(box[field]);actual=len(credits)
            if original==actual:continue
            if key not in f['source_other'] or key not in f['other_sums'] or key not in f['other_totals']:
                diagnostics.append({'team_id':team_id,'field':field,'reason':'missing_independent_stat_components'})
                continue
            live=f['source_other'][key];players=f['other_sums'][key];table=f['other_totals'][key]
            # Steals are individual credits; do not infer an unattributed
            # steal component from an aggregate residual.
            if (len(credits)-len(team_credits)!=players or live!=table or live!=actual
                or players+len(team_credits)!=live or (key=='steals' and team_credits)):
                diagnostics.append({'team_id':team_id,'field':field,'reason':'live_player_team_stat_components_disagree',
                    'original_total':original,'event_total':actual,'live_total':live,'player_table_total':table,
                    'athlete_sum':players,'actual_team_credits':len(team_credits)})
                continue
            box[field]=live
            certificates.append({'code':'independent_box_stat_reference_reconciled',
                'method':'refreshed_espn_player_and_team_credits','field':field,
                'game_id':gid,'team_id':team_id,'team':f['event_name'],
                'original_reference_total':original,'reconciled_reference_total':live,
                'live_aggregate':live,'player_table_total':table,'athlete_sum':players,
                'actual_team_credits':len(team_credits),
                'event_credit_ids':[e['game_play_number'] for e in credits],
                'event_team_credit_ids':[e['game_play_number'] for e in team_credits],
                'athlete_rows':f['players'],'both_teams_core_verified':{tid:v['core'] for tid,v in facts.items()},
                'source_provenance':deepcopy(provenance or {}),
                'source_events_changed':False,'original_source_conflict_preserved':True})
    return corrected,certificates,diagnostics


def cached_turnover_reference(tables, cache_dir=None):
    """Read a content-verified cache only; never fetch during validation."""
    original=tables['espn_team_box']
    if len(tables.get('espn_schedule',[]))!=1:
        return deepcopy(original),[],[]
    schedule=tables['espn_schedule'][0]
    try:gid=_identity(schedule['game_id'])
    except (KeyError,ValueError,TypeError):return deepcopy(original),[],[]
    directory=Path(cache_dir) if cache_dir is not None else ROOT/'data/penalty_review/espn_summaries_v3_1'
    path=directory/f'{gid}.json';meta_path=directory/f'{gid}.meta.json'
    if not path.exists() or not meta_path.exists():return deepcopy(original),[],[]
    try:
        blob=path.read_bytes();meta=json.loads(meta_path.read_text())
        url=f'https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/summary?event={gid}'
        if meta.get('sha256')!=hashlib.sha256(blob).hexdigest() or meta.get('url')!=url or _identity(meta['game_id'])!=gid:
            raise ValueError('reference_cache_provenance_mismatch')
        return reconcile_turnover_reference(json.loads(blob),tables['ncaa_pbp'],original,schedule,
                                             {**meta,'cache_path':str(path)})
    except (OSError,ValueError,KeyError,TypeError) as exc:
        return deepcopy(original),[],[{'reason':str(exc)}]
