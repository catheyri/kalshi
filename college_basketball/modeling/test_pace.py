"""Meaningful regression tests for chronology, priors, weighting and identity."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
import copy
import unittest

import numpy as np

from pace import Config,PaceExperiment,ridge_solve,paired_interval
from features_asof import rotation_shift,make_features,utc_day,validated_shares
from predict_pace import predict


def game(i,day,target,season=2025,home=1,away=2,tier='strict'):
    return {'game_id':str(i),'day':day,'target':target,'season':season,'home_id':home,'away_id':away,
            'tier':tier,'reliability_weight':1 if tier=='strict' else .2,
            'conference':0.,'season_progress':0.,'neutral':0.,'strength_mismatch':0.,
            'rotation_change':0.,'rotation_missing':1.}


class PaceTests(unittest.TestCase):
    def test_shrinkage_numeric_example(self):
        b=ridge_solve(np.array([[3.]]),np.array([18.]),np.array([0.]),np.array([5.]))
        self.assertAlmostEqual(b[0],2.25)

    def test_no_same_day_or_future_leakage(self):
        gs=[game(1,10,60),game(2,10,90),game(3,12,72),game(4,13,68)]
        cfg=Config(30,5,.5)
        p,_=PaceExperiment(gs).replay(2025,cfg)
        changed=copy.deepcopy(gs);changed[0]['target']=100;changed[-1]['target']=120
        q,_=PaceExperiment(changed).replay(2025,cfg)
        self.assertEqual(p[0],q[0]);self.assertEqual(p[1],q[1]);self.assertNotEqual(p[2],q[2])
        changed=copy.deepcopy(gs);changed[-1]['target']=120
        q,_=PaceExperiment(changed).replay(2025,cfg)
        np.testing.assert_allclose(p,q)

    def test_future_season_cannot_change_validation(self):
        gs=[game(1,1,72,2024),game(2,366,75),game(3,367,60),game(4,730,95,2026)]
        cfg=Config(None,5,1)
        p,_=PaceExperiment(gs).replay(2025,cfg)
        gs[-1]['target']=-100
        q,_=PaceExperiment(gs).replay(2025,cfg)
        np.testing.assert_allclose(p,q)

    def test_estimated_targets_do_not_enter_strict_fit(self):
        gs=[game(1,1,100,tier='estimated'),game(2,3,70)]
        p,_=PaceExperiment(gs).replay(2025,Config(None,5,0,lane='strict'))
        q,_=PaceExperiment(gs).replay(2025,Config(None,5,0,lane='combined'))
        self.assertAlmostEqual(p[1],70);self.assertGreater(q[1],p[1])

    def test_missing_targets_never_become_zero_pace(self):
        gs=[game(1,1,None),game(2,2,70)]
        p,_=PaceExperiment(gs).replay(2025,Config(None,5,0))
        np.testing.assert_allclose(p,[70,70])

    def test_replay_matches_batch_asof(self):
        gs=[game(1,1,78),game(2,5,64,home=2,away=3),game(3,10,75,home=1,away=3)]
        for half in [None,14]:
            e=PaceExperiment(gs);cfg=Config(half,5,0)
            p,_=e.replay(2025,cfg)
            x=e.prepared(2025,'team','strict')['x']
            for i,g in enumerate(gs):self.assertAlmostEqual(p[i],x[i]@e.fit_at(2025,g['day'],cfg))

    def test_decay_reduces_stale_evidence(self):
        gs=[game(1,1,90),game(2,121,70)]
        a,_=PaceExperiment(gs).replay(2025,Config(None,5,0))
        b,_=PaceExperiment(gs).replay(2025,Config(14,5,0))
        self.assertLess(abs(b[1]-70),abs(a[1]-70))

    def test_carryover_and_new_team(self):
        gs=[game(1,1,80,2024),game(2,366,70),game(3,366,70,home=3,away=4)]
        a,_=PaceExperiment(gs).replay(2025,Config(None,5,0))
        b,_=PaceExperiment(gs).replay(2025,Config(None,5,1))
        self.assertGreater(b[0],a[0]);self.assertAlmostEqual(b[1],a[1])

    def test_synthetic_schedule_adjustment(self):
        # Imbalanced schedule with known true effects: solve the two-team design.
        effects={1:6,2:-5,3:2,4:-3}
        pairs=[(1,2)]*20+[(1,3)]*8+[(2,4)]*8+[(3,4)]*20+[(1,4),(2,3)]*4
        gs=[game(i,i,70+effects[a]+effects[b],home=a,away=b) for i,(a,b) in enumerate(pairs)]
        e=PaceExperiment(gs,baseline_penalty=.0001)
        b=e.end_fit(2025,Config(None,.0001,0))
        for t,effect in effects.items():self.assertAlmostEqual(b[e.index[t]],effect,places=3)

    def test_paired_bootstrap_identical(self):
        gs=[game(i,i,70) for i in range(30)];p=np.full(30,72.)
        out=paired_interval(gs,p,p,100)
        self.assertEqual(out['difference'],0);self.assertEqual(out['low'],0);self.assertEqual(out['high'],0)

    def test_rotation_requires_recent_observation(self):
        self.assertEqual(rotation_shift([{'a':1}]*6),0)
        self.assertEqual(rotation_shift([{'a':1}]*3+[{'b':1}]*3),1)
        self.assertIsNone(rotation_shift([{'a':1}]*5+[None]))

    def test_player_minutes_distinguish_dnp_from_missing(self):
        players=[{'athlete_id':i,'minutes':40.,'did_not_play':False} for i in range(5)]
        players.append({'athlete_id':5,'minutes':None,'did_not_play':True})
        shares,reason=validated_shares(players,40)
        self.assertIsNone(reason);self.assertEqual(len(shares),5)
        self.assertAlmostEqual(sum(shares.values()),1)
        players[-1]['did_not_play']=False
        self.assertEqual(validated_shares(players,40)[1],'invalid_minutes')
        players[-1]['minutes']=float('nan')
        self.assertEqual(validated_shares(players,40)[1],'invalid_minutes')

    def test_same_day_player_boxes_cannot_leak(self):
        labels=[]
        for i in range(8):
            d='2024-12-'+str(i+1).zfill(2)+'T20:00:00Z'
            labels.append({'game_id':str(i),'season':2025,'date':d,'home_id':1,'away_id':2,
                          'home_conference_id':1,'away_conference_id':2,'regulation_pace':70,
                          'conference_competition':False,'neutral_site':False,'home_score':80,'away_score':70})
        shares={(str(i),t):{'a':1} for i in range(8) for t in [1,2]}
        a=make_features(labels,shares)
        shares[('7',1)]={'b':1};b=make_features(labels,shares)
        self.assertEqual(a[-1]['rotation_change'],b[-1]['rotation_change'])
        shares[('6',1)]={'b':1};b=make_features(labels,shares)
        self.assertEqual(a[-1]['rotation_change'],b[-1]['rotation_change'])
        shares[('5',1)]={'b':1};b=make_features(labels,shares)
        self.assertGreater(b[-1]['rotation_change'],a[-1]['rotation_change'])

    def test_overnight_result_cannot_enter_next_midnight(self):
        gs=[game(1,10,100),game(2,11,70),game(3,12,70)]
        p,_=PaceExperiment(gs).replay(2025,Config(None,5,0))
        self.assertAlmostEqual(p[1],70);self.assertGreater(p[2],70)

    def test_prediction_symmetry_and_required_context(self):
        model={'baseline':70,'team_effects':{'1':{'effect':3},'2':{'effect':-2}},
               'context_coefficients':{'conference':1},'unknown_team_effect':0,'as_of_utc':'2026-04-07'}
        with self.assertRaises(ValueError):predict(model,1,2)
        self.assertEqual(predict(model,1,2,{'conference':1}),predict(model,2,1,{'conference':1}))
        self.assertEqual(predict(model,1,3,{'conference':0})['unknown_teams'],['3'])


if __name__=='__main__':unittest.main()
