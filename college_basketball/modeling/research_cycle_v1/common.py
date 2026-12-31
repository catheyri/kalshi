"""Isolated research utilities; original releases are imported, never edited."""
import os
for name in ['OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS']:
    os.environ[name] = '1'
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
MODEL = HERE.parent
ROOT = MODEL.parent
sys.path.insert(0, str(MODEL))
sys.path.insert(0, str(MODEL / 'drift_v1'))
from pace import FEATURES, Config, PaceExperiment, metrics, paired_interval
from drift import DriftConfig, DriftExperiment
from run_experiment import source_contract
DATA = ROOT / 'data/modeling/research_cycle_v1'
RESULTS = MODEL / 'results/research_cycle_v1'
BASE = list(FEATURES['rotation'])


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''): h.update(block)
    return h.hexdigest()


def write(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def now(): return datetime.now(timezone.utc).isoformat()


def load():
    return json.loads((DATA / 'games.json').read_text())


def season_games(games, season): return [g for g in games if g['season'] == season]


def strict(games):
    return np.array([g['tier'] == 'strict' and g['target'] is not None for g in games])


def evaluate(games, pred, extra=None):
    mask = strict(games)
    if extra is not None: mask &= np.asarray(extra)
    y = np.array([g['target'] or 0 for g in games])
    return metrics(y[mask], np.asarray(pred)[mask])


def slices(games, pred):
    return {name: evaluate(games, pred, mask) for name, mask in {
        'first_five_either_team': [min(g['home_prior_games'],g['away_prior_games']) < 5 for g in games],
        'both_15plus': [min(g['home_prior_games'],g['away_prior_games']) >= 15 for g in games],
        'conference': [bool(g['conference']) for g in games],
        'nonconference': [not g['conference'] for g in games],
        'november': [g['date'][5:7] == '11' for g in games],
        'january': [g['date'][5:7] == '01' for g in games],
        'march_april': [g['date'][5:7] in ['03','04'] for g in games],
        'rotation_high': [g['rotation_missing'] == 0 and g['rotation_change'] > .12 for g in games],
        'rotation_low': [g['rotation_missing'] == 0 and g['rotation_change'] <= .12 for g in games],
    }.items()}


def register(name, features):
    key = 'research_' + name
    FEATURES[key] = list(features)
    return key


class ResearchFilter(DriftExperiment):
    """Experimental robust/heteroskedastic updates and rotation-conditioned process noise.

    Q uses only the lagged rotation feature on the last assimilated game. OU
    transitions operate in source-event time and also project to forecast time.
    These options are approximate research models, not released predictors.
    """
    def __init__(self, games, coach_mix=0., robust=None, noise=None, rotation_q=0., ou_days=None, baseline=70.):
        super().__init__(games, baseline=baseline)
        self.coach_mix, self.robust, self.noise = coach_mix, robust, noise
        self.rotation_q, self.ou_days = rotation_q, ou_days
        self.coaches = json.loads((HERE / 'coach_sources.json').read_text())['rows'] if coach_mix else []

    def initialize(self, season, cfg):
        data, mean, cov, day, nstatic = super().initialize(season, cfg)
        if self.coach_mix:
            for row in self.coaches:
                if row['season'] != season: continue
                a, b = self.static.index.get(row['team_id']), self.static.index.get(row['previous_team_id'])
                if a and b: mean[a] = (1-self.coach_mix)*mean[a] + self.coach_mix*mean[b]
        self.q_scale = np.ones(len(self.teams))
        return data, mean, cov, day, nstatic

    def transition(self, mean, covariance, elapsed, nstatic, cfg):
        if elapsed < 0: raise ValueError('Backwards filter transition')
        q = cfg.monthly_std**2 / 30 * self.q_scale
        if self.ou_days:
            f = np.exp(-elapsed / self.ou_days)
            mean[nstatic:] *= f
            covariance[nstatic:, :] *= f
            covariance[:, nstatic:] *= f
            variance = q * self.ou_days / 2 * (1-f*f)
        else: variance = q * elapsed
        dynamic = np.arange(nstatic, len(mean))
        covariance[dynamic, dynamic] += variance

    def replay(self, season, cfg, details=False, trace=False, finish_day=None):
        data, mean, cov, state_day, nstatic = self.initialize(season, cfg)
        home, away = self.indices(data['games'])
        available = 0; pred = np.empty(len(data['games'])); records=[]; snapshots=[]
        self.clipped = 0; self.updated = 0
        for day, ids, x, _, _ in data['days']:
            while available < len(data['days']) and data['days'][available][0] <= day-2:
                source_day, source_ids, xx, ww, yy = data['days'][available]
                valid = ww > 0
                if valid.any():
                    self.transition(mean, cov, source_day-state_day, nstatic, cfg)
                    ii = source_ids[valid]; w=ww[valid].copy()
                    if self.noise:
                        early=np.array([min(data['games'][i]['home_prior_games'],data['games'][i]['away_prior_games'])<5 for i in ii])
                        mismatch=np.array([data['games'][i]['strength_mismatch']>1.5 for i in ii])
                        w /= 1+self.noise*(early.astype(float)+mismatch.astype(float))
                    if self.robust:
                        cross=self.cross_covariance(cov,xx[valid],home[ii],away[ii],nstatic)
                        variance=np.diag(self.project(cross,xx[valid],home[ii],away[ii],nstatic))+cfg.observation_std**2/w
                        error=yy[valid]-self.predict_mean(xx[valid],home[ii],away[ii],mean,nstatic)
                        factor=np.minimum(1.,self.robust*np.sqrt(variance)/np.maximum(abs(error),1e-12))
                        self.clipped+=int((factor<1).sum());w*=factor
                    self.update(mean,cov,xx[valid],home[ii],away[ii],yy[valid],w,nstatic,cfg)
                    self.updated+=len(ii)
                    if self.rotation_q:
                        for i in ii:
                            for side in ['home','away']:
                                change=data['games'][i][side+'_rotation_change']
                                self.q_scale[self.static.index[data['games'][i][side+'_id']]-1] = 1+self.rotation_q*(change or 0)
                    state_day=source_day
                available+=1
            fm=mean.copy() if self.ou_days else mean
            if self.ou_days: fm[nstatic:]*=np.exp(-(day-state_day)/self.ou_days)
            pred[ids]=self.predict_mean(x,home[ids],away[ids],fm,nstatic)
            if details:
                fc=cov.copy(); mm=mean.copy(); self.transition(mm,fc,day-state_day,nstatic,cfg)
                cross=self.cross_covariance(fc,x,home[ids],away[ids],nstatic)
                vv=np.diag(self.project(cross,x,home[ids],away[ids],nstatic))
                for pos,i in enumerate(ids):
                    a,b=home[i],away[i]
                    records.append({'game_id':data['games'][i]['game_id'],'prediction':float(pred[i]),
                        'home_effect':float(fm[a]+fm[nstatic+a-1]),'away_effect':float(fm[b]+fm[nstatic+b-1]),
                        'conditional_mean_std':float(np.sqrt(max(0,vv[pos]))),
                        'home_drift':float(fm[nstatic+a-1]),'away_drift':float(fm[nstatic+b-1])})
            if trace: snapshots.append({'day':day,'mean':fm.tolist()})
        return pred,records,snapshots,{'mean':mean,'covariance':cov,'day':state_day,'nstatic':nstatic,
                                    'clipped':self.clipped,'updated':self.updated}


def run_variant(games, season, spec):
    features=spec.get('features',BASE)
    variant=register(spec['name'],features)
    cfg=DriftConfig(spec.get('monthly_std',1.),spec.get('shrinkage',5.),spec.get('carryover',.5),variant)
    exp=ResearchFilter(games,**spec.get('options',{}))
    return exp.replay(season,cfg)


def study_mean(number, candidates, objective='all', cohort=None):
    """Freeze candidate list and 2025 selection before computing 2026 candidates."""
    games=load(); out=RESULTS/number
    if out.exists(): raise ValueError('Refuse to overwrite completed study '+number)
    out.mkdir(parents=True)
    manifest={'created_at':now(),'candidates':candidates,'objective':objective,
        'games_sha256':sha(DATA/'games.json'),'baseline_sha256':sha(DATA/'baseline.npz'),
        'code_hashes':{p.name:sha(p) for p in HERE.glob('*.py')},
        'evaluation':'2025 selection; 2026 already-inspected development comparison'}
    write(out/'manifest.json',manifest)
    base=np.load(DATA/'baseline.npz'); val=season_games(games,2025); test=season_games(games,2026)
    grid=[]; vp={}
    for spec in candidates:
        p,_,_,state=run_variant(games,2025,spec);vp[spec['name']]=p
        m=[min(g['home_prior_games'],g['away_prior_games'])<5 for g in val] if objective=='early' else None
        if cohort is not None: m=cohort(val)
        grid.append({'name':spec['name'],'overall':evaluate(val,p),'objective':evaluate(val,p,m),
                     'slices':slices(val,p),'updates':{k:state[k] for k in ['clipped','updated']}})
    selected=min(grid,key=lambda r:(r['objective']['mae'],r['overall']['mae']))['name']
    write(out/'selection.json',{'locked_at':now(),'selected':selected,'grid':grid})
    # All listed candidates are ablations; selection does not use their 2026 ranking.
    result={}; pp={}
    for spec in candidates:
        p,_,_,state=run_variant(games,2026,spec);pp[spec['name']]=p
        result[spec['name']]={'overall':evaluate(test,p),'slices':slices(test,p),
            'minus_baseline':paired_interval(test,p,base['p2026']),
            'updates':{k:state[k] for k in ['clipped','updated']}}
        if cohort is not None: result[spec['name']]['cohort']=evaluate(test,p,cohort(test))
    write(out/'comparison.json',{'selected':selected,'models':result,'baseline':evaluate(test,base['p2026'])})
    np.savez_compressed(DATA/(number+'.npz'),**{'v_'+k:v for k,v in vp.items()},**{'t_'+k:v for k,v in pp.items()})
    print(number,selected,result[selected]['overall'],result[selected]['minus_baseline'],flush=True)
    return selected,result
