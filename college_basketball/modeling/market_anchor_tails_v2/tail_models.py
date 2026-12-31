"""Matched-moment marginal calibration with legal integer outcome support."""
from experiment import *
from collections import Counter
from scipy import stats,optimize

FAMILIES=["native","normal","student_t","skew_normal"]
QUANTILES=[.01,.05,.10,.90,.95,.99]


def shape_constants(a):
    delta=a/np.sqrt(1+a*a)
    return delta*np.sqrt(2/np.pi),np.sqrt(1-2*delta*delta/np.pi)


def weighted_fit(rows):
    out={}
    for ph in PHASES:
        rr=[r for r in rows if r["phase"]==ph]
        counts=Counter(r["game_id"]for r in rr)
        weights=np.array([1/counts[r["game_id"]]for r in rr]);weights/=weights.sum()
        z=np.array([(r["actual"]-r["mean"])/r["sd"]for r in rr])
        center=float(np.sum(weights*z));scale=float(np.sqrt(np.sum(weights*(z-center)**2)))
        assert scale>1e-6 and len(counts)>50,(ph,len(counts),scale)
        u=(z-center)/scale
        def t_loss(df):
            s=np.sqrt((df-2)/df)
            return -float(np.sum(weights*(stats.t.logpdf(u/s,df)-np.log(s))))
        fitted=optimize.minimize_scalar(t_loss,bounds=(2.2,80),method="bounded")
        df=min([2.2,80,float(fitted.x)],key=t_loss)
        def skew_loss(a):
            m,s=shape_constants(a)
            return -float(np.sum(weights*(stats.skewnorm.logpdf(m+s*u,a)+np.log(s))))
        grid=[-12.,-6.,-3.,-1.,0.,1.,3.,6.,12.]
        best=min(range(len(grid)),key=lambda i:skew_loss(grid[i]))
        lo,hi=grid[max(0,best-1)],grid[min(len(grid)-1,best+1)]
        fitted_skew=optimize.minimize_scalar(skew_loss,bounds=(lo,hi),method="bounded")
        a=min(grid+[float(fitted_skew.x)],key=skew_loss)
        out[ph]=dict(location=center,scale=scale,df=float(df),skew=float(a),games=len(counts),states=len(rr))
    return out


def base_cdf(x,mean,sd,family,p):
    z=(np.asarray(x)-mean)/sd
    if family=="normal":return stats.norm.cdf(z)
    if family=="student_t":return stats.t.cdf(z/np.sqrt((p["df"]-2)/p["df"]),p["df"])
    m,s=shape_constants(p["skew"])
    return stats.skewnorm.cdf(m+s*z,p["skew"])


def base_ppf(u,mean,sd,family,p):
    if family=="normal":z=stats.norm.ppf(u)
    elif family=="student_t":z=stats.t.ppf(u,p["df"])*np.sqrt((p["df"]-2)/p["df"])
    else:
        m,s=shape_constants(p["skew"]);z=(stats.skewnorm.ppf(u,p["skew"])-m)/s
    return mean+sd*z


def calibrated_cdf(lines,row,family,p):
    mean=row["mean"]+row["sd"]*p["location"];sd=row["sd"]*p["scale"]
    boundaries=np.floor(np.asarray(lines))+0.5
    raw=base_cdf(boundaries,mean,sd,family,p)
    if row["target"]=="total":
        lower=base_cdf(row["observed_total"]-.5,mean,sd,family,p)
        assert lower<1-1e-12
        result=np.where(boundaries<row["observed_total"],0.,(raw-lower)/(1-lower))
    else:
        pzero=base_cdf(.5,mean,sd,family,p)-base_cdf(-.5,mean,sd,family,p)
        assert pzero<1-1e-12
        result=(raw-np.where(boundaries>=.5,pzero,0.))/(1-pzero)
    return np.clip(result,0.,1.)


def calibrated_quantiles(row,family,p,n=512):
    mean=row["mean"]+row["sd"]*p["location"];sd=row["sd"]*p["scale"]
    u=(np.arange(n)+.5)/n
    if row["target"]=="total":
        low=base_cdf(row["observed_total"]-.5,mean,sd,family,p)
        q=base_ppf(low+(1-low)*u,mean,sd,family,p)
    else:
        low=base_cdf(-.5,mean,sd,family,p);high=base_cdf(.5,mean,sd,family,p);mass=high-low
        q=base_ppf(u*(1-mass)+np.where(u>=low/(1-mass),mass,0.),mean,sd,family,p)
    values=np.floor(q+.5)
    assert np.isfinite(values).all()
    if row["target"]=="total":assert np.all(values>=row["observed_total"])
    else:assert not np.any(values==0)
    return values


def score(row,family,params=None,complete=True):
    native=row["native"] if family=="native"else row["incumbent"] if family=="incumbent"else None
    if native is not None:
        probs=np.array(native["tail_probability"])
    else:
        p=params[row["phase"]]
        cdf=calibrated_cdf(row["thresholds"],row,family,p)
        probs=np.concatenate([cdf[:3],1-cdf[3:]])
    y=np.array(row["tail_outcomes"])
    clipped=np.clip(probs,.5/2048,1-.5/2048)
    result=dict(tail_brier=float(np.mean((probs-y)**2)),
        tail1_brier=float(np.mean((probs[[0,5]]-y[[0,5]])**2)),
        tail_logloss=float(np.mean(-y*np.log(clipped)-(1-y)*np.log(1-clipped))))
    for j,q in enumerate([1,5,10,90,95,99]):
        result[f"tail{q}_probability"]=float(probs[j]);result[f"tail{q}_outcome"]=float(y[j])
        result[f"tail{q}_bias"]=float(probs[j]-y[j])
    if not complete:return result
    if native is not None:
        result.update({k:native[k]for k in ["crps","mean","bias","mae"]})
    else:
        values=calibrated_quantiles(row,family,p)
        result.update(crps=crps(values,row["actual"]),mean=float(values.mean()),bias=float(values.mean()-row["actual"]),mae=float(abs(values.mean()-row["actual"])))
    if row.get("line") is not None:
        line=row["line"]
        if native is not None:prob=native["line_probability"]
        elif line["side"]==1:prob=1-float(calibrated_cdf(line["strike"],row,family,p))
        else:prob=float(calibrated_cdf(-line["strike"],row,family,p))
        result["line_probability"]=prob;result["line_brier"]=(prob-line["outcome"])**2
    if row["target"]=="margin":
        prob=native["win_probability"] if native is not None else 1-float(calibrated_cdf(0,row,family,p))
        result["win_probability"]=prob;result["win_brier"]=(prob-int(row["actual"]>0))**2
    return result
