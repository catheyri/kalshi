from common import *
from distributions import scores,paired_score_interval


def product_moments(n,ppp,cov):
    """Exact first two moments of shared Gaussian N times two Gaussian PPPs.

    Returned Gaussian distribution is a moment-matched approximation, not the
    exact product-normal density. Covariance inputs refer to zero-mean errors.
    """
    ppp=np.asarray(ppp);v=cov[0,0];cross=cov[0,1:]
    mean=n*ppp+cross
    variance=(n*n*cov[1:,1:]+v*np.outer(ppp,ppp)
              +n*(np.outer(ppp,cross)+np.outer(cross,ppp))
              +v*cov[1:,1:]+np.outer(cross,cross))
    return mean,variance


def panel():
    games=load();lookup={g['game_id']:g for g in games};effroot=ROOT/'data/modeling/efficiency_v0'
    eg=json.loads((effroot/'games.json').read_text());eg={g['game_id']:g for g in eg}
    selection=MODEL/'efficiency/results/v0/selection.json';key=json.loads(selection.read_text())['selected']['key']
    rows=[];inputs={str(selection.relative_to(ROOT)):sha(selection),str((effroot/'games.json').relative_to(ROOT)):sha(effroot/'games.json'),str((DATA/'games.json').relative_to(ROOT)):sha(DATA/'games.json')}
    for stage,season in [('validation',2025),('test',2026)]:
        path=effroot/(stage+'_predictions.npz');z=np.load(path,allow_pickle=False);inputs[str(path.relative_to(ROOT))]=sha(path)
        assert set(z['game_ids'])=={g['game_id'] for g in games if g['season']==season}
        for gid,ppp in zip(z['game_ids'],z[key]):
            g=lookup[str(gid)];e=eg[str(gid)]
            assert str(g['home_id'])==e['home_id'] and str(g['away_id'])==e['away_id'] and g['day']==e['day']
            points=[e[s+'_points'] for s in ['home','away']];poss=[e[s+'_possessions'] for s in ['home','away']]
            if e['eligible']:assert abs(sum(poss)/2-g['target'])<1e-9
            rows.append({**g,'ppp':ppp.tolist(),'points':points,'own_poss':poss,'eff_eligible':e['eligible'],
                         'score_eligible':all(v is not None for v in points)})
    return sorted(rows,key=lambda g:(g['day'],g['game_id'])),inputs,key


def forecasts(rows,season,kind,alpha=1.):
    days=np.array([g['day'] for g in rows]);n=np.array([g['baseline_prediction'] for g in rows]);ppp=np.array([g['ppp'] for g in rows]);plugin=n[:,None]*ppp
    points=np.array([[v if v is not None else np.nan for v in g['points']] for g in rows]);score_valid=np.array([g['score_eligible'] for g in rows]);components=np.zeros((len(rows),3));strict_valid=np.array([g['tier']=='strict' and g['eff_eligible'] and g['score_eligible'] for g in rows])
    for i,g in enumerate(rows):
        if strict_valid[i]:components[i]=[g['target']-n[i],g['points'][0]/g['own_poss'][0]-ppp[i,0],g['points'][1]/g['own_poss'][1]-ppp[i,1]]
    residual=np.nan_to_num(points-plugin);prior=np.diag([16.,.14**2,.14**2]);_,score_prior=product_moments(70.,[1.05,1.05],prior)
    ids=np.array([i for i,g in enumerate(rows) if g['season']==season]);mean=np.zeros((len(ids),2));cov=np.zeros((len(ids),2,2));audit=[]
    for day in np.unique(days[ids]):
        past=strict_valid&(days<=day-2);c=(components[past].T@components[past]+100*prior)/(past.sum()+100)
        take=np.flatnonzero(days[ids]==day)
        if kind.startswith('direct'):
            used=(score_valid if kind=='direct_all' else strict_valid)&(days<=day-2)
            cc=(residual[used].T@residual[used]+100*score_prior)/(used.sum()+100)
            if kind=='direct_diagonal':cc=np.diag(np.diag(cc))
            mean[take]=plugin[ids[take]];cov[take]=cc
        else:
            c=alpha*c+(1-alpha)*np.diag(np.diag(c))
            for k in take:mean[k],cov[k]=product_moments(n[ids[k]],ppp[ids[k]],c)
        assert np.all(np.linalg.eigvalsh(cov[take])>0)
        audit.append({'day':int(day),'latest_allowed_source_day':int(day-2),'strict_calibration_games':int(past.sum())})
    return mean,cov,audit


