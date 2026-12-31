"""Calibration and proper scores on common chronological forecast populations."""
from shared import np,scores


def masks(rows,features,uncertainty_cutoff=None):
    score=np.array([g['score_eligible'] for g in rows])
    minimum=np.array([min(g['home_prior_games'],g['away_prior_games']) for g in rows])
    result={
        'all_scores':score,
        'strict':score & np.array([g['tier']=='strict' and g['eff_eligible'] for g in rows]),
        'estimated':score & np.array([g['tier']=='estimated' and g['eff_eligible'] for g in rows]),
        'unavailable_exposure':score & np.array([not g['eff_eligible'] for g in rows]),
        'history_0_4':score & (minimum<5),
        'history_5_14':score & (minimum>=5) & (minimum<15),
        'history_15plus':score & (minimum>=15),
        'pace_below65':score & (features['pace_mean']<65),
        'pace_65_72':score & (features['pace_mean']>=65) & (features['pace_mean']<=72),
        'pace_above72':score & (features['pace_mean']>72),
        'neutral':score & np.array([bool(g['neutral']) for g in rows]),
    }
    if uncertainty_cutoff is not None:
        u=features['rating_cov']
        index=u[:,0,0]/16+(u[:,1,1]+u[:,2,2])/.0196
        result['high_rating_uncertainty']=score & (index>=uncertainty_cutoff)
        result['lower_rating_uncertainty']=score & (index<uncertainty_cutoff)
    return result


def evaluate(rows,mean,covariance,mask):
    if not np.any(mask):return {'games':0},np.array([]),np.array([])
    y=np.array([[v if v is not None else 0 for v in g['points']] for g in rows])[mask]
    mu=mean[mask];cov=covariance[mask];out={};nlls=[];crpss=[]
    for name,vector in [('total',np.array([1.,1.])),('margin',np.array([1.,-1.]))]:
        actual=y@vector;pred=mu@vector;variance=np.einsum('i,nij,j->n',vector,cov,vector)
        if np.any(variance<=0):raise ValueError('Invalid outcome variance')
        sd=np.sqrt(variance)
        metric,nll,crps=scores(actual,pred,sd)
        e=pred-actual
        metric.update(bias=float(e.mean()),rmse=float(np.sqrt(np.mean(e**2))),
            standardized_error_mean=float(np.mean(e/sd)),standardized_error_second_moment=float(np.mean(e**2/variance)),
            residual_mse_over_mean_predicted_variance=float(np.mean(e**2)/np.mean(variance)),
            mean_sd=float(sd.mean()),rms_sd=float(np.sqrt(variance.mean())))
        out[name]=metric;nlls.append(nll);crpss.append(crps)
    errors=y-mu
    inverse=np.linalg.inv(cov)
    sign,logdet=np.linalg.slogdet(cov)
    if not np.all(sign>0):raise ValueError('Invalid bivariate density')
    bivariate=np.log(2*np.pi)+.5*logdet+.5*np.einsum('ni,nij,nj->n',errors,inverse,errors)
    out.update(games=len(y),mean_nll=float(np.mean(nlls)),mean_crps=float(np.mean(crpss)),
               bivariate_nll=float(bivariate.mean()))
    return out,np.mean(nlls,axis=0),np.mean(crpss,axis=0)
