import unittest
from copy import deepcopy

from isolated_ft import mark_isolated_made_ft_counts
from ordering import prepare
from reconstruct import normalize,reconstruct
from test_reconstruct import event,game


def base():
    return [event('Layup','B',clock='19:10',result='made',value=2,text='Opponent, 2pt layup made'),
            event('Draw Foul','A',text='Shooter, foulon'),
            event('Commits Foul','B',text='Defender, foul personal shooting;2freethrow;'),
            event('Free Throw','A',result='made',value=1,text='Shooter, freethrow 1of2 made'),
            event('Layup','B',clock='18:50',result='made',value=2,text='Opponent, 2pt layup made')]


def inspect(raw):
    issues=[];repairs=[]
    def issue(code,ids=None,detail=None):issues.append({'code':code,'event_ids':ids or [],'detail':detail})
    def repair(code,events,detail):repairs.append({'code':code,'event_ids':[e['id'] for e in events],'detail':detail})
    events=normalize(game(raw),issue)
    actions=prepare(events,issue,repair)
    mark_isolated_made_ft_counts(actions,events,repair)
    return actions,events,issues,[r for r in repairs if r['code']=='isolated_made_ft_count_evidence']


class IsolatedMadeFTTests(unittest.TestCase):
    def test_count_evidence_preserves_original_issue_attempts_and_source(self):
        raw=base();before=deepcopy(raw)
        actions,events,issues,proofs=inspect(raw)
        self.assertEqual(raw,before)
        self.assertEqual(len(proofs),1)
        proof=proofs[0]
        self.assertEqual(proof['detail']['candidate_ft_ids'],[4])
        self.assertEqual(proof['detail']['ordinary_foul_id'],3)
        self.assertEqual(proof['detail']['drawn_foul_id'],2)
        self.assertEqual(proof['detail']['prior_owner_proof']['states'],[[0,-1]])
        self.assertEqual(proof['detail']['next_offense_ids'],[5])
        self.assertTrue({1,2,3,4,5}<=set(proof['event_ids']))
        self.assertTrue(proof['detail']['requires_full_graph'])
        self.assertTrue(proof['detail']['requires_external_all_core'])
        self.assertIn('incomplete_ft_trip',[i['code'] for i in issues])
        shot=next(e for e in events if e['kind']=='ft')
        self.assertEqual((shot['attempt'],shot['attempts'],shot['points']),(1,2,1))
        action=next(a for a in actions if a['kind']=='ft_trip')
        self.assertTrue(action['isolated_made_ft_requires_reference'])
        self.assertTrue(action['uncertain_control_start'])
        result=reconstruct(game(raw))
        self.assertFalse(result['boundary_eligible'])
        self.assertIn('incomplete_ft_trip',[i['code'] for i in result['issues']])

    def test_unknown_or_pending_prior_control_is_not_enough(self):
        unknown=base()[1:]
        pending=base();pending[0]=event('Layup','A',clock='19:10',result='missed',value=2,text='Shooter, 2pt layup missed')
        for raw in [unknown,pending]:
            with self.subTest(first=raw[0]['event_type']):self.assertFalse(inspect(raw)[3])

    def test_potential_and_one_is_not_double_counted(self):
        raw=base();raw[0]=event('Layup','A',clock='19:01',result='made',value=2,text='Shooter, 2pt layup made')
        self.assertFalse(inspect(raw)[3])

    def test_later_basket_after_observed_opponent_offense_is_not_an_and_one(self):
        raw=base()+[event('Layup','A',clock='18:49',result='made',value=2,text='Shooter, 2pt layup made')]
        self.assertEqual(len(inspect(raw)[3]),1)

    def test_next_observed_offense_must_be_opponent(self):
        raw=base();raw[-1]['event_team']='A'
        self.assertFalse(inspect(raw)[3])

    def test_replacement_shooter_final_attempt_is_not_ignored(self):
        raw=base();raw.insert(4,event('Free Throw','A',result='made',value=1,text='Replacement, freethrow 2of2 made'))
        self.assertFalse(inspect(raw)[3])

    def test_complementary_attempt_elsewhere_in_period_blocks_qualification(self):
        raw=base()+[event('Free Throw','A',clock='18:20',result='made',value=1,text='Shooter, freethrow 2of2 made')]
        self.assertFalse(inspect(raw)[3])

    def test_competing_award_or_intervening_foul_blocks_qualification(self):
        for foul in [event('Commits Foul','B',text='Other, foul personal 2freethrow;'),
                     event('Commits Foul','B',clock='18:55',text='Other, foul personal')]:
            self.assertFalse(inspect(base()+[foul])[3])

    def test_another_incomplete_trip_blocks_qualification(self):
        raw=base()+[event('Free Throw','B',clock='18:20',result='made',value=1,text='Other, freethrow 1of2 made')]
        self.assertFalse(inspect(raw)[3])

    def test_missing_or_wrong_drawn_shooter_blocks_qualification(self):
        for text in ['SomeoneElse, foulon','']:
            raw=base()
            if text:raw[1]['event_description']=text
            else:raw.pop(1)
            self.assertFalse(inspect(raw)[3])


if __name__=='__main__':unittest.main()
