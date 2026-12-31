"""Opponent-adjusted weighted ridge pace model; all units are possessions/game."""
from dataclasses import dataclass, asdict
import math

import numpy as np
from scipy.linalg import cho_factor, cho_solve

OBSERVATION_LAG_DAYS = 2  # Prior UTC date may still be playing at today's midnight.

@dataclass(frozen=True)
class Config:
    half_life: float | None
    shrinkage: float
    carryover: float
    variant: str = 'team'
    lane: str = 'strict'

    @property
    def key(self):
        return f'{self.lane}_{self.variant}_h{self.half_life or "flat"}_l{self.shrinkage}_r{self.carryover}'

    def to_dict(self):
        return asdict(self)


FEATURES = {
    'team': [],
    'calendar': ['conference','season_progress','neutral','strength_mismatch'],
    'rotation': ['conference','season_progress','neutral','strength_mismatch','rotation_change','rotation_missing'],
}


def ridge_solve(gram, rhs, prior, penalty):
    """Solve sum w(y-Xb)^2 + sum penalty*(b-prior)^2, including baseline prior."""
    if np.any(penalty <= 0):
        raise ValueError('Positive penalties required for identified, finite cold starts')
    a = gram.copy()
    a.flat[::len(a)+1] += penalty
    return cho_solve(cho_factor(a,lower=True,check_finite=False), rhs+penalty*prior,check_finite=False)


class PaceExperiment:
    def __init__(self, games, baseline=70., baseline_penalty=20., context_penalty=20.):
        self.games = sorted(games,key=lambda g:(g['season'],g['day'],g['game_id']))
        # The identity vocabulary contains no game outcomes; new teams retain their prior.
        self.teams = sorted({g[k] for g in games for k in ['home_id','away_id']})
        self.index = {t:i+1 for i,t in enumerate(self.teams)}
        self.baseline=baseline
        self.baseline_penalty=baseline_penalty
        self.context_penalty=context_penalty
        self.cache={}
        self.end_cache={}

    def prepared(self, season, variant, lane):
        key=(season,variant,lane)
        if key in self.cache:
            return self.cache[key]
        games=[g for g in self.games if g['season']==season]
        nteams=len(self.teams)
        x=np.zeros((len(games),1+nteams+len(FEATURES[variant])))
        y=np.array([g['target'] if g['target'] is not None else 0. for g in games])
        w=np.array([g['reliability_weight'] if g['target'] is not None and
                    (lane=='combined' or g['tier']=='strict') else 0. for g in games])
        for i,g in enumerate(games):
            x[i,0]=1
            x[i,self.index[g['home_id']]]=1
            x[i,self.index[g['away_id']]]=1
            x[i,1+nteams:]=[g[f] for f in FEATURES[variant]]
        days=[]
        for day in sorted({g['day'] for g in games}):
            ids=np.array([i for i,g in enumerate(games) if g['day']==day])
            xx=x[ids]; ww=w[ids]
            # Sparse game rows; compact day factors avoid a dense matrix per date.
            days.append((day,ids,xx,ww,y[ids]))
        out={'games':games,'x':x,'y':y,'w':w,'days':days}
        self.cache[key]=out
        return out

    def prior(self,season,cfg):
        p=1+len(self.teams)+len(FEATURES[cfg.variant])
        prior=np.zeros(p);prior[0]=self.baseline
        if any(g['season']==season-1 for g in self.games):
            previous=self.end_fit(season-1,cfg)
            prior=previous.copy()
            prior[1:1+len(self.teams)] *= cfg.carryover
        penalty=np.full(p,cfg.shrinkage)
        penalty[0]=self.baseline_penalty
        penalty[1+len(self.teams):]=self.context_penalty
        return prior,penalty

    def end_fit(self,season,cfg):
        # Flat previous-season fits isolate within-season decay from prior construction.
        key=(season,cfg.shrinkage,cfg.carryover,cfg.variant,cfg.lane)
        if key not in self.end_cache:
            d=self.prepared(season,cfg.variant,cfg.lane)
            prior,penalty=self.prior(season,cfg)
            x,y,w=d['x'],d['y'],d['w']
            self.end_cache[key]=ridge_solve(x.T@(w[:,None]*x),x.T@(w*y),prior,penalty)
        return self.end_cache[key]

    def replay(self,season,cfg,details=False):
        d=self.prepared(season,cfg.variant,cfg.lane)
        prior,penalty=self.prior(season,cfg)
        p=len(prior);gram=np.zeros((p,p));rhs=np.zeros(p)
        pred=np.empty(len(d['games']));detail=[];last_day=None;available=0
        for day,ids,x,w,y in d['days']:
            if last_day is not None and cfg.half_life is not None:
                decay=2**(-(day-last_day)/cfg.half_life)
                gram*=decay;rhs*=decay
            while available<len(d['days']) and d['days'][available][0]<=day-OBSERVATION_LAG_DAYS:
                source_day,_,xx,ww,yy=d['days'][available]
                factor=1. if cfg.half_life is None else 2**(-(day-source_day)/cfg.half_life)
                gram+=xx.T@((ww*factor)[:,None]*xx);rhs+=xx.T@(ww*factor*yy)
                available+=1
            coef=ridge_solve(gram,rhs,prior,penalty)
            pred[ids]=x@coef
            if details:
                for i in ids:
                    g=d['games'][i];a=self.index[g['home_id']];b=self.index[g['away_id']]
                    detail.append({'game_id':g['game_id'],'prediction':float(pred[i]),'baseline':float(coef[0]),
                                   'home_effect':float(coef[a]),'away_effect':float(coef[b]),
                                   'home_weighted_games':float(gram[a,a]),'away_weighted_games':float(gram[b,b]),
                                   'context_effect':float(pred[i]-coef[0]-coef[a]-coef[b])})
            last_day=day
        return pred,detail

    def fit_at(self,season,day,cfg):
        d=self.prepared(season,cfg.variant,cfg.lane)
        prior,penalty=self.prior(season,cfg)
        ages=np.array([day-g['day'] for g in d['games']])
        w=d['w']*(ages>=OBSERVATION_LAG_DAYS)
        if cfg.half_life is not None:w=w*2.**(-np.maximum(ages,0)/cfg.half_life)
        x,y=d['x'],d['y']
        return ridge_solve(x.T@(w[:,None]*x),x.T@(w*y),prior,penalty)


