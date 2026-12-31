import unittest
from experiment import *
from tail_models import calibrated_cdf,calibrated_quantiles,base_cdf,base_ppf,shape_constants
from scipy import stats


class ExperimentTests(unittest.TestCase):
    def setUp(self):
        self.p=dict(location=-.2,scale=.9,df=5.5,skew=-3.)
        self.total=dict(target="total",mean=115.,sd=14.,observed_total=95.,actual=120.)
        self.margin=dict(target="margin",mean=1.,sd=8.,observed_total=95.,actual=5.)

    def test_legal_integer_support_and_cdf_quantile_agreement(self):
        for family in ["normal","student_t","skew_normal"]:
            for row in [self.total,self.margin]:
                values=calibrated_quantiles(row,family,self.p,8192)
                self.assertTrue(np.equal(values,np.floor(values)).all())
                if row["target"]=="total":
                    self.assertTrue((values>=95).all())
                    self.assertEqual(float(calibrated_cdf(94.5,row,family,self.p)),0.)
                else:
                    self.assertFalse((values==0).any())
                    self.assertAlmostEqual(float(calibrated_cdf(-.5,row,family,self.p)),float(calibrated_cdf(.5,row,family,self.p)))
                grid=np.linspace(values.min()-10,values.max()+10,150)+.5
                cdf=calibrated_cdf(grid,row,family,self.p)
                self.assertTrue((np.diff(cdf)>=-1e-12).all())
                empirical=(values[:,None]<=grid).mean(axis=0)
                self.assertLess(float(np.max(abs(cdf-empirical))),1/8192)

    def test_matched_underlying_continuous_moments_and_inverse(self):
        m,s=shape_constants(self.p["skew"])
        mean,var=stats.skewnorm.stats(self.p["skew"],moments="mv")
        self.assertAlmostEqual(float((mean-m)/s),0.)
        self.assertAlmostEqual(float(var/(s*s)),1.)
        self.assertAlmostEqual(float(stats.t.var(self.p["df"])*(self.p["df"]-2)/self.p["df"]),1.)
        u=np.array([.001,.01,.1,.5,.9,.99,.999])
        for family in ["normal","student_t","skew_normal"]:
            x=base_ppf(u,100.,12.,family,self.p)
            np.testing.assert_allclose(base_cdf(x,100.,12.,family,self.p),u,atol=1e-9)

    def test_future_labels_cannot_change_calibrated_forecast(self):
        for family in ["normal","student_t","skew_normal"]:
            changed={**self.total,"actual":400,"future_winner":1}
            np.testing.assert_array_equal(calibrated_cdf([100,120,150],self.total,family,self.p),calibrated_cdf([100,120,150],changed,family,self.p))
            np.testing.assert_array_equal(calibrated_quantiles(self.total,family,self.p),calibrated_quantiles(changed,family,self.p))

    def test_quantile_crps_approximation_is_small_relative_to_guardrail(self):
        for family in ["normal","student_t","skew_normal"]:
            for row in [self.total,self.margin]:
                p={**self.p,"df":2.2,"skew":-12.}
                grid=np.arange(-1200,1800)
                cdf=calibrated_cdf(grid,row,family,p)
                exact=float(np.sum((cdf-(grid>=row["actual"]))**2))
                approximate=crps(calibrated_quantiles(row,family,p),row["actual"])
                self.assertLess(abs(exact-approximate),.02)

    def test_anchor_weights_and_native_v2_parity(self):
        anchor={"winner":{"d":.10,"c":0.},"joint":{"d":.08,"c":-.04}}
        self.assertEqual(shifts(anchor,"winner_100"),(.1,0.))
        np.testing.assert_allclose(shifts(anchor,"joint_75"),[.06,-.03])
        initialize()
        sys.path.insert(0,str(HERE.parent/"defaults"))
        from live_backend import DefaultLiveSimulator
        state=next(iter(read(DATA/"pregame_inputs.json").values()))
        model=DefaultLiveSimulator()
        for d,c in [shifts(anchor,v)for v in VARIANTS]:
            s=adjusted(state,d,c)
            np.testing.assert_array_equal(MODELS["default"].draws(s,64,55)[1],model.draws(s,64,55)[1])

    def test_no_old_sample_overlap_and_no_primary_forecast_after_cutoff(self):
        markets=read(DATA/"markets.json");previous=read(old.DATA/"markets.json")
        self.assertFalse({r["game_id"]for r in markets}&{r["game_id"]for r in previous})
        for s in read(DATA/"selected_states.json"):
            if s["checkpoint"]in PRIMARY and s["period"]==2:self.assertGreaterEqual(s["remaining"],240)
            if s["checkpoint"]=="p2_240":self.assertLessEqual(s["remaining"],260)
        part=read(OUT/"tail_development_partition.json")
        for r in markets:
            if r["split"]=="development":
                self.assertEqual(part["partition"][r["game_id"]]=="fit",r["kalshi_game_date"]<part["boundary"])


if __name__=="__main__":unittest.main()
