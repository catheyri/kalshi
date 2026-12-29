import unittest
from copy import deepcopy
from native_rebound_intervals import cross_source_rebound_intervals
from test_event_alignment import ncaa,espn

def sources(defensive=False):
    miss=ncaa(1,'00:49',player='First Shooter',result='missed');goal=ncaa(2,'00:40',player='Last Shooter')
    rebound=ncaa(3,'00:04',player='Rebounder',kind='Defensive Rebound',result=None,value=None)
    refs=[espn(1,'00:49',player='First Shooter',result='missed'),espn(3,'00:04',player='Rebounder',kind='Defensive Rebound'),espn(2,'00:40',player='Last Shooter')]
    if defensive:
        miss['event_team']='B';refs[0]['team_id']=2
    else:
        rebound.update(event_type='Offensive Rebound',event_description='Rebounder, rebound offensive')
        refs[1]['text']='Rebounder Offensive Rebound.'
        goal['event_description']='Last Shooter, 2pt layup 2ndchance; made'
    for seq,r in enumerate(refs,1):r['sequence_number']=seq
    return [miss,goal,rebound],refs


def foul_sources():
    rows,refs=sources(True)
    rows[1].update(event_team='B',event_type='Commits Foul',event_result=None,shot_value=None,
                   event_description='Last Shooter, foul personal shooting;2freethrow;')
    refs[2].update(team_id=2,type_text='PersonalFoul',text='Foul on Last Shooter.',score_value=0)
    drawn=ncaa(4,'00:40',player='Rebounder',kind='Draw Foul',result=None,value=None)
    drawn['event_description']='Rebounder, foulon'
    rows.append(drawn)
    return rows,refs


def turnover_sources():
    rows,refs=sources(True)
    rows[1].update(event_type='Turnover',event_result=None,shot_value=None,
                   event_description='Last Shooter, turnover badpass')
    refs[2].update(type_text='Turnover',text='Last Shooter Turnover.',score_value=0)
    return rows,refs