def metrics(y,p):
    y=np.asarray(y,dtype=float);p=np.asarray(p,dtype=float)
    if len(y)==0:return {'games':0,'mae':None,'rmse':None,'bias':None}
    e=p-y
    return {'games':len(y),'mae':float(np.abs(e).mean()),'rmse':float(np.sqrt((e*e).mean())),
            'bias':float(e.mean())}


def paired_interval(games,p_a,p_b,replicates=2000,seed=20261230):
    """Difference in MAE (A minus B); resample whole UTC calendar-week blocks."""
    selected=[i for i,g in enumerate(games) if g['tier']=='strict' and g['target'] is not None]
    if not selected:return {'difference':None,'low':None,'high':None,'weeks':0}
    blocks={}
    for i in selected:
        g=games[i];week=(g['day']+3)//7  # Monday aligned to Unix epoch Thursday.
        delta=abs(p_a[i]-g['target'])-abs(p_b[i]-g['target'])
        blocks.setdefault(week,[]).append(delta)
    sums=np.array([sum(v) for v in blocks.values()]);sizes=np.array([len(v) for v in blocks.values()])
    rng=np.random.default_rng(seed)
    samples=rng.integers(0,len(sums),(replicates,len(sums)))
    differences=sums[samples].sum(axis=1)/sizes[samples].sum(axis=1)
    return {'difference':float(sums.sum()/sizes.sum()),'low':float(np.quantile(differences,.025)),
            'high':float(np.quantile(differences,.975)),'weeks':len(sums)}
