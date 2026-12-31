import unittest
from common import *
from distributions import scores
from study07_joint import product_moments,forecasts
from scipy.stats import norm


class DistributionTests(unittest.TestCase):
    def test_product_moments_against_independent_simulation(self):
        mu=np.array([70.,1.05,.98]);c=np.array([[16.,-.1,-.05],[-.1,.0196,.003],[-.05,.003,.0225]])
        m,v=product_moments(mu[0],mu[1:],c)
        draws=np.random.default_rng(391).multivariate_normal(mu,c,size=350000);points=draws[:,0,None]*draws[:,1:]
        np.testing.assert_allclose(points.mean(axis=0),m,atol=.07,rtol=0)
        np.testing.assert_allclose(np.cov(points.T),v,atol=1.2,rtol=0)

    def test_shared_pace_creates_score_dependence(self):
        m,c=product_moments(70,[1.,1.1],np.diag([16,.02,.02]))
        self.assertAlmostEqual(c[0,1],17.6)
        np.testing.assert_allclose(m,[70,77])

    def test_team_swap_symmetry(self):
        c=np.array([[16.,-.1,-.05],[-.1,.0196,.003],[-.05,.003,.0225]])
        m,v=product_moments(70,[1.05,.98],c);order=[0,2,1]
        m2,v2=product_moments(70,[.98,1.05],c[np.ix_(order,order)])
        np.testing.assert_allclose(m2,m[::-1]);np.testing.assert_allclose(v2,v[::-1,::-1])

    def test_quantile_crps_accuracy(self):
        z=np.linspace(-4,4,101);q=norm.ppf((np.arange(1024)+.5)/1024)
        approximate=np.mean(abs(z[:,None]-q),axis=1)-np.sum((2*np.arange(1024)+1-1024)*q)/1024**2
        exact=z*(2*norm.cdf(z)-1)+2*norm.pdf(z)-1/np.sqrt(np.pi)
        np.testing.assert_allclose(approximate,exact,atol=.0005,rtol=0)

    def test_normal_coverage(self):
        y=np.random.default_rng(113).normal(size=50000)
        out,_,_=scores(y,np.zeros_like(y),np.ones_like(y))
        self.assertLess(abs(out['coverage_90']-.9),.005)
        self.assertGreater(out['crps'],0)

    def test_joint_calibration_excludes_current_and_prior_date(self):
        rows=[{'day':100+i,'season':2025,'baseline_prediction':70.,'ppp':[1.,1.],
               'points':[70,70],'score_eligible':True,'tier':'strict','eff_eligible':True,
               'target':70.,'own_poss':[70.,70.]} for i in range(5)]
        m,c,_=forecasts(rows,2025,'component')
        rows[1]={**rows[1],'points':[120,100],'target':90.,'own_poss':[90.,90.]}
        m2,c2,_=forecasts(rows,2025,'component')
        np.testing.assert_allclose(m[:3],m2[:3]);np.testing.assert_allclose(c[:3],c2[:3])
        self.assertGreater(np.max(abs(c[3]-c2[3])),0)

if __name__=='__main__':unittest.main()
