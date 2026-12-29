import unittest
from copy import deepcopy

from ordinary_ft_phase_order import constrain_ordinary_ft_phases
from ordering import prepare, solve
from reconstruct import normalize
from test_event_alignment import ncaa, espn


def sources(two_awards=False):
    rows=[]; refs=[]
    def award(clock,team,shooter,fouler):
        other='B' if team=='A' else 'A'
        rid=len(rows)+1; sid=len(refs)+1
        foul=ncaa(rid,clock,player=fouler)
        foul.update(event_team=other,event_type='Commits Foul',event_result=None,shot_value=None,
                    event_description=f'{fouler}, foul personal 2freethrow;')
        draw=ncaa(rid+1,clock,player=shooter)
        draw.update(event_team=team,event_type='Draw Foul',event_result=None,shot_value=None,
                    event_description=f'{shooter}, foulon')
        rows.extend([foul,draw])
        ref=espn(sid,clock,player=fouler)
        ref.update(team_id=1 if other=='A' else 2,type_text='PersonalFoul',text=f'Foul on {fouler}.',score_value=0)
        refs.append(ref)
        for n in (1,2):
            row=ncaa(len(rows)+1,clock,player=shooter)
            row.update(event_team=team,event_type='Free Throw',shot_value=1,event_description=f'{shooter}, freethrow {n}of2 made')
            rows.append(row)
            ref=espn(len(refs)+1,clock,player=shooter)
            ref.update(team_id=1 if team=='A' else 2,type_text='MadeFreeThrow',text=f'{shooter} makes free throw {n} of 2',score_value=1)
            refs.append(ref)
    award('00:04','A','First Shooter','First Fouler')
    if two_awards:award('00:03','B','Second Shooter','Second Fouler')
    team='A' if two_awards else 'B'
    row=ncaa(len(rows)+1,'00:01',player='Last Shooter',result='missed');row['event_team']=team;rows.append(row)
    ref=espn(len(refs)+1,'00:01',player='Last Shooter',result='missed');ref['team_id']=1 if team=='A'else 2;refs.append(ref)
    rebound=ncaa(len(rows)+1,'00:00',player='Last Rebounder')
    rebound.update(event_team=team,event_type='Offensive Rebound',event_result=None,shot_value=None,event_description='Last Rebounder, rebound offensive');rows.append(rebound)
    for n,r in enumerate(refs,1):r['sequence_number']=n
    return rows,refs


def prepared(rows):
    events=normalize(rows,lambda *args,**kwargs:None)
    return prepare(events,lambda *args,**kwargs:None,lambda *args:None)


def apply(rows,refs,actions=None):
    logs=[];actions=prepared(rows)if actions is None else actions
    out=constrain_ordinary_ft_phases(actions,rows,refs,lambda *args:logs.append(args))
    return out,logs


class OrdinaryFTPhaseTests(unittest.TestCase):
    def test_positive_phase_preserves_inputs_and_raw_statistics(self):
        rows,refs=sources();actions=prepared(rows);before=deepcopy((rows,refs,actions))
        out,logs=apply(rows,refs,actions)
        self.assertEqual((rows,refs,actions),before)
        shot=next(a for a in out if a['kind']=='fg')
        self.assertIn(3,shot['must_follow_ids'])
        self.assertEqual([[e['id'] for e in a['events']]for a in out],[[e['id']for e in a['events']]for a in actions])
        self.assertEqual(sum(e['points']for a in out for e in a['events']),2)
        self.assertTrue(logs);self.assertTrue(logs[-1][2]['evidence']['reference_event_ids'])

    def test_complete_graph_horn_ambiguity_resolves_by_observed_phases(self):
        rows,refs=sources(two_awards=True);actions=prepared(rows)
        constrained,logs=apply(rows,refs,actions)
        for aa in (actions,constrained):
            for a in aa:a['time']=1200
        issues=[]
        old=solve(actions,['A','B'],[1],lambda code,*args,**kw:issues.append(code),lambda *a:None)
        self.assertIsNone(old);self.assertIn('ambiguous_possession_count',issues)
        new=solve(constrained,['A','B'],[1],lambda *a,**kw:None,lambda *a:None)
        self.assertIsNotNone(new);self.assertEqual(new['period_counts'],[(2,1)])

    def test_earlier_field_goal_stays_before_later_award(self):
        rows,refs=sources();goal=rows[-2];goal['clock']='00:06';goal['game_play_number']=0
        ref=refs[-1];ref['clock_display_value']='00:06';ref['sequence_number']=0
        out,logs=apply(rows,refs)
        foul=next(a for a in out if a['kind']=='foul')
        self.assertIn(0,foul['must_follow_ids']);self.assertTrue(logs)

    def test_same_displayed_clock_supplies_no_order(self):
        rows,refs=sources();rows[-2]['clock']='00:04';refs[-1]['clock_display_value']='00:04'
        self.assertFalse(apply(rows,refs)[1])

    def test_source_clock_or_sequence_conflict_blocks(self):
        for field,value in [('clock_display_value','00:02'),('sequence_number',0),('text','Different Shooter missed Layup.'),('team_id',1)]:
            rows,refs=sources();refs[-1][field]=value
            self.assertFalse(apply(rows,refs)[1],field)
        rows,refs=sources();rows[-2]['game_play_number']=0
        self.assertFalse(apply(rows,refs)[1])

    def test_incomplete_duplicate_or_mixed_shooter_attempts_block(self):
        for change in ('missing','duplicate','shooter','result','total'):
            rows,refs=sources()
            if change=='missing':rows.pop(3)
            elif change=='duplicate':rows[3]['event_description']='First Shooter, freethrow 1of2 made'
            elif change=='shooter':rows[3]['event_description']='Different Shooter, freethrow 2of2 made'
            elif change=='result':refs[2].update(text='First Shooter misses free throw 2 of 2',score_value=0)
            else:refs[2]['text']='First Shooter makes free throw 2 of 3'
            self.assertFalse(apply(rows,refs)[1],change)

    def test_foul_drawn_and_ordinary_classification_are_required(self):
        for change in ('drawn','extra_foul','special','no_award'):
            rows,refs=sources()
            if change=='drawn':rows[1]['event_description']='Different Player, foulon'
            elif change=='extra_foul':rows.append({**rows[0],'game_play_number':99})
            elif change=='special':rows[0]['event_description']='First Fouler, foul technical classa;2freethrow;'
            else:rows[0]['event_description']='First Fouler, foul personal'
            self.assertFalse(apply(rows,refs)[1],change)
        rows,refs=sources();aa=prepared(rows)
        next(a for a in aa if a['kind']=='ft_trip')['kind']='technical_ft'
        self.assertFalse(apply(rows,refs,aa)[1])

    def test_missing_duplicate_reference_or_cross_game_data_blocks(self):
        for change in ('missing','duplicate','game'):
            rows,refs=sources()
            if change=='missing':refs.pop(2)
            elif change=='duplicate':refs.append(dict(refs[2]))
            else:refs[2]['game_id']=987
            self.assertFalse(apply(rows,refs)[1],change)

    def test_positive_external_clock_repair_and_large_gap_are_not_overruled(self):
        rows,refs=sources();rows[2]['_canonical_clock']='00:02'
        self.assertFalse(apply(rows,refs)[1])
        rows,refs=sources();rows[-2]['clock']='00:20';rows[-2]['game_play_number']=0
        refs[-1]['clock_display_value']='00:20';refs[-1]['sequence_number']=0
        self.assertFalse(apply(rows,refs)[1])


if __name__=='__main__':unittest.main()
