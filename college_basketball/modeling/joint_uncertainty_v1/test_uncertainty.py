import unittest
from shared import *
from model import VarianceConfig,component_covariance,predict_distribution,sample_scores
from calibration import CalibrationHistory
from efficiency_uncertainty import projected_ppp_covariance
from scipy.sparse import csr_matrix


def fixture(n=3):
    c=np.array([[16.,.05,-.10],[.05,.02,.004],[-.10,.004,.025]])
    u=np.array([[2.,0,0],[0,.003,.0005],[0,.0005,.004]])
    return {'global_total_cov':np.tile(c,(n,1,1)),
            'rating_cov':np.tile(u,(n,1,1)),
            'global_rating_past':np.tile(u*2/3,(n,1,1)),
            'global_prior_fraction':np.full(n,1/3),
            'context_pace_total':np.full(n,16.),
            'context_pace_rating_past':np.full(n,1.6),
            'context_pace_rating_self_weight':np.full(n,.2),
            'pace_mean':np.full(n,70.),'ppp_mean':np.tile([1.05,1.02],(n,1)),
            'score_mean':np.tile([73.5,71.4],(n,1))}


class UncertaintyTests(unittest.TestCase):
    def test_constant_uncertainty_is_not_added_twice(self):
        f=fixture()
        for context in [False,True]:
            c,d=component_covariance(f,VarianceConfig(context,1,1))
            np.testing.assert_allclose(c,f['global_total_cov'],atol=1e-12,rtol=0)
            self.assertFalse(d['background_projected'].any())

    def test_total_error_prior_cancels_rating_variance(self):
        f=fixture();f['global_rating_past']*=0;f['global_prior_fraction'][:]=1
        c,_=component_covariance(f,VarianceConfig(False,1,1))
        np.testing.assert_allclose(c,f['global_total_cov'],atol=1e-12,rtol=0)

    def test_only_incremental_uncertainty_is_added(self):
        f=fixture();old=f['rating_cov'].copy();f['rating_cov']*=2
        c,_=component_covariance(f,VarianceConfig(False,1,1))
        np.testing.assert_allclose(c,f['global_total_cov']+(2/3)*old,atol=1e-12,rtol=0)

    def test_context_diagonal_matches_target_without_rating_terms(self):
        f=fixture();f['context_pace_total'][:]=25
        c,_=component_covariance(f,VarianceConfig(True,0,0))
        np.testing.assert_allclose(c[:,0,0],25)

    def test_positive_definiteness_after_oversubtraction(self):
        f=fixture();f['global_rating_past']*=100
        c,d=component_covariance(f,VarianceConfig(True,2,2))
        self.assertTrue(d['background_projected'].all())
        self.assertTrue(np.all(np.linalg.eigvalsh(c)>0))
        np.testing.assert_allclose(c,np.swapaxes(c,1,2))

    def test_team_exchange_symmetry(self):
        f=fixture();mean,c,_=predict_distribution(f,VarianceConfig(True,.5,2))
        changed={k:v.copy() for k,v in f.items()};order=[0,2,1]
        for key in ['global_total_cov','rating_cov','global_rating_past']:
            changed[key]=changed[key][:,order][:,:,order]
        for key in ['ppp_mean','score_mean']:changed[key]=changed[key][:,::-1]
        m2,c2,_=predict_distribution(changed,VarianceConfig(True,.5,2))
        np.testing.assert_allclose(m2,mean[:,::-1]);np.testing.assert_allclose(c2,c[:,::-1,::-1])

    def test_score_variance_components_sum_exactly(self):
        f=fixture();mean,c,d=predict_distribution(f,VarianceConfig(True,.5,2))
        np.testing.assert_array_equal(mean,f['score_mean'])
        np.testing.assert_allclose(c,d['score_background_linear']+d['score_rating_linear']+d['score_product_quadratic'],atol=1e-12)

    def test_simulation_moments(self):
        mean,c,_=predict_distribution(fixture(1),VarianceConfig(True,1,1))
        draws=sample_scores(mean[0],c[0],draws=300000,seed=39)
        np.testing.assert_allclose(draws.mean(axis=0),mean[0],atol=.08,rtol=0)
        np.testing.assert_allclose(np.cov(draws.T),c[0],atol=1.5,rtol=0)

    def test_hessian_projection_against_dense_inverse(self):
        x=csr_matrix([[1.,1.,0],[1.,0,1],[1.,1,0],[1.,0,1]])
        beta=np.array([.02,.03,-.02]);n=np.array([70.,65.,72.,80.]);w=np.array([1.,.5,0.,1.]);penalty=np.array([20.,8.,8.])
        xf=x[:2];ppp=np.exp(xf@beta)
        c=projected_ppp_covariance(x,n,w,beta,penalty,xf,ppp)[0]
        dense=x.toarray();h=dense.T@np.diag(w*n*np.exp(dense@beta)/70.)@dense+np.diag(penalty)
        expected=.02*np.diag(ppp)@xf.toarray()@np.linalg.inv(h)@xf.toarray().T@np.diag(ppp)
        np.testing.assert_allclose(c,expected,atol=1e-12,rtol=0)

    def test_more_information_reduces_parameter_uncertainty(self):
        x=csr_matrix(np.tile([[1.,1.,0],[1.,0,1]],(20,1)));beta=np.zeros(3);n=np.full(40,70.);pen=np.array([20.,8.,8.])
        cold=projected_ppp_covariance(x,n,np.zeros(40),beta,pen,x[:2],[1,1])[0]
        warm=projected_ppp_covariance(x,n,np.ones(40),beta,pen,x[:2],[1,1])[0]
        self.assertTrue(np.all(np.linalg.eigvalsh(cold-warm)>0))

    def test_excluded_exposure_cannot_change_curvature(self):
        x=csr_matrix([[1.,1.,0],[1.,0,1],[1.,1,0],[1.,0,1]])
        n=np.full(4,70.);w=np.array([1.,1.,0.,0.]);beta=np.zeros(3);pen=np.array([20.,8.,8.])
        a=projected_ppp_covariance(x,n,w,beta,pen,x[:2],[1,1]);n[2:]=1e8
        b=projected_ppp_covariance(x,n,w,beta,pen,x[:2],[1,1])
        np.testing.assert_array_equal(a,b)

    def test_calibration_date_gate_and_duplicate_rejection(self):
        h=CalibrationHistory();h.add_pace('g',101,3,2,4)
        with self.assertRaises(ValueError):h.snapshot(102,4)
        self.assertEqual(h.snapshot(103,4)['pace_training_games'],1)
        with self.assertRaises(ValueError):h.add_pace('g',101,3,2,4)

    def test_calibration_prior_and_constant_rating_accounting(self):
        h=CalibrationHistory();f=fixture(1);u=f['rating_cov'][0]
        for i in range(10):
            h.add_pace(str(i),i,4,2,4);h.add_joint(str(i),i,[4,.14,.14],u)
        s=h.snapshot(20,4)
        self.assertAlmostEqual(s['context_pace_total'],16)
        self.assertAlmostEqual(s['context_pace_rating_past']+s['context_pace_rating_self_weight']*2,2)
        np.testing.assert_allclose(s['global_rating_past']+s['global_prior_fraction']*u,u)

    def test_future_efficiency_outcomes_do_not_change_rating_uncertainty(self):
        em=load_efficiency_module();games=[]
        for season,start in [(2024,50),(2025,200),(2026,600)]:
            for i in range(5):
                games.append({'game_id':str(season)+'_'+str(i),'season':season,'day':start+2*i,
                    'home_id':'A' if i%2==0 else 'B','away_id':'C',
                    'home_points':75+i,'away_points':65+i,'home_possessions':70.,'away_possessions':70.,
                    'eligible':True,'weight':1.,'tier':'strict','neutral':0.,'conference':float(i>1),
                    'season_progress':i/100})
        changed=[dict(g) for g in games]
        for g in changed:
            if g['day']>=205:
                g['home_points']=900;g['away_points']=500;g['home_possessions']=1000.
        cfg=em.Config('log','combined',None,8,.5);outputs=[]
        for source in [games,changed]:
            exp=em.EfficiencyExperiment(source);d=exp.prepared(2025);beta=exp.fit_at(2025,206,cfg)
            _,pen=exp.prior(2025,cfg);xf=d['x'][6:8];ppp=np.exp(xf@beta)
            outputs.append(projected_ppp_covariance(d['x'],d['n'],exp.weights(d,cfg,206),beta,pen,xf,ppp))
        np.testing.assert_allclose(outputs[0],outputs[1],atol=1e-12,rtol=0)

    def test_future_residuals_cannot_enter_calibration_features(self):
        from calibration import build_features
        rows=[]
        for i in range(6):
            rows.append({'game_id':str(i),'day':200+i,'season':2025,'tier':'strict',
                'eff_eligible':True,'score_eligible':True,'target':70.,'baseline_prediction':70.,
                'points':[70.,70.],'own_poss':[70.,70.],'ppp':[1.,1.],
                'latent_variance':2.,'home_prior_games':i,'away_prior_games':i,
                'strength_mismatch':0.,'neutral':0.})
        rating=np.tile(np.diag([2.,.003,.003]),(6,1,1))
        first=build_features(rows,rows,rating)
        changed=[dict(g) for g in rows];changed[2]={**changed[2],'target':120.,'points':[150.,100.]}
        rating2=rating.copy();rating2[2]*=3
        second=build_features(changed,changed,rating2)
        for key in first:
            np.testing.assert_array_equal(first[key][:4],second[key][:4])
        self.assertGreater(np.max(abs(first['global_total_cov'][4]-second['global_total_cov'][4])),0)

    def test_frozen_archive_parity_when_prepared(self):
        if not (DATA/'features.npz').exists():self.skipTest('Run prepare.py for archive checks')
        z=np.load(DATA/'features.npz');f={k:z[k] for k in z.files}
        _,c,_=predict_distribution(f,VarianceConfig(False,0,0))
        np.testing.assert_allclose(c,f['reference_score_cov'],atol=1e-9,rtol=0)
        _,_,d=predict_distribution(f,VarianceConfig(True,0,0))
        np.testing.assert_allclose(d['component_cov'][:,0,0],f['context_pace_total'],atol=1e-10)
        self.assertTrue(np.all(f['latest_calibration_day']<=f['days']-2))

if __name__=='__main__':unittest.main()
