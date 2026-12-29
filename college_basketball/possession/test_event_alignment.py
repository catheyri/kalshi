import unittest
from copy import deepcopy
from event_alignment import cross_source_event_clocks, cross_source_scoring_foul_phases


def phase_sources():
    rows=[ncaa(1,player='Scorer'),ncaa(2,player='Fouler'),ncaa(3,player='Shooter'),ncaa(4,player='Shooter'),ncaa(5,player='Shooter')]
    rows[1].update(event_type='Commits Foul',event_result=None,shot_value=None,event_description='Fouler, foul personal 2freethrow;')
    rows[2].update(event_type='Draw Foul',event_team='B',event_result=None,shot_value=None,event_description='Shooter, foulon')
    for n,row in enumerate(rows[3:],1):row.update(event_type='Free Throw',event_team='B',shot_value=1,event_description=f'Shooter, freethrow {n}of2 made')
    refs=[espn(1,player='Scorer'),espn(2,player='Fouler'),espn(3,player='Shooter'),espn(4,player='Shooter')]
    refs[1].update(type_text='PersonalFoul',text='Foul on Fouler.',score_value=0)
    for ref in refs[2:]:ref.update(type_text='MadeFreeThrow',team_id=2,text='Shooter made Free Throw.',score_value=1)
    for n,ref in enumerate(refs,1):ref['sequence_number']=str(n)
    return rows,refs


class ScoringFoulPhaseTests(unittest.TestCase):
    def test_independent_phase_agreement_adds_only_dependency(self):
        rows,refs=phase_sources();before=deepcopy(rows)
        out,repairs=cross_source_scoring_foul_phases(rows,refs)
        self.assertEqual(rows,before)
        self.assertEqual(out[1]['_must_follow_ids'],[1])
        self.assertEqual(len(repairs),1)
        self.assertEqual(out[3:],rows[3:])

    def test_reference_order_conflict_does_not_constrain(self):
        rows,refs=phase_sources();refs[0]['sequence_number']='9'
        self.assertFalse(cross_source_scoring_foul_phases(rows,refs)[1])

    def test_reversed_ncaa_ft_entry_is_resolved_by_explicit_reference_phase(self):
        rows,refs=phase_sources();rows[1]['game_play_number']=4;rows[3]['game_play_number']=2
        out,repairs=cross_source_scoring_foul_phases(rows,refs)
        self.assertEqual(len(repairs),1)
        self.assertEqual(out[1]['_must_follow_ids'],[1])

    def test_explicit_reference_ft_number_contradiction_blocks(self):
        for texts in [('Shooter made free throw 1 of 3','Shooter made free throw 2 of 3'),
                      ('Shooter made free throw 1 of 2','Shooter made free throw 1 of 2')]:
            rows,refs=phase_sources()
            for ref,text in zip(refs[2:],texts):ref['text']=text
            self.assertFalse(cross_source_scoring_foul_phases(rows,refs)[1])

    def test_explicit_reference_ft_attempt_results_must_match(self):
        rows,refs=phase_sources()
        rows[3].update(event_result='missed',event_description='Shooter, freethrow 1of2 missed')
        refs[2]['text']='Shooter made free throw 1 of 2'
        refs[3].update(text='Shooter missed free throw 2 of 2',score_value=0)
        self.assertFalse(cross_source_scoring_foul_phases(rows,refs)[1])

    def test_missing_or_duplicate_reference_ft_blocks(self):
        rows,refs=phase_sources()
        self.assertFalse(cross_source_scoring_foul_phases(rows,refs[:-1])[1])
        self.assertFalse(cross_source_scoring_foul_phases(rows,refs+[dict(refs[-1])])[1])

    def test_repeated_ncaa_ft_award_at_one_clock_stays_ambiguous(self):
        rows,refs=phase_sources();rows+=deepcopy(rows[-2:])
        self.assertFalse(cross_source_scoring_foul_phases(rows,refs)[1])

    def test_result_player_team_and_clock_conflicts_block(self):
        for change in [{'text':'Other made Free Throw.'},{'team_id':1},{'text':'Shooter missed Free Throw.','score_value':0},{'clock_display_value':'18:59'}]:
            rows,refs=phase_sources();refs[-1].update(change)
            self.assertFalse(cross_source_scoring_foul_phases(rows,refs)[1])

    def test_special_foul_and_missing_drawn_player_block(self):
        rows,refs=phase_sources();rows[1]['event_description']='Fouler, foul personal flagrant1;2freethrow;'
        self.assertFalse(cross_source_scoring_foul_phases(rows,refs)[1])
        rows,refs=phase_sources();rows.pop(2)
        self.assertFalse(cross_source_scoring_foul_phases(rows,refs)[1])


