"""Proper continuous forecast scores; quantile approximation used only for t CRPS."""
from common import *
from scipy.stats import norm, t


def scores(y,mean,scale,df=None):
    y,mean,scale=np.asarray(y),np.asarray(mean),np.asarray(scale)
    if np.any(scale<=0):raise ValueError('Nonpositive predictive scale')
    z=(y-mean)/scale;dist=norm if df is None else t(df)
    nll=-dist.logpdf(z)+np.log(scale)
    if df is None:crps=scale*(z*(2*norm.cdf(z)-1)+2*norm.pdf(z)-1/np.sqrt(np.pi))
    else:
        # Midpoint quantile quadrature, 1024 deterministic draws. Its Gaussian
        # analogue is checked against the analytic CRPS in the tests.
        q=dist.ppf((np.arange(1024)+.5)/1024)
        crps=scale*(np.mean(abs(z[:,None]-q),axis=1)-np.sum((2*np.arange(1024)+1-1024)*q)/1024**2)
    out={'games':len(y),'nll':float(np.mean(nll)),'crps':float(np.mean(crps)),
         'pit_mean':float(np.mean(dist.cdf(z))), 'pit_histogram':np.histogram(dist.cdf(z),bins=np.linspace(0,1,11))[0].tolist()}
    for level in [.5,.8,.9,.95]:
        q=dist.ppf((1+level)/2);out['coverage_'+str(int(level*100))]=float(np.mean(abs(z)<=q));out['width_'+str(int(level*100))]=float(np.mean(2*q*scale))
    return out,nll,crps


def paired_score_interval(games,a,b):
    blocks={}
    for g,v in zip(games,np.asarray(a)-np.asarray(b)):blocks.setdefault((g['day']+3)//7,[]).append(float(v))
    sums=np.array([sum(v) for v in blocks.values()]);sizes=np.array([len(v) for v in blocks.values()]);rng=np.random.default_rng(20261230)
    ii=rng.integers(len(sums),size=(2000,len(sums)));values=sums[ii].sum(axis=1)/sizes[ii].sum(axis=1)
    return {'difference':float(sums.sum()/sizes.sum()),'low':float(np.quantile(values,.025)),'high':float(np.quantile(values,.975)),'weeks':len(sums)}
