import unittest
from common import *


def synthetic():
    rows=[]
    for i,day in enumerate([20030,20031,20032,20034,20040,20055]):
        rows.append(dict(game_id=str(i),season=2025,day=day,date='2024-11-01',home_id=1,away_id=2,
                         target=70.+(i%3),tier='strict',reliability_weight=1.,
                         home_rotation_change=.1,away_rotation_change=.2,
                         home_prior_games=i,away_prior_games=i,**{k:0. for k in BASE}))
    return rows


class ResearchTests(unittest.TestCase):
    def test_original_filter_reproduced(self):
        rows=synthetic();cfg=DriftConfig(1,5,.5)
        a=ResearchFilter(rows).replay(2025,cfg)[0]
        b=DriftExperiment(rows).replay(2025,cfg)[0]
        np.testing.assert_allclose(a,b,atol=1e-12,rtol=0)

    def test_same_day_and_one_day_future_excluded(self):
        rows=synthetic();cfg=DriftConfig(1,5,.5)
        a=ResearchFilter(rows).replay(2025,cfg)[0]
        changed=[dict(g) for g in rows];changed[1]['target']=200
        b=ResearchFilter(changed).replay(2025,cfg)[0]
        np.testing.assert_allclose(a[:3],b[:3],atol=1e-12)
        self.assertNotEqual(a[3],b[3])

    def test_team_swap_symmetry(self):
        rows=synthetic();cfg=DriftConfig(1,5,.5)
        a=ResearchFilter(rows).replay(2025,cfg)[0]
        for g in rows:g['home_id'],g['away_id']=g['away_id'],g['home_id']
        b=ResearchFilter(rows).replay(2025,cfg)[0]
        np.testing.assert_allclose(a,b,atol=1e-12)

    def test_robust_outlier_influence(self):
        rows=synthetic();rows[0]['target']=150.;cfg=DriftConfig(1,5,.5)
        a=ResearchFilter(rows).replay(2025,cfg)[0]
        b=ResearchFilter(rows,robust=1.5).replay(2025,cfg)[0]
        self.assertLess(b[2],a[2])

    def test_ou_covariance_and_mean(self):
        exp=ResearchFilter(synthetic(),ou_days=90);cfg=DriftConfig(1,5,.5)
        _,m,c,_,p=exp.initialize(2025,cfg);m[p:]=2.;c[p:,p:]=np.eye(2)
        exp.transition(m,c,90,p,cfg)
        np.testing.assert_allclose(m[p:],2/np.e)
        np.testing.assert_allclose(np.diag(c)[p:],np.exp(-2)+1.5*(1-np.exp(-2)))
        self.assertGreaterEqual(np.linalg.eigvalsh(c).min(),0)

    def test_player_panel_lag_and_zero_sum(self):
        if not (DATA/'games.json').exists():self.skipTest('Run prepare first')
        games=load();d=json.loads((DATA/'player_delta.json').read_text())
        for g in games:
            latest=g['latest_player_source_day']
            self.assertTrue(latest is None or latest<=g['day']-2)
            self.assertLess(abs(sum(d[g['game_id']].values())),1e-10)
            if g['target'] is not None:self.assertAlmostEqual(g['half1']+g['half2'],g['target'])

    def test_coach_availability(self):
        rows=json.loads((HERE/'coach_sources.json').read_text())['rows']
        self.assertEqual(len(rows),len({(r['season'],r['team_id']) for r in rows}))
        for r in rows:self.assertLess(r['available_date'],f"{r['season']-1}-11-01")

if __name__=='__main__':unittest.main()