def ncaa(number=1, clock='19:00', player='Alice Player', kind='Layup', result='made', value=2, period=1):
    desc = f'{player}, {value}pt layup {result}' if kind=='Layup' else f'{player}, rebound defensive' if kind=='Defensive Rebound' else f'{player}, turnover badpass'
    return dict(game_play_number=number,clock=clock,period=period,event_team='A',home='A',away='B',home_espn_team_id='1',away_espn_team_id='2',event_type=kind,event_result=result,shot_value=value,event_description=desc,espn_game_id='123')


def espn(number=1, clock='19:00', player='Alice Player', kind='Layup', result='made', value=2, period=1):
    text = f'{player} {result} Layup.' if kind=='Layup' else f'{player} Defensive Rebound.' if kind=='Defensive Rebound' else f'{player} Turnover.'
    return dict(game_play_number=number,id=1000+number,clock_display_value=clock,period_number=period,team_id=1,text=text,score_value=value if result=='made' and kind=='Layup' else 0,game_id=123)


class AlignmentTests(unittest.TestCase):
    def test_exact_numbered_ft_match_preserves_all_raw_fields(self):
        row=ncaa();row.update(event_type='Free Throw',shot_value=1,event_description='Alice Player, freethrow 2of2 made')
        ref=espn(clock='18:58');ref.update(text='Alice Player makes free throw 2 of 2',score_value=1,type_text='MadeFreeThrow')
        original=deepcopy(row);out,repairs=cross_source_event_clocks([row],[ref])
        self.assertEqual(row,original);self.assertEqual(out[0]['_canonical_clock'],'18:58')
        self.assertEqual(out[0]['event_description'],original['event_description'])
        self.assertEqual(repairs[0]['detail']['identity'][3:],("ft","2of2","made",1))

    def test_ft_missing_or_conflicting_explicit_number_stays_unmatched(self):
        row=ncaa();row.update(event_type='Free Throw',shot_value=1,event_description='Alice Player, freethrow 2of2 made')
        for text in ['Alice Player made Free Throw.','Alice Player makes free throw 1 of 2','Alice Player misses free throw 2 of 2']:
            ref=espn(clock='18:58');ref.update(text=text,score_value=1,type_text='MadeFreeThrow')
            self.assertFalse(cross_source_event_clocks([row],[ref])[1])

    def test_repeated_numbered_ft_does_not_use_attempt_ordinal_as_trip_identity(self):
        rows=[];refs=[]
        for i,clock in enumerate(['19:00','18:00'],1):
            row=ncaa(i,clock);row.update(event_type='Free Throw',shot_value=1,event_description='Alice Player, freethrow 1of2 made');rows.append(row)
            ref=espn(i,'19:01' if i==1 else '18:01');ref.update(text='Alice Player makes free throw 1 of 2',score_value=1);refs.append(ref)
        self.assertFalse(cross_source_event_clocks(rows,refs)[1])

    def test_ordinary_foul_clock_match_does_not_reclassify_foul(self):
        row=ncaa();row.update(event_type='Commits Foul',event_description='Alice Player, foul personal shooting;2freethrow;')
        ref=espn(clock='18:58');ref.update(text='Foul on Alice Player.',type_text='PersonalFoul',score_value=0)
        out,repairs=cross_source_event_clocks([row],[ref]);self.assertEqual(out[0]['_canonical_clock'],'18:58')
        self.assertEqual(out[0]['event_description'],row['event_description'])
        self.assertEqual(repairs[0]['detail']['identity'][3],'foul')
        for desc in ['Alice Player, foul technical classa;2freethrow;','Alice Player, foul personal flagrant1;2freethrow;','Alice Player, foul offensive']:
            self.assertFalse(cross_source_event_clocks([{**row,'event_description':desc}],[ref])[1])

    def test_present_tense_raw_field_goal_description_matches(self):
        ref=espn(clock='18:58');ref['text']='Alice Player makes Layup.'
        self.assertEqual(cross_source_event_clocks([ncaa()],[ref])[0][0]['_canonical_clock'],'18:58')

    def test_unique_identity_changes_only_canonical_annotation(self):
        rows=[ncaa(clock='18:58')]; before=deepcopy(rows)
        out, repairs=cross_source_event_clocks(rows,[espn(clock='19:00')])
        self.assertEqual(rows,before)
        self.assertEqual(out[0]['clock'],'18:58')
        self.assertEqual(out[0]['_canonical_clock'],'19:00')
        self.assertEqual(repairs[0]['detail']['espn_play_id'],1001)
        self.assertIn('Candidate only',repairs[0]['detail']['acceptance_requirement'])

    def test_equal_clock_formats_do_not_produce_repair(self):
        self.assertFalse(cross_source_event_clocks([ncaa(clock='09:00')],[espn(clock='9:00')])[1])

    def test_repeated_identical_actions_are_not_joined_by_ordinal(self):
        a=[ncaa(1,'19:00'),ncaa(2,'18:00')]
        b=[espn(1,'19:01'),espn(2,'18:01')]
        self.assertFalse(cross_source_event_clocks(a,b)[1])

    def test_unique_anchors_disambiguate_repeated_player_actions(self):
        a=[ncaa(1,'19:50','Start'),ncaa(2,'19:00'),ncaa(3,'18:50','Middle'),ncaa(4,'18:00'),ncaa(5,'17:50','End')]
        b=[espn(1,'19:50','Start'),espn(2,'19:02'),espn(3,'18:50','Middle'),espn(4,'18:03'),espn(5,'17:50','End')]
        out,repairs=cross_source_event_clocks(a,b)
        self.assertEqual(len(repairs),2)
        self.assertEqual(out[1]['_canonical_clock'],'19:02')
        self.assertEqual(out[3]['_canonical_clock'],'18:03')
        self.assertTrue(all(r['detail']['match']=='unique_identity_between_matched_source_anchors' for r in repairs))

    def test_team_period_player_result_value_conflicts_do_not_match(self):
        for change in [{'team_id':2},{'period_number':2},{'text':'Other Player made Layup.'},{'text':'Alice Player missed Layup.','score_value':0},{'score_value':3}]:
            ref=espn(clock='18:58');ref.update(change)
            self.assertFalse(cross_source_event_clocks([ncaa()],[ref])[1])

    def test_raw_text_value_conflict_requires_separate_review(self):
        row=ncaa();row['event_description']='Alice Player, 3pt layup made'
        self.assertFalse(cross_source_event_clocks([row],[espn(clock='18:58')])[1])

    def test_unmatched_source_counts_block_anchored_guess(self):
        a=[ncaa(1,'19:50','Start'),ncaa(2,'19:00'),ncaa(3,'18:50','Middle'),ncaa(4,'18:00')]
        b=[espn(1,'19:50','Start'),espn(2,'19:02'),espn(3,'18:50','Middle')]
        self.assertFalse(cross_source_event_clocks(a,b)[1])

    def test_invalid_clocks_and_different_games_are_not_candidates(self):
        for ref in [espn(clock='25:00'),{**espn(clock='18:58'),'game_id':456}]:
            self.assertFalse(cross_source_event_clocks([ncaa()],[ref])[1])

    def test_paired_steal_clock_requires_its_own_exact_reference_match(self):
        row=ncaa(); row.update(event_type='Steal',event_description='Alice Player, steal')
        ref=espn(clock='18:55');ref.update(text='Alice Player Steal.',score_value=0)
        out,repairs=cross_source_event_clocks([row],[ref])
        self.assertEqual(out[0]['_canonical_clock'],'18:55')
        self.assertEqual(repairs[0]['detail']['identity'][3],'steal')
        ref['text']='Different Player Steal.'
        self.assertFalse(cross_source_event_clocks([row],[ref])[1])

    def test_rebound_and_turnover_names_match_without_using_possession_fields(self):
        rows=[ncaa(1,'19:00',kind='Defensive Rebound'),ncaa(2,'18:40',kind='Turnover')]
        refs=[espn(1,'19:01',kind='Defensive Rebound'),espn(2,'18:41',kind='Turnover')]
        expected=cross_source_event_clocks(rows,refs)
        for row in rows+refs:
            row.update(poss_num=999,poss_team='WRONG',offense_team_id=999,possession_number=-10)
        actual=cross_source_event_clocks(rows,refs)
        self.assertEqual(expected[1],actual[1])
        self.assertEqual(len(actual[1]),2)


if __name__=='__main__':
    unittest.main()
