import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from reference_adapter import reconcile_turnover_reference,cached_turnover_reference


def fixture(inclusive=False,archived=2):
    date='2025-01-01T03:00Z';gid=123
    keys=['points','fieldGoalsMade-fieldGoalsAttempted','threePointFieldGoalsMade-threePointFieldGoalsAttempted',
          'freeThrowsMade-freeThrowsAttempted','turnovers']
    core={'field_goals_made':1,'field_goals_attempted':1,'three_point_field_goals_made':0,
          'three_point_field_goals_attempted':0,'free_throws_made':1,'free_throws_attempted':1,'team_score':3}
    boxes=[{'team_id':1,'total_turnovers':archived,**core},{'team_id':2,'total_turnovers':0,**core}]
    schedule={'game_id':gid,'date':date,'home_id':1,'away_id':2,'home_score':3,'away_score':3,
              'status_period':2,'status_type_completed':True}
    summary={'header':{'id':str(gid),'league':{'id':'41'},'competitions':[{'id':str(gid),'date':date,
        'status':{'type':{'completed':True}},'competitors':[
            {'id':'1','homeAway':'home','score':'3','linescores':[{},{}]},
            {'id':'2','homeAway':'away','score':'3','linescores':[{},{}]}]}]},'boxscore':{'teams':[],'players':[]}}
    for team in [1,2]:
        total=(3 if inclusive else 2) if team==1 else 0
        values=['3','1-1','0-0','1-1',str(total)]
        stats=[{'name':k,'displayValue':v} for k,v in zip(keys[1:4],values[1:4])]
        stats.extend({'name':k,'displayValue':str(v)} for k,v in
                     [('turnovers',total),('totalTurnovers',total),('teamTurnovers',int(team==1))])
        summary['boxscore']['teams'].append({'team':{'id':str(team)},'statistics':stats})
        summary['boxscore']['players'].append({'team':{'id':str(team)},'statistics':[{'keys':list(keys),
            'totals':values,'athletes':[{'athlete':{'id':str(team*10),'displayName':f'Player{team}'},
                'didNotPlay':False,'stats':['3','1-1','0-0','1-1',str(2 if team==1 else 0)]}]}]})
    rows=[]
    def event(team,kind,result,text):
        rows.append({'espn_game_id':gid,'home':'A','away':'B','home_espn_team_id':1,'away_espn_team_id':2,
            'event_team':team,'event_type':kind,'event_result':result,'event_description':text,
            'game_play_number':len(rows)+1})
    for team in ['A','B']:
        event(team,'Layup','made','Player, layup made')
        event(team,'Free Throw','made','Player, freethrow 1of1 made')
    event('A','Turnover',None,'Player1, turnover badpass')
    event('A','Turnover',None,'Player1, turnover lostball')
    event('A','Turnover',None,'Team, turnover shotclock team;')
    return summary,rows,boxes,schedule


def rebound_fixture():
    summary,rows,boxes,schedule=fixture(inclusive=True,archived=3)
    extra=['offensiveRebounds','defensiveRebounds','steals']
    for i in [0,1]:
        stats=summary['boxscore']['players'][i]['statistics'][0]
        stats['keys']+=extra
        individual=['2','1','1'] if i==0 else ['0','0','0']
        totals=['3','2','1'] if i==0 else ['0','0','0']
        stats['totals']+=totals;stats['athletes'][0]['stats']+=individual
        summary['boxscore']['teams'][i]['statistics'] += [{'name':k,'displayValue':v} for k,v in zip(extra,totals)]
        boxes[i].update(offensive_rebounds=2 if i==0 else 0,defensive_rebounds=1 if i==0 else 0,steals=0)
    for kind,player in [('Offensive Rebound','Player1'),('Offensive Rebound','Player1'),
                        ('Offensive Rebound','Team'),('Defensive Rebound','Player1'),
                        ('Defensive Rebound','Team'),('Steal','Player1')]:
        rows.append({**rows[0],'event_type':kind,'event_result':None,'event_description':f'{player}, {kind}',
                     'game_play_number':len(rows)+1})
    return summary,rows,boxes,schedule