def score_output(rows,mean,cov,mask):
    y=np.array([[v if v is not None else 0 for v in g['points']] for g in rows]);out={};loss={}
    for name,vector in [('total',np.array([1.,1.])),('margin',np.array([1.,-1.]))]:
        actual=y@vector;mu=mean@vector;std=np.sqrt(np.einsum('i,nij,j->n',vector,cov,vector))
        m,nll,crps=scores(actual[mask],mu[mask],std[mask]);m['point']=metrics(actual[mask],mu[mask]);out[name]=m;loss[name]=nll
    out['mean_nll']=(out['total']['nll']+out['margin']['nll'])/2
    return out,(loss['total']+loss['margin'])/2


if __name__=='__main__':
    out=RESULTS/'07_joint'
    if out.exists():raise ValueError('Refuse overwrite')
    out.mkdir();rows,inputs,effkey=panel();specs=[('components_independent','component',0.),('components_half_joint','component',.5),('components_joint','component',1.),('score_diagonal','direct_diagonal',1.),('score_joint_strict','direct_strict',1.),('score_joint_all','direct_all',1.)]
    write(out/'manifest.json',{'created_at':now(),'efficiency_model':effkey,'inputs':inputs,'candidates':specs,
        'selection':'Lowest average 2025 total/margin negative log density on all reconciled regulation scores',
        'calibration':'Previous-only two-date lag, begins 2025 with a 100-game prior. Components use strict exposure games; score benchmarks distinguish strict-only and all-score training.',
        'code_hashes':{p.name:sha(p) for p in [Path(__file__),HERE/'common.py',HERE/'distributions.py']},
        'scope':'Continuous moment-matched Gaussian regulation score distributions; no overtime or market execution.'})
    selected=None;arrays={}
    for season in [2025,2026]:
        sg=season_games(rows,season);mask=np.array([g['score_eligible'] for g in sg]);ss=strict(sg)&np.array([g['eff_eligible'] for g in sg])&mask;models={};losses={};audits={}
        for name,kind,alpha in specs:
            mean,cov,audit=forecasts(rows,season,kind,alpha);a,loss=score_output(sg,mean,cov,mask);b,_=score_output(sg,mean,cov,ss);models[name]={'all_scores':a,'strict_exposure':b};losses[name]=loss;audits[name]=audit
            arrays[f'{season}_{name}_mean']=mean;arrays[f'{season}_{name}_cov']=cov
        if season==2025:
            selected=min(models,key=lambda k:models[k]['all_scores']['mean_nll']);write(out/'selection.json',{'locked_at':now(),'selected':selected,'models':models})
        else:
            used=[g for g,k in zip(sg,mask) if k]
            write(out/'comparison.json',{'selected':selected,'models':models,
                'selected_minus_independent_nll':paired_score_interval(used,losses[selected],losses['components_independent']),
                'joint_components_minus_independent_nll':paired_score_interval(used,losses['components_joint'],losses['components_independent']),
                'score_eligible_without_strict_exposure':int((mask&~ss).sum())})
        write(out/f'{season}_temporal_audit.json',audits)
    diagnostics={}
    for season in [2025,2026]:
        diagnostics[str(season)]={}
        for tier in ['strict','estimated']:
            sg=[g for g in rows if g['season']==season and g['tier']==tier and g['eff_eligible'] and g['score_eligible']]
            residual=np.array([[g['target']-g['baseline_prediction']]+[g['points'][i]/g['own_poss'][i]-g['ppp'][i] for i in [0,1]] for g in sg]);score_res=np.array([np.array(g['points'])-g['baseline_prediction']*np.array(g['ppp']) for g in sg])
            diagnostics[str(season)][tier]={'games':len(sg),'component_error_correlation':np.corrcoef(residual.T).tolist(),'score_error_correlation':np.corrcoef(score_res.T).tolist(),'mean_absolute_team_possession_difference':float(np.mean([abs(g['own_poss'][0]-g['own_poss'][1]) for g in sg]))}
    write(out/'dependence_audit.json',diagnostics);np.savez_compressed(DATA/'07_joint.npz',**arrays)
    print('07_joint',selected,models[selected]['all_scores'],flush=True)
