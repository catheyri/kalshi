import unittest
from copy import deepcopy
from endpoint_time import preserve_endpoint_times, record_horn_window
from ordering import transitions
from reconstruct import normalize
from test_reconstruct import event, game


def source(kind, time, ordinal=None, total=None, event_id=1, result='made', **extra):
    return dict(id=event_id, period=1, time=time, kind=kind, team='A', result=result,
                attempt=ordinal, attempts=total, **extra)


def action(kind, events, time=1200, **extra):
    return dict(id=events[0]['id'], kind=kind, period=1, time=time, team='A',
                result=events[-1]['result'], events=events, **extra)


class EndpointTimeTests(unittest.TestCase):
    def stamp(self, a):
        return preserve_endpoint_times([a], lambda *args: None)[0]

    def test_actual_final_ordinal_is_endpoint_not_first_attempt(self):
        a = self.stamp(action('ft_trip', [source('ft',1199,1,2),source('ft',1200,2,2,2)]))
        self.assertEqual(a['endpoint_time'],1200)
        self.assertEqual(transitions((0,-1),a,['A','B'],1200), [((-3,-1),0,-1)])

    def test_and_one_uses_final_ft_and_not_the_basket(self):
        a = self.stamp(action('and_one',[source('fg',1199),source('ft',1200,1,1,2)]))
        self.assertEqual(a['endpoint_event_id'],2)
        self.assertEqual(a['endpoint_time_options'],[1200])

    def test_lane_violation_uses_actual_turnover(self):
        for kind in ['to','and_one_violation']:
            a = self.stamp(action(kind,[source('fg',1198),source('ft',1199,1,2,2),source('to',1200,event_id=3)]))
            self.assertEqual(a['endpoint_event_id'],3)
            self.assertEqual(transitions((0,-1),a,['A','B'],1200), [((-3,-1),0,-1)])

    def test_normalized_canonical_clock_supersedes_raw_clock_both_directions(self):
        for raw,canonical,expected in [('00:01','00:00',1200),('00:00','00:01',1199)]:
            row=event('Free Throw',clock=raw,result='made',value=1,text='Player, freethrow 1of1 made')
            row['_canonical_clock']=canonical
            e=normalize(game([row]),lambda *args,**kw:None)[0]
            a=self.stamp(action('ft_trip',[e],time=e['time']))
            self.assertEqual(a['endpoint_time'],expected)

    def test_earlier_constituent_horn_clock_does_not_get_overwritten_by_terminal(self):
        a=self.stamp(action('ft_trip',[source('ft',1200,1,2),source('ft',1199,2,2,2)]))
        self.assertEqual(a['endpoint_time_options'],[1199,1200])
        self.assertEqual(set(transitions((0,-1),a,['A','B'],1200)),{((1,-1),0,-1),((-3,-1),0,-1)})

    def test_repeated_windows_preserve_provenance(self):
        original=action('fg',[source('fg',1199)],time=1199)
        a=self.stamp(original);evidence=deepcopy(a['endpoint_clock_evidence']);a['time']=1200
        a=self.stamp(a);a=self.stamp(a)
        self.assertEqual(a['endpoint_time'],1199)
        self.assertEqual(a['endpoint_clock_evidence'],evidence)
        self.assertEqual(original['time'],1199)
        self.assertNotIn('endpoint_time',original)

    def test_preparation_window_anchor_does_not_replace_constituent_clock(self):
        a=self.stamp(action('ft_trip',[source('ft',1199,1,2),source('ft',1199,2,2,2)],time=1200))
        self.assertEqual(a['endpoint_time_options'],[1199])
        self.assertEqual(transitions((0,-1),a,['A','B'],1200),[((1,-1),0,-1)])

    def test_statistical_technical_turnover_changes_only_terminal_branch(self):
        a=self.stamp(action('statistical_to',[source('to',1199)],technical_to_control_uncertain=True))
        self.assertEqual(set(transitions((0,-1),a,['A','B'],1200)),{((0,-1),-1,-1),((1,-1),0,-1)})

    def test_neutral_penalties_and_uncertain_rebounds_are_not_overridden(self):
        for kind,rawkind in [('technical_ft','ft'),('retained_ft','ft'),('deadball_ft','ft'),('dreb','dreb'),('oreb','oreb'),('held','held'),('foul','foul')]:
            a=self.stamp(action(kind,[source(rawkind,1199,1,1)]))
            self.assertNotIn('endpoint_time',a)

    def test_incomplete_made_ft_at_horn_remains_timing_alternatives(self):
        a=self.stamp(action('ft_trip',[source('ft',1199,1,2)],isolated_made_ft_requires_reference=True))
        self.assertEqual(a['endpoint_time_options'],[1199,1200])
        self.assertEqual(a['endpoint_clock_evidence']['clock_basis'],'incomplete_terminal_identity')
        self.assertNotIn('endpoint_event_id',a)

    def test_incomplete_ft_before_horn_does_not_claim_new_terminal_identity(self):
        a=self.stamp(action('ft_trip',[source('ft',1190,1,2)],time=1190))
        self.assertNotIn('endpoint_time',a)

    def test_true_horn_non_rebound_keeps_boundary_uncertainty(self):
        actions=preserve_endpoint_times([action('fg',[source('fg',1199)],time=1199),
                                        action('fg',[source('fg',1200,event_id=2,result='missed')])],lambda *args:None)
        record_horn_window(actions,1200,lambda *args:None)
        self.assertEqual(actions[0]['endpoint_time_options'],[1199,1200])

    def test_rebound_only_horn_clock_does_not_change_positive_endpoint_clock(self):
        actions=preserve_endpoint_times([action('fg',[source('fg',1199)],time=1199),
                                        action('oreb',[source('oreb',1200,event_id=2)])],lambda *args:None)
        record_horn_window(actions,1200,lambda *args:None)
        self.assertEqual(actions[0]['endpoint_time_options'],[1199])

if __name__=='__main__': unittest.main()