class ReferenceAdapterTests(unittest.TestCase):
    def test_live_rebounds_and_steals_refresh_only_with_all_component_proofs(self):
        args=rebound_fixture();new,certs,diag=reconcile_turnover_reference(*args)
        self.assertEqual((new[0]['offensive_rebounds'],new[0]['defensive_rebounds'],new[0]['steals']),(3,2,1))
        self.assertEqual({c['field'] for c in certs},{'offensive_rebounds','defensive_rebounds','steals'})
        self.assertEqual({c['field']:c['actual_team_credits'] for c in certs},
                         {'offensive_rebounds':1,'defensive_rebounds':1,'steals':0})
        self.assertEqual(args[2][0]['offensive_rebounds'],2);self.assertFalse(diag)

    def test_matching_rebound_total_does_not_hide_wrong_individual_component(self):
        args=rebound_fixture();stats=args[0]['boxscore']['players'][0]['statistics'][0]
        stats['athletes'][0]['stats'][stats['keys'].index('offensiveRebounds')]='3'
        new,certs,diag=reconcile_turnover_reference(*args)
        self.assertEqual(new[0]['offensive_rebounds'],2)
        self.assertNotIn('offensive_rebounds',{c['field'] for c in certs})
        self.assertTrue(any(d.get('field')=='offensive_rebounds' for d in diag))

    def test_no_team_rebound_is_invented_to_fill_live_total(self):
        args=rebound_fixture()
        args[1][:]=[r for r in args[1] if not (r['event_type']=='Offensive Rebound' and r['event_description'].startswith('Team,'))]
        args[2][0]['offensive_rebounds']=1
        new,certs,diag=reconcile_turnover_reference(*args)
        self.assertEqual(new[0]['offensive_rebounds'],1)
        self.assertNotIn('offensive_rebounds',{c['field'] for c in certs});self.assertTrue(diag)

    def test_unattributed_team_steal_does_not_authorize_reference_refresh(self):
        args=rebound_fixture()
        next(r for r in args[1] if r['event_type']=='Steal')['event_description']='Team, steal'
        new,certs,_=reconcile_turnover_reference(*args)
        self.assertEqual(new[0]['steals'],0)
        self.assertNotIn('steals',{c['field'] for c in certs})

    def test_explicit_player_team_decomposition_preserves_source_conflict(self):
        summary,rows,boxes,schedule=fixture();before=copy.deepcopy((summary,rows,boxes))
        new,certs,diag=reconcile_turnover_reference(summary,rows,boxes,schedule,{'sha256':'evidence'})
        self.assertEqual(new[0]['total_turnovers'],3)
        self.assertEqual(certs[0]['method'],'espn_player_plus_explicit_team_turnovers')
        self.assertEqual(certs[0]['source_aggregate_fields']['totalTurnovers'],2)
        self.assertEqual(certs[0]['event_team_turnover_ids'],[7])
        self.assertEqual(certs[0]['source_provenance'],{'sha256':'evidence'})
        self.assertEqual(before,(summary,rows,boxes));self.assertFalse(diag)

    def test_inclusive_live_total_refreshes_archive_without_double_adding(self):
        new,certs,diag=reconcile_turnover_reference(*fixture(inclusive=True))
        self.assertEqual(new[0]['total_turnovers'],3)
        self.assertEqual(certs[0]['method'],'refreshed_espn_team_total')
        self.assertFalse(diag)

    def test_already_matching_reference_is_never_incremented(self):
        for inclusive in [True,False]:
            args=fixture(inclusive=inclusive,archived=3)
            new,certs,_=reconcile_turnover_reference(*args)
            self.assertEqual(new,args[2]);self.assertFalse(certs)

    def test_missing_or_zero_explicit_team_component_cannot_be_inferred(self):
        for missing in [False,True]:
            args=fixture();stats=args[0]['boxscore']['teams'][0]['statistics']
            if missing:stats[:]=[s for s in stats if s['name']!='teamTurnovers']
            else:next(s for s in stats if s['name']=='teamTurnovers')['displayValue']='0'
            new,certs,diag=reconcile_turnover_reference(*args)
            self.assertEqual(new,args[2]);self.assertFalse(certs);self.assertTrue(diag)

    def test_raw_team_component_and_individual_sum_must_both_reconcile(self):
        args=fixture();args[1][-1]['event_description']='Player1, turnover offensive'
        new,certs,diag=reconcile_turnover_reference(*args)
        self.assertFalse(certs);self.assertEqual(new,args[2])
        self.assertEqual(diag[0]['reason'],'explicit_team_turnovers_disagree')

    def test_shooting_disagreement_on_either_team_blocks_reference_override(self):
        for team in [0,1]:
            args=fixture();args[0]['boxscore']['players'][team]['statistics'][0]['athletes'][0]['stats'][1]='1-2'
            new,certs,diag=reconcile_turnover_reference(*args)
            self.assertFalse(certs);self.assertEqual(new,args[2]);self.assertTrue(diag)

    def test_wrong_game_date_team_or_sport_fails_closed(self):
        for kind in ['game','date','team','sport']:
            args=fixture();header=args[0]['header']
            if kind=='game':header['id']='999'
            if kind=='date':header['competitions'][0]['date']='2025-01-02T03:00Z'
            if kind=='team':header['competitions'][0]['competitors'][0]['id']='999'
            if kind=='sport':header['league']['id']='46'
            new,certs,diag=reconcile_turnover_reference(*args)
            self.assertEqual(new,args[2]);self.assertFalse(certs);self.assertTrue(diag)

    def test_inconsistent_live_aggregate_or_duplicate_player_blocks_override(self):
        for kind in ['aggregate','duplicate','missing']:
            args=fixture();block=args[0]['boxscore']['players'][0]['statistics'][0]
            if kind=='aggregate':block['totals'][-1]='3'
            if kind=='duplicate':block['athletes'].append(copy.deepcopy(block['athletes'][0]))
            if kind=='missing':block['athletes'][0]['stats']=[]
            new,certs,diag=reconcile_turnover_reference(*args)
            self.assertEqual(new,args[2]);self.assertFalse(certs);self.assertTrue(diag)

    def test_content_verified_cache_and_absent_cache_do_not_fetch(self):
        summary,rows,boxes,schedule=fixture();tables={'ncaa_pbp':rows,'espn_team_box':boxes,'espn_schedule':[schedule]}
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(cached_turnover_reference(tables,directory),(boxes,[],[]))
            blob=json.dumps(summary).encode();path=Path(directory)/'123.json';path.write_bytes(blob)
            meta={'game_id':'123','url':'https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/summary?event=123',
                  'sha256':hashlib.sha256(blob).hexdigest()}
            (Path(directory)/'123.meta.json').write_text(json.dumps(meta))
            new,certs,_=cached_turnover_reference(tables,directory)
            self.assertEqual(new[0]['total_turnovers'],3);self.assertTrue(certs)
            path.write_bytes(blob+b' ')
            new,certs,diag=cached_turnover_reference(tables,directory)
            self.assertEqual(new,boxes);self.assertFalse(certs);self.assertTrue(diag)

    def test_legacy_schedule_fixture_without_game_id_has_no_cached_reference(self):
        _,rows,boxes,schedule=fixture();schedule.pop('game_id')
        self.assertEqual(cached_turnover_reference({'ncaa_pbp':rows,'espn_team_box':boxes,
            'espn_schedule':[schedule]}),(boxes,[],[]))


if __name__=='__main__':unittest.main()
