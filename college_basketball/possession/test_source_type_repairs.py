import unittest
from copy import deepcopy
from source_type_repairs import corroborate_untyped_fouls


def source():
    return dict(espn_game_id=1, game_play_number=232, period=2, clock='20:00',
                event_type='ERROR CHECK THE EVENT', event_team='A',
                event_description='Cameron Crawford, foul', home='A', away='B',
                home_espn_team_id=10, away_espn_team_id=20)


def reference():
    return dict(game_id=1, id=159, period_number=2, clock_display_value='20:00',
                team_id=10, type_text='PersonalFoul', text='Foul on Cameron Crawford.')


class MissingFoulTypeTests(unittest.TestCase):
    def test_exact_personal_foul_corroborates_type_without_rewriting_description(self):
        rows, refs = [source()], [reference()]
        original = deepcopy((rows, refs))
        fixed, repairs = corroborate_untyped_fouls(rows, refs)
        self.assertEqual(fixed[0], {**rows[0], 'event_type': 'Commits Foul'})
        self.assertEqual(repairs[0]['event_ids'], [232])
        self.assertEqual(repairs[0]['detail']['reference_event_id'], 159)
        self.assertEqual((rows, refs), original)

    def test_wrong_identity_or_clock_does_not_supply_type(self):
        for field, value in [('game_id',2), ('period_number',1), ('clock_display_value','19:59'),
                             ('team_id',20), ('text','Foul on Another Player.')]:
            with self.subTest(field=field):
                ref={**reference(),field:value}
                fixed, repairs=corroborate_untyped_fouls([source()], [ref])
                self.assertEqual(fixed, [source()]);self.assertFalse(repairs)

    def test_duplicate_reference_or_source_is_not_arbitrarily_paired(self):
        for rows,refs in [([source()], [reference(),{**reference(),'id':160}]),
                          ([source(),{**source(),'game_play_number':233}], [reference()]),
                          ([source(),{**source(),'game_play_number':233,'event_type':'Commits Foul',
                                      'event_description':'Cameron Crawford, foul personal;'}], [reference()])]:
            fixed, repairs=corroborate_untyped_fouls(rows,refs)
            self.assertEqual(fixed, rows);self.assertFalse(repairs)

    def test_special_native_type_or_missing_type_is_not_assumed_personal(self):
        for kind in ['Technical Foul','Flagrant Foul','',None]:
            fixed, repairs=corroborate_untyped_fouls([source()],[{**reference(),'type_text':kind}])
            self.assertEqual(fixed,[source()]);self.assertFalse(repairs)

    def test_already_typed_or_special_description_is_not_reclassified(self):
        for changes in [{'event_type':'Commits Foul'}, {'event_description':'Cameron Crawford, foul technical'},
                        {'_canonical_clock':'19:59'}, {'home_espn_team_id':None}]:
            row={**source(),**changes};fixed, repairs=corroborate_untyped_fouls([row],[reference()])
            self.assertEqual(fixed,[row]);self.assertFalse(repairs)

    def test_separate_same_player_technical_stays_distinct(self):
        technical={**source(),'game_play_number':231,'event_type':'Commits Foul',
                   'event_description':'Cameron Crawford, foul technical classa;'}
        refs=[reference(),{**reference(),'id':160,'type_text':'Technical Foul',
                          'text':'Technical Foul on Cameron Crawford.'}]
        fixed, repairs=corroborate_untyped_fouls([technical,source()],refs)
        self.assertEqual(fixed[0],technical)
        self.assertEqual(fixed[1]['event_type'],'Commits Foul')
        self.assertEqual(len(repairs),1)


if __name__ == '__main__':
    unittest.main()
