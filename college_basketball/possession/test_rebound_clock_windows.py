import unittest
from copy import deepcopy
from test_reconstruct import event, game
from reconstruct import reconstruct


class ReboundClockWindowTests(unittest.TestCase):
    def ft_fastbreak(self):
        return [event('Commits Foul','B',text='Defender, foul personal shooting;2freethrow;'),
                event('Draw Foul','A',text='Shooter, foulon'),
                event('Free Throw','A',result='made',value=1,text='Shooter, freethrow 1of2 made'),
                event('Free Throw','A',result='missed',value=1,text='Shooter, freethrow 2of2 missed'),
                event('Layup','B',clock='18:43',result='made',value=2,
                      text='Runner, 2pt layup fastbreak; made'),
                event('Defensive Rebound','B',clock='18:36',text='Rebounder, rebound defensive'),
                event('Layup','A',clock='18:12',result='made',value=2)]

    def test_complete_missed_ft_proves_delayed_named_fastbreak_rebound(self):
        rows=game(self.ft_fastbreak());before=deepcopy(rows)
        r=reconstruct(rows)
        self.assertEqual(rows,before)
        self.assertTrue(r['boundary_eligible'],r['issues'])
        self.assertEqual(r['period_count_proof'][0],(2,2))
        self.assertTrue(r['uncertain_event_clocks'])
        repair=next(x for x in r['repairs'] if x['code']=='missed_ft_fastbreak_delayed_named_dreb')
        self.assertEqual(repair['event_ids'],[1,2,3,4,5,6])
        self.assertEqual(r['scoring'],r['allocated_scoring'])

    def test_fastbreak_rebound_window_preserves_earlier_award_and_raw_clocks(self):
        from reconstruct import normalize
        from ordering import prepare
        from additional_control import ordinary_award_evidence
        from rebound_clock_windows import _repair_ft_fastbreak_dreb_windows
        events=normalize(game(self.ft_fastbreak()),lambda *a,**kw:None)
        actions=prepare(events,lambda *a,**kw:None,lambda *a,**kw:None)
        actions=ordinary_award_evidence(actions,events,lambda *a,**kw:None,lambda *a,**kw:None)
        before=deepcopy(actions)
        repaired,changed=_repair_ft_fastbreak_dreb_windows(actions,lambda *a:None)
        self.assertTrue(changed);self.assertEqual(actions,before)
        times={a['id']:a['time'] for a in repaired}
        self.assertEqual((times[1],times[3],times[5],times[6]),(60,60,84,84))
        self.assertEqual([e for a in repaired for e in a['events']],
                         [e for a in before for e in a['events']])
        self.assertFalse(any(a.get('must_follow_ids') for a in repaired if a['id'] in [5,6]))

    def test_fastbreak_rebound_rejects_unproved_award_or_terminal_attempt(self):
        variants=[]
        rows=self.ft_fastbreak();rows[1]['event_description']='Other, foulon';variants.append(rows)
        rows=self.ft_fastbreak();rows[0]['clock']='19:01';variants.append(rows)
        rows=self.ft_fastbreak();rows[3]['event_result']='made';rows[3]['event_description']='Shooter, freethrow 2of2 made';variants.append(rows)
        rows=self.ft_fastbreak();rows.pop(2);variants.append(rows)
        rows=self.ft_fastbreak();rows[4]['event_description']='Runner, 2pt layup made';variants.append(rows)
        rows=self.ft_fastbreak();rows[4]['event_description']='Runner, 2pt layup fastbreak;2ndchance; made';variants.append(rows)
        for rows in variants:
            r=reconstruct(game(rows))
            self.assertNotIn('missed_ft_fastbreak_delayed_named_dreb',[x['code'] for x in r['repairs']])

    def test_fastbreak_rebound_rejects_wrong_identity_order_or_clock_bounds(self):
        variants=[]
        rows=self.ft_fastbreak();rows[5]['event_description']='Team, rebound defensive team;';variants.append(rows)
        rows=self.ft_fastbreak();rows[5]['event_team']='A';variants.append(rows)
        rows=self.ft_fastbreak();rows[4],rows[5]=rows[5],rows[4];variants.append(rows)
        rows=self.ft_fastbreak();rows[4]['clock']='18:29';rows[5]['clock']='18:25';variants.append(rows)
        rows=self.ft_fastbreak();rows[5]['clock']='18:32';variants.append(rows)
        rows=self.ft_fastbreak();rows.insert(6,event('Defensive Rebound','B',clock='18:35',text='Other, rebound defensive'));variants.append(rows)
        for rows in variants:
            r=reconstruct(game(rows))
            self.assertNotIn('missed_ft_fastbreak_delayed_named_dreb',[x['code'] for x in r['repairs']])

    def test_fastbreak_rebound_rejects_intervening_live_or_administration_phase(self):
        extra=[event('Turnover','B',clock='18:50',text='Other, turnover travel'),
               event('Commits Foul','A',clock='18:50',text='Other, foul personal'),
               event('Deadball Rebound','B',clock='18:50',text='Team, rebound defensivedeadball'),
               event('Layup','B',clock='18:50',result='missed',value=2)]
        variants=[]
        for e in extra:
            rows=self.ft_fastbreak();rows.insert(4,e);variants.append(rows)
        rows=self.ft_fastbreak();rows[4:4]=[
            event('Commits Foul','A',clock='18:50',text='First, foul technical classa;'),
            event('Turnover','A',clock='18:50',text='First, turnover offensive'),
            event('Commits Foul','B',clock='18:50',text='Second, foul technical classa;'),
            event('Turnover','B',clock='18:50',text='Second, turnover offensive')];variants.append(rows)
        for rows in variants:
            r=reconstruct(game(rows))
            self.assertNotIn('missed_ft_fastbreak_delayed_named_dreb',[x['code'] for x in r['repairs']])

    def test_fastbreak_ft_window_does_not_extend_to_an_ordinary_fg_miss(self):
        rows=[event('Layup','A',result='missed',value=2),*self.ft_fastbreak()[4:]]
        r=reconstruct(game(rows))
        self.assertNotIn('missed_ft_fastbreak_delayed_named_dreb',[x['code'] for x in r['repairs']])

    def opposing_pair(self):
        return [event('Layup','B',clock='19:19',result='missed',value=2),
                event('Layup',clock='19:12',result='missed',value=2),
                event('Defensive Rebound','B',clock='19:10',text='First, rebound defensive'),
                event('Defensive Rebound',clock='19:07',text='Second, rebound defensive')]

    def test_opposing_misses_and_two_delayed_named_drebs_keep_all_events(self):
        rows=game(self.opposing_pair());before=deepcopy(rows)
        r=reconstruct(rows)
        self.assertEqual(rows,before);self.assertTrue(r['boundary_eligible'],r['issues'])
        self.assertEqual(r['period_count_proof'][0],(1,2))
        self.assertTrue(r['uncertain_event_clocks'])
        repair=next(x for x in r['repairs'] if x['code']=='opposing_misses_delayed_defensive_rebounds')
        self.assertEqual(sorted(repair['event_ids']),[2,3,4])

    def test_opposing_miss_pair_rejects_unproved_or_competing_roles(self):
        variants=[]
        rows=self.opposing_pair();rows[0]['event_team']='A';variants.append(rows)
        rows=self.opposing_pair();rows[3]['event_description']='Team, rebound defensive team;';variants.append(rows)
        rows=self.opposing_pair();rows[3]['clock']='19:06';variants.append(rows)
        rows=self.opposing_pair();rows[3]['event_team']='B';variants.append(rows)
        for extra in [event('Layup',clock='19:09',result='missed',value=2),
                      event('Commits Foul','B',clock='19:15',text='Other, foul personal'),
                      event('Deadball Rebound','B',clock='19:11',text='Team, rebound defensivedeadball'),
                      event('Defensive Rebound',clock='19:08',text='Third, rebound defensive')]:
            variants.append(self.opposing_pair()+[extra])
        for rows in variants:
            r=reconstruct(game(rows))
            self.assertNotIn('opposing_misses_delayed_defensive_rebounds',[x['code'] for x in r['repairs']])

    def pair(self, final_kind='Offensive Rebound', final_team='A'):
        return [event('Layup', clock='00:05', result='missed', value=2),
                event('Layup', clock='00:03', result='missed', value=2,
                      text='Player, 2pt tipinlayup 2ndchance; missed'),
                event('Offensive Rebound', clock='00:02', text='Other, rebound offensive'),
                event(final_kind, final_team, clock='00:02')]

    def test_two_delayed_offensive_rebounds_keep_one_possession(self):
        rows = game(self.pair() + [event('Layup', clock='00:01', result='made', value=2)])
        before = deepcopy(rows)
        r = reconstruct(rows)
        self.assertEqual(rows, before)
        self.assertTrue(r['boundary_eligible'], r['issues'])
        self.assertEqual(r['period_count_proof'][0], (1, 1))
        self.assertTrue(r['uncertain_event_clocks'])
        self.assertIn('delayed_rebound_pair_clock_window', r['issue_counts'] | {x['code']: 1 for x in r['repairs']})

    def test_offensive_then_defensive_pair_can_exchange_row_order(self):
        rows = self.pair('Defensive Rebound', 'B')
        rows[2], rows[3] = rows[3], rows[2]
        r = reconstruct(game(rows))
        self.assertTrue(r['boundary_eligible'], r['issues'])
        self.assertEqual(r['period_count_proof'][0], (1, 1))

    def test_two_horn_rebounds_do_not_create_an_extra_possession(self):
        rows = self.pair()
        rows[2]['clock'] = rows[3]['clock'] = '00:00'
        r = reconstruct(game(rows))
        self.assertTrue(r['boundary_eligible'], r['issues'])
        self.assertEqual(r['period_count_proof'][0], (1, 0))

    def test_missing_second_chance_evidence_stays_unresolved(self):
        rows = self.pair()
        rows[1]['event_description'] = 'Player, layup missed'
        r = reconstruct(game(rows))
        self.assertFalse(r['boundary_eligible'])
        self.assertNotIn('delayed_rebound_pair_clock_window', [x['code'] for x in r['repairs']])

    def test_intervening_foul_prevents_pair_repair(self):
        rows = self.pair() + [event('Commits Foul', 'B', clock='00:03', text='Defender, foul personal')]
        r = reconstruct(game(rows))
        self.assertNotIn('delayed_rebound_pair_clock_window', [x['code'] for x in r['repairs']])

    def test_delayed_shotclock_rebound_preserves_one_ending(self):
        rows = game([event('Layup', clock='15:23', result='missed', value=2),
                     event('Turnover', clock='15:21', text='Team, turnover shotclock team;'),
                     event('Offensive Rebound', clock='15:15', text='Team, rebound offensive team;'),
                     event('Layup', 'B', clock='15:02', result='made', value=2)])
        r = reconstruct(rows)
        self.assertTrue(r['boundary_eligible'], r['issues'])
        self.assertEqual(r['period_count_proof'][0], (2, 1))
        self.assertIn('late_rebound_before_shotclock_turnover', [x['code'] for x in r['repairs']])

    def test_other_turnover_type_does_not_prove_delayed_rebound(self):
        r = reconstruct(game([event('Layup', clock='15:23', result='missed', value=2),
            event('Turnover', clock='15:21', text='Team, turnover travel'),
            event('Offensive Rebound', clock='15:15', text='Team, rebound offensive team;')]))
        self.assertNotIn('late_rebound_before_shotclock_turnover', [x['code'] for x in r['repairs']])