class NativeReboundIntervalTests(unittest.TestCase):
    def test_positive_long_displacement_preserves_every_raw_fact(self):
        rows,refs=sources();saved=deepcopy((rows,refs));out,repairs=cross_source_rebound_intervals(rows,refs)
        self.assertEqual((rows,refs),saved);self.assertEqual(out[2]['clock'],'00:04');self.assertEqual(out[2]['_canonical_clock'],'00:40')
        self.assertEqual(out[2]['_must_follow_ids'],[1]);self.assertEqual(out[1]['_must_follow_ids'],[3])
        self.assertEqual(repairs[0]['detail']['interval_remaining_seconds'],[40,49])
        for old,new in zip(rows,out):self.assertEqual(old,{k:v for k,v in new.items()if not k.startswith('_')})
    def test_defensive_rebound_requires_opposing_prior_miss(self):
        rows,refs=sources(True);self.assertEqual(len(cross_source_rebound_intervals(rows,refs)[1]),1)
        rows[0]['event_team']='A';refs[0]['team_id']=1;self.assertFalse(cross_source_rebound_intervals(rows,refs)[1])
    def test_duplicate_identity_or_native_sequence_is_ambiguous(self):
        for mode in ['ncaa','espn','sequence','missing_sequence']:
            rows,refs=sources()
            if mode=='ncaa':rows.append(deepcopy(rows[2]));rows[-1]['game_play_number']=4
            elif mode=='espn':refs.append(deepcopy(refs[1]));refs[-1]['id']=999
            elif mode=='sequence':refs[1]['sequence_number']=1
            else:refs[1].pop('sequence_number')
            self.assertFalse(cross_source_rebound_intervals(rows,refs)[1],mode)
    def test_derived_order_columns_cannot_replace_native_sequence(self):
        rows,refs=sources()
        for i,r in enumerate(refs):r.pop('sequence_number');r.update(order_index=i,order_source='corrected',game_play_number=i)
        self.assertFalse(cross_source_rebound_intervals(rows,refs)[1])
    def test_competing_reference_control_or_missing_sequence_blocks(self):
        for mode in ['foul','unknown','missing_sequence']:
            rows,refs=sources();extra=dict(refs[1]);extra.update(id=999,text='Foul on Other.',type_text='PersonalFoul',sequence_number=3)
            refs[2]['sequence_number']=4
            if mode=='unknown':extra.update(text='Unknown control event',type_text='UnknownControl')
            elif mode=='missing_sequence':extra.pop('sequence_number')
            refs.append(extra);self.assertFalse(cross_source_rebound_intervals(rows,refs)[1],mode)
    def test_conflicting_identity_clock_game_or_existing_correction_blocks(self):
        for mode in ['identity','clock','game','correction','direction','tag']:
            rows,refs=sources()
            if mode=='identity':refs[1]['text']='Other Offensive Rebound.'
            elif mode=='clock':refs[1]['clock_display_value']='00:05'
            elif mode=='game':refs[1]['game_id']=999
            elif mode=='correction':rows[2]['_canonical_clock']='00:41'
            elif mode=='direction':refs[0]['sequence_number']=5
            else:rows[1]['event_description']='Last Shooter, 2pt layup made'
            self.assertFalse(cross_source_rebound_intervals(rows,refs)[1],mode)
    def test_intervening_ncaa_phase_or_wide_anchor_span_blocks(self):
        rows,refs=sources();rows[1]['game_play_number']=4;extra=ncaa(2,'00:45',kind='Turnover',result=None,value=None);rows.append(extra)
        self.assertFalse(cross_source_rebound_intervals(rows,refs)[1])
        rows,refs=sources();rows[0]['clock']='01:10';refs[0]['clock_display_value']='01:10'
        self.assertFalse(cross_source_rebound_intervals(rows,refs)[1])
    def test_rebound_clock_already_inside_interval_is_unchanged(self):
        rows,refs=sources();rows[2]['clock']='00:45';refs[1]['clock_display_value']='00:45'
        out,repairs=cross_source_rebound_intervals(rows,refs);self.assertEqual(rows,out);self.assertFalse(repairs)
    def test_opposing_foul_with_unique_beneficiary_bounds_rebound(self):
        rows,refs=foul_sources();original=deepcopy(rows)
        out,repairs=cross_source_rebound_intervals(rows,refs)
        self.assertEqual(rows,original)
        self.assertEqual(out[2]['_canonical_clock'],'00:40')
        self.assertEqual(out[1]['_must_follow_ids'],[3])
        self.assertEqual(repairs[0]['detail']['right_anchor_kind'],'foul')
        self.assertEqual(repairs[0]['detail']['drawn_foul_event_ids'],[4])

    def test_foul_boundary_requires_unique_matching_beneficiary(self):
        for mode in ['missing','duplicate','opponent','different_clock','fouler_owns_rebound','special']:
            rows,refs=foul_sources()
            if mode=='missing':rows.pop()
            elif mode=='duplicate':rows.append(dict(rows[-1],game_play_number=5))
            elif mode=='opponent':rows[-1]['event_team']='B'
            elif mode=='different_clock':rows[-1]['clock']='00:39'
            elif mode=='fouler_owns_rebound':rows[1]['event_team']='A';refs[2]['team_id']=1
            else:rows[1]['event_description']='Last Shooter, foul personal flagrant1;2freethrow;'
            self.assertFalse(cross_source_rebound_intervals(rows,refs)[1],mode)

    def test_live_turnover_bounds_same_team_rebound(self):
        rows,refs=turnover_sources();out,repairs=cross_source_rebound_intervals(rows,refs)
        self.assertEqual(out[2]['_canonical_clock'],'00:40')
        self.assertEqual(out[1]['_must_follow_ids'],[3])
        self.assertEqual(repairs[0]['detail']['right_anchor_kind'],'to')

    def test_turnover_boundary_cannot_supply_unproved_administration_or_transfer(self):
        for description in ['offensive','laneviolation','technical','deadball']:
            rows,refs=turnover_sources();rows[1]['event_description']='Last Shooter, turnover '+description
            self.assertFalse(cross_source_rebound_intervals(rows,refs)[1],description)
        rows,refs=turnover_sources();rows[1]['event_team']='B';refs[2]['team_id']=2
        self.assertFalse(cross_source_rebound_intervals(rows,refs)[1])

    def test_actual_free_throw_between_miss_and_foul_blocks_interval(self):
        rows,refs=foul_sources();rows[1]['game_play_number']=5;rows[-1]['game_play_number']=6
        extra=ncaa(2,'00:41',kind='Free Throw',value=1)
        extra['event_description']='Other Shooter, freethrow 1of1 made'
        rows.append(extra)
        self.assertFalse(cross_source_rebound_intervals(rows,refs)[1])

    def test_horn_rebound_uses_positive_foul_boundary_without_moving_other_clocks(self):
        rows,refs=foul_sources()
        for row in [rows[0],rows[1],rows[-1]]:row['clock']='00:02'
        rows[2]['clock']='00:00'
        refs[0]['clock_display_value']=refs[2]['clock_display_value']='00:02'
        refs[1]['clock_display_value']='00:00'
        out,repairs=cross_source_rebound_intervals(rows,refs)
        self.assertEqual(out[2]['_canonical_clock'],'00:02')
        self.assertEqual(repairs[0]['detail']['interval_remaining_seconds'],[2,2])
        self.assertEqual([r['clock']for r in out],[r['clock']for r in rows])
        self.assertFalse(any('_canonical_clock'in out[i]for i in [0,1,3]))
if __name__=='__main__':unittest.main()
