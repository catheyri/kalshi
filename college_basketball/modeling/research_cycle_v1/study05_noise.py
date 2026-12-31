from common import *
from distributions import scores,paired_score_interval
from collections import defaultdict


def group(g):
    return (min(g['home_prior_games'],g['away_prior_games'])<5,g['strength_mismatch']>1.5,bool(g['neutral']))


def scales(games,season,kind,df=None):
    errors=np.array([(g['target']-g['baseline_prediction']) if g['target'] is not None else 0 for g in games])
    latent=np.array([g['latent_variance'] for g in games]);days=np.array([g['day'] for g in games]);valid=strict(games)
    indices=[i for i,g in enumerate(games) if g['season']==season];std=np.zeros(len(indices));byday=defaultdict(list)
    for pos,i in enumerate(indices):byday[games[i]['day']].append((pos,i))
    groups=[group(g) for g in games]
    for day,pairs in byday.items():
        past=valid&(days<=day-2);n=past.sum();variance=(np.sum(errors[past]**2)+100*16)/(n+100)
        noise=max(1.,(np.sum(errors[past]**2-latent[past])+100*16)/(n+100))
        for pos,i in pairs:
            v=16. if kind=='fixed' else variance
            if kind=='latent':v=noise+latent[i]
            elif kind=='context':
                match=past & np.array([gr==groups[i] for gr in groups]);v=(np.sum(errors[match]**2)+100*variance)/(match.sum()+100)
            if df:v*=(df-2)/df
            std[pos]=np.sqrt(v)
    return std


def distribution_study():
    out=RESULTS/'05_distributions'
    if out.exists():raise ValueError('Refuse overwrite')
    out.mkdir();games=load();specs=[('fixed_normal','fixed',None),('empirical_normal','global',None),('latent_normal','latent',None),('context_normal','context',None),('student5','global',5),('student8','global',8)]
    write(out/'manifest.json',{'created_at':now(),'candidates':specs,'selection':'Lowest 2025 strict continuous log-density loss',
        'games_sha256':sha(DATA/'games.json'),'code_hashes':{p.name:sha(p) for p in [Path(__file__),HERE/'common.py',HERE/'distributions.py']},
        'calibration':'Previous-only strict forecast errors, two-date lag; variance prior equivalent to 100 games at variance 16; context-cell precision 100 toward past global variance.',
        'distribution_scope':'Continuous approximation to half-integer reconstructed pace. Density scores compare models on the same measurement scale; not exact count probabilities.'})
    outputs={};arrays={};selected=None
    for season in [2025,2026]:
        sg=season_games(games,season);m=strict(sg);used=[g for g,k in zip(sg,m) if k];y=np.array([g['target'] or 0 for g in sg]);mu=np.array([g['baseline_prediction'] for g in sg]);rows={};score_rows={}
        for name,kind,df in specs:
            scale=scales(games,season,kind,df);metric,nll,crps=scores(y[m],mu[m],scale[m],df);rows[name]=metric;score_rows[name]=nll;arrays[str(season)+'_'+name]=scale
            rows[name]['early']=scores(y[m & np.array([min(g['home_prior_games'],g['away_prior_games'])<5 for g in sg])],mu[m & np.array([min(g['home_prior_games'],g['away_prior_games'])<5 for g in sg])],scale[m & np.array([min(g['home_prior_games'],g['away_prior_games'])<5 for g in sg])],df)[0]
        if season==2025:
            selected=min(rows,key=lambda k:rows[k]['nll']);write(out/'selection.json',{'locked_at':now(),'selected':selected,'models':rows})
        else:
            write(out/'comparison.json',{'selected':selected,'models':rows,'selected_minus_fixed_nll':paired_score_interval(used,score_rows[selected],score_rows['fixed_normal'])})
        outputs[season]=rows
    np.savez_compressed(DATA/'05_distribution_scales.npz',**arrays)
    print('05_distributions',selected,outputs[2026][selected],flush=True)


def label_audit():
    games=[g for g in load() if g['season']==2026 and g['target'] is not None]
    # Exact coarse covariate cells: calendar month x conference x neutral x early
    # x large adjusted mismatch. Standardize strict residuals to estimated mix.
    cells=defaultdict(lambda:defaultdict(list))
    for g in games:
        key=(g['date'][5:7],bool(g['conference']),bool(g['neutral']),min(g['home_prior_games'],g['away_prior_games'])<5,g['adjusted_mismatch']>1.5)
        cells[key][g['tier']].append(g['baseline_prediction']-g['target'])
    est=[];matched_strict=[];coverage=0;total=sum(g['tier']=='estimated' for g in games)
    for c in cells.values():
        if len(c['strict'])>=10 and len(c['estimated'])>=3:
            est.extend(c['estimated']);matched_strict.extend([float(np.mean(c['strict']))]*len(c['estimated']));coverage+=len(c['estimated'])
    out={'estimated_total':total,'estimated_in_supported_cells':coverage,'matched_estimated_bias':float(np.mean(est)),
         'standardized_strict_bias':float(np.mean(matched_strict)), 'matched_difference':float(np.mean(np.asarray(est)-matched_strict)),
         'unmatched':{tier:metrics([g['target'] for g in games if g['tier']==tier],[g['baseline_prediction'] for g in games if g['tier']==tier]) for tier in ['strict','estimated']},
         'meaning':'Associational label-lane audit; matching cannot distinguish measurement bias from missing context. No label correction applied.'}
    out['outliers']=[{k:g.get(k) for k in ['game_id','date','home_name','away_name','tier','target','baseline_prediction','special_foul_game','strict_ordering_status','corrections']} for g in sorted(games,key=lambda g:abs(g['target']-g['baseline_prediction']),reverse=True)[:20]]
    write(RESULTS/'05_distributions/label_audit.json',out);print('label_audit', {k:v for k,v in out.items() if k not in ['outliers','unmatched']},flush=True)

if __name__=='__main__':
    study_mean('05_observation_noise',[{'name':'baseline'},
       {'name':'huber1.5','options':{'robust':1.5}},{'name':'huber2.5','options':{'robust':2.5}},
       {'name':'context_noise0.5','options':{'noise':.5}},{'name':'context_noise1','options':{'noise':1.}}])
    distribution_study();label_audit()
