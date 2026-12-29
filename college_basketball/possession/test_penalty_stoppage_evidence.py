import unittest
from copy import deepcopy

from test_penalties import classify
from test_reconstruct import event, game
from reconstruct import reconstruct


def shots(n, clock='19:00', player='Shooter', team='A'):
    return [event('Free Throw',team,clock=clock,result='made',value=1,
                  text=f'{player}, freethrow {i}of{n} made') for i in range(1,n+1)]


class PenaltyStoppageEvidenceTests(unittest.TestCase):
    def drifted_ordinary(self):
        return [event('Commits Foul','B',clock='19:03',text='Defender, foul personal shooting;2freethrow;'),
                event('Draw Foul',clock='19:03',text='Shooter, foulon'),
                shots(2)[0],event('Commits Foul','B',text='Team, foul coachTechnical classa;2freethrow;'),
                shots(2)[1]]+shots(2)

    def test_named_complete_award_with_three_second_administrative_drift(self):
        raw=self.drifted_ordinary();before=deepcopy(raw)
        trips,_,issues,repairs,_=classify(raw)
        self.assertFalse(issues)
        self.assertEqual(sorted(t['kind'] for t in trips),['ft_trip','technical_ft'])
        self.assertEqual(sum(len(t['events']) for t in trips),4)
        self.assertIn('ordinary_award_stoppage_clock_drift',repairs)
        self.assertEqual(raw,before)

    def test_drift_cannot_cross_live_play_or_guess_a_drawn_shooter(self):
        raw=self.drifted_ordinary();raw.insert(2,event('Turnover',clock='19:02'))
        self.assertIn('unresolved_penalty_assignment',classify(raw)[2])
        raw=self.drifted_ordinary();raw[1]['event_description']='Someone Else, foulon'
        self.assertIn('unresolved_penalty_assignment',classify(raw)[2])

    def retained_replacement(self):
        return [event('Commits Foul','B',clock='19:03',text='Defender, foul personal shooting;3freethrow;'),
                event('Draw Foul',clock='19:03',text='Shooter, foulon'),
                event('Draw Foul',text='Other, foulon'),
                event('Commits Foul','B',text='Flagrant, foul personal flagrant1;2freethrow;')]+shots(3)+shots(2)

    def test_distinct_complete_award_identifies_retained_replacement(self):
        raw=self.retained_replacement();before=deepcopy(raw)
        trips,_,issues,repairs,_=classify(raw)
        self.assertFalse(issues)
        self.assertEqual(sorted(t['kind'] for t in trips),['deadball_ft','retained_ft'])
        self.assertEqual(sum(len(t['events']) for t in trips),5)
        self.assertIn('retained_penalty_replacement_shooter',repairs)
        self.assertEqual(raw,before)

    def test_retained_replacement_does_not_absorb_missing_ordinary_attempts(self):
        raw=self.retained_replacement();raw.pop()
        self.assertIn('unresolved_penalty_assignment',classify(raw)[2])
        raw=self.retained_replacement();raw[1]['event_description']='Unobserved, foulon'
        self.assertIn('unresolved_penalty_assignment',classify(raw)[2])

    def test_two_second_ordinary_replacement_keeps_raw_shooters(self):
        raw=[event('Commits Foul','B',clock='19:02',text='First, foul technical classa;'),
             event('Commits Foul','B',clock='19:02',text='Defender, foul personal 2freethrow;'),
             event('Draw Foul',clock='19:02',text='Fouled, foulon'),
             event('Commits Foul','A',clock='19:02',text='Opposite, foul technical classa;')]+shots(2)
        trips,_,issues,repairs,events=classify(raw)
        self.assertFalse(issues)
        self.assertEqual(trips[0]['kind'],'ft_trip')
        self.assertIn('ordinary_penalty_shooter_identity_uncertain',repairs)
        self.assertEqual([e['player'] for e in events if e['kind']=='ft'],['shooter','shooter'])
        raw[4]['clock']=raw[5]['clock']='18:59'
        self.assertIn('unresolved_penalty_assignment',classify(raw)[2])

    def test_penalty_cluster_does_not_span_actual_travel_and_made_basket(self):
        rows=game([event('won Jumpball','B',clock='20:00'),
            event('Commits Foul',clock='19:00',text='Team, foul adminTechnical administrative;'),
            event('Turnover','B',clock='18:56',text='Ballhandler, turnover travel'),
            event('Layup',clock='18:55',result='made',value=2),
            event('Turnover','B',clock='18:54',text='Contact, turnover offensive'),
            event('Commits Foul','B',clock='18:54',text='Contact, foul technical contactdeadball;'),
            event('Commits Foul',clock='18:54',text='Opposite, foul technical contactdeadball;'),
            event('Turnover','B',clock='18:40',text='Ballhandler, turnover lostball')])
        r=reconstruct(rows)
        self.assertIn(r['ordering_status'],['unique','count_invariant'])
        self.assertNotIn('unresolved_penalty_assignment',r['issue_counts'])
        self.assertIn('unadministered_ordinary_technical_marker',r['issue_counts'])
        self.assertEqual(r['period_count_proof'][0],(2,2))
        self.assertEqual(r['scoring'],r['allocated_scoring'])


if __name__=='__main__':unittest.main()
