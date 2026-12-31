"""Joint score covariance with context and rating uncertainty counted once."""
from dataclasses import dataclass,asdict
from shared import np, CONFIG


@dataclass(frozen=True)
class VarianceConfig:
    context: bool
    pace_multiplier: float
    efficiency_multiplier: float

    def __post_init__(self):
        if self.pace_multiplier<0 or self.efficiency_multiplier<0:
            raise ValueError('Uncertainty multipliers must be nonnegative')

    @property
    def key(self):
        return f'ctx{int(self.context)}_p{self.pace_multiplier:g}_e{self.efficiency_multiplier:g}'

    def to_dict(self): return asdict(self)


def positive_covariance(cov):
    """Project only invalid matrices in fixed standardized component units."""
    scale=np.sqrt(CONFIG['prior_variances'])
    standardized=cov/scale[None,:,None]/scale[None,None,:]
    standardized=.5*(standardized+np.swapaxes(standardized,1,2))
    values,vectors=np.linalg.eigh(standardized)
    floor=CONFIG['standardized_eigenvalue_floor']
    modified=np.any(values<floor,axis=1)
    result=cov.copy()
    if modified.any():
        vals=np.maximum(values[modified],floor)
        vv=vectors[modified]
        fixed=(vv*vals[:,None,:])@np.swapaxes(vv,1,2)
        result[modified]=fixed*scale[None,:,None]*scale[None,None,:]
    return result,modified


def component_covariance(features,cfg):
    """Return predictive covariance = adjusted background + current ratings.

    The total-error prior is paired with current U before subtraction; its U
    cancels when added back. Past observations contribute their original
    pregame U, never a later retrospective posterior covariance.
    """
    mult=np.sqrt([cfg.pace_multiplier,cfg.efficiency_multiplier,cfg.efficiency_multiplier])
    scale=mult[None,:,None]*mult[None,None,:]
    u=features['rating_cov']*scale
    average_u=features['global_rating_past']*scale+features['global_prior_fraction'][:,None,None]*u
    background,projected=positive_covariance(features['global_total_cov']-average_u)
    context_floored=np.zeros(len(u),dtype=bool)
    if cfg.context:
        pace_average_u=cfg.pace_multiplier*(features['context_pace_rating_past']
            +features['context_pace_rating_self_weight']*features['rating_cov'][:,0,0])
        target=features['context_pace_total']-pace_average_u
        floor=CONFIG['standardized_eigenvalue_floor']*CONFIG['prior_variances'][0]
        context_floored=target<floor
        target=np.maximum(target,floor)
        ratio=np.sqrt(target/background[:,0,0])
        background[:,0,:]*=ratio[:,None]
        background[:,:,0]*=ratio[:,None]
    total=background+u
    total=.5*(total+np.swapaxes(total,1,2))
    if not np.isfinite(total).all() or np.linalg.eigvalsh(total).min()<=0:
        raise ValueError('Predictive covariance is not positive definite')
    return total,{'background_cov':background,'rating_cov':u,'subtracted_rating_cov':average_u,
                 'background_projected':projected,'context_variance_floored':context_floored}


def propagate_scores(pace,ppp,component_cov):
    """Exact covariance of Gaussian products, for a fixed-center score model."""
    n=np.asarray(pace);p=np.asarray(ppp);c=component_cov
    cross=c[:,0,1:];v=c[:,0,0]
    linear=(n[:,None,None]**2*c[:,1:,1:]+v[:,None,None]*p[:,:,None]*p[:,None,:]
            +n[:,None,None]*(p[:,:,None]*cross[:,None,:]+cross[:,:,None]*p[:,None,:]))
    quadratic=v[:,None,None]*c[:,1:,1:]+cross[:,:,None]*cross[:,None,:]
    return linear+quadratic,quadratic


def predict_distribution(features,cfg):
    c,details=component_covariance(features,cfg)
    covariance,quadratic=propagate_scores(features['pace_mean'],features['ppp_mean'],c)
    jac=np.zeros((len(c),2,3));jac[:,:,0]=features['ppp_mean']
    jac[:,0,1]=features['pace_mean'];jac[:,1,2]=features['pace_mean']
    transpose=np.swapaxes(jac,1,2)
    details.update(component_cov=c,
        score_background_linear=jac@details['background_cov']@transpose,
        score_rating_linear=jac@details['rating_cov']@transpose,
        score_product_quadratic=quadratic)
    # Product covariance changes are centered to preserve the frozen score mean.
    return features['score_mean'].copy(),covariance,details


def sample_scores(mean,covariance,draws=10000,seed=20261230):
    """Continuous regulation score draws; no rounding, overtime or market logic."""
    mean=np.asarray(mean);covariance=np.asarray(covariance)
    if mean.shape!=(2,) or covariance.shape!=(2,2) or draws<=0:
        raise ValueError('Expected one game, two teams and a positive draw count')
    if not np.isfinite(mean).all() or not np.isfinite(covariance).all() or not np.allclose(covariance,covariance.T):
        raise ValueError('Invalid score distribution')
    factor=np.linalg.cholesky(covariance)
    return mean+np.random.default_rng(seed).normal(size=(draws,2))@factor.T
