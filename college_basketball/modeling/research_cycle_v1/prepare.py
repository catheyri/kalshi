"""Build a frozen, lagged research panel from certified counts and archived boxes."""
from common import *
from collections import defaultdict
from datetime import date
import duckdb
from features_asof import load_player_shares
from pace import ridge_solve


def average(items):
    d=defaultdict(float)
    for item in items:
        for player,v in item.items():d[player]+=v/len(items)
    return dict(d)


def prepare():
    if (DATA/'games.json').exists(): raise ValueError('Prepared research panel already exists')
    DATA.mkdir(parents=True,exist_ok=True);RESULTS.mkdir(parents=True,exist_ok=True)
    contract=source_contract()
    full=json.loads((ROOT/'data/modeling/pace_v0/features.json').read_text())
    games=[dict(g) for g in full if g['in_scope']]
    shares,share_audit=load_player_shares(full)
    db=ROOT/'data/dataset/v1/dataset.duckdb'
    c=duckdb.connect(str(db),read_only=True)
    period=c.execute('SELECT game_id,side,period,possessions,count_eligible,points,period_points_reconcile_to_final FROM period_teams WHERE period<=2').fetchall()
    periods={}
    for gid,side,half,n,eligible,pts,reconcile in period:periods[(gid,side,half)]=(n if eligible else None,pts if reconcile else None)
    eligibility=c.execute('SELECT count(*),sum(duration_eligible::INT),sum(state_eligible::INT) FROM period_teams').fetchone()
    c.close()
    oldplayers=defaultdict(set)
    for g in full:
        for side in ['home','away']:
            oldplayers[(g['season'],g[side+'_id'])].update(shares.get((g['game_id'],g[side+'_id']),{}))
    # All previous-season appearances are known before the next season. Current
    # season rosters are inferred only from earlier, lagged, validated boxes.
    grouped=defaultdict(list)
    for g in sorted(full,key=lambda x:(x['day'],x['game_id'])):grouped[g['day']].append(g)
    days=sorted(grouped); available=0; hist=defaultdict(list); fixtures=defaultdict(list); met=defaultdict(int)
    extras={}; player_delta={}; max_source={}
    for day in days:
        while available<len(days) and days[available]<=day-2:
            for old in grouped[days[available]]:
                for side in ['home','away']:
                    key=(old['season'],old[side+'_id'])
                    hist[key].append((old['day'],shares.get((old['game_id'],old[side+'_id']))))
            available+=1
        for g in grouped[day]:
            ex={};delta=defaultdict(float);returns=[]; latest=[]
            pair=(g['season'],tuple(sorted([g['home_id'],g['away_id']])))
            ex['repeat_opponent']=float(met[pair]>0)
            rests=[]
            for side in ['home','away']:
                team=g[side+'_id'];key=(g['season'],team);h=hist[key]
                recent=[v for _,v in h[-3:] if v is not None]
                valid=len(h)>=3 and len(recent)==3
                current=average(recent) if valid else {}
                old=oldplayers[(g['season']-1,team)]
                ret=sum(v for p,v in current.items() if p in old) if valid and old else None
                ex[side+'_returning_share']=ret;returns.append(ret)
                older=[v for _,v in h[:-3] if v is not None]
                if valid and len(older)>=3:
                    reference=average(older)
                    for p in current.keys()|reference.keys():delta[p]+=current.get(p,0)-reference.get(p,0)
                if h:latest.append(h[-1][0])
                # Known fixture dates, not outcomes; no same-day future fixture.
                earlier=[d for d in fixtures[key] if d<day]
                rest=min(day-max(earlier),7) if earlier else 7
                ex[side+'_rest']=rest;rests.append(rest)
            ex['short_rest']=sum(r<=2 for r in rests)/2
            ex['rest_sum']=(sum(rests)-8)/6
            ex['returning_share']=sum(r or 0 for r in returns)/2
            ex['returning_missing']=sum(r is None for r in returns)/2
            ex['jan_hinge']=max(0,g['season_progress']-.5)
            ex['march_hinge']=max(0,g['season_progress']-1.)
            ex['latest_player_source_day']=max(latest) if latest else None
            if latest: assert max(latest)<=day-2
            extras[g['game_id']]=ex;player_delta[g['game_id']]=dict(delta)
        for g in grouped[day]:
            for side in ['home','away']:fixtures[(g['season'],g[side+'_id'])].append(day)
            met[(g['season'],tuple(sorted([g['home_id'],g['away_id']])))]+=1
    # Exact baseline reproduction, including original priors and data population.
    exp=ResearchFilter(games);pdict={}; details={}; previous={}
    for season in [2024,2025,2026]:
        p,recs,_,_=exp.replay(season,DriftConfig(1,5,.5),details=True)
        p0=DriftExperiment(games).replay(season,DriftConfig(1,5,.5))[0]
        np.testing.assert_allclose(p,p0,rtol=0,atol=1e-10)
        pdict['p'+str(season)]=p
        details.update({r['game_id']:r for r in recs})
        previous[season]=exp.static.prior(season,Config(None,5,.5,'rotation','combined'))[0]
    for season,expected in [(2025,3.128311551578737),(2026,3.1314237818899566)]:
        assert abs(evaluate(season_games(games,season),pdict['p'+str(season)])['mae']-expected)<1e-9
    for g in games:
        gid=g['game_id'];g.update(extras[gid]);r=details[gid]
        a,b=r['home_effect'],r['away_effect']
        g['rating_gap']=abs(a-b)/4
        g['rating_product']=a*b/9
        g['rating_level_squared']=(a+b)**2/16
        g['baseline_prediction']=r['prediction'];g['latent_variance']=r['conditional_mean_std']**2
        g['home_pace_effect']=a;g['away_pace_effect']=b
        g['baseline_drift_sum']=r['home_drift']+r['away_drift']
        prior=previous[g['season']]
        g['continuity_prior']=sum((g[side+'_returning_share']-.5)*prior[exp.static.index[g[side+'_id']]] if g[side+'_returning_share'] is not None else 0 for side in ['home','away'])
        for half in [1,2]:
            ns=[]
            for side in ['home','away']:
                n,pts=periods.get((gid,side,half),(None,None));g[f'{side}_points{half}']=pts;g[f'{side}_poss{half}']=n;ns.append(n)
            g['half'+str(half)]=sum(ns)/2 if all(n is not None for n in ns) else None
        if g['target'] is not None:
            assert g['half1'] is not None and abs(g['half1']+g['half2']-g['target'])<1e-9
    # Daily opponent-adjusted margin ratings; fixed home correction 3 points,
    # lambda=10, 50% previous-season carryover, zero initial ratings. This is a
    # controlled strength proxy, not a separately tuned efficiency model.
    teams=exp.teams;index={t:i for i,t in enumerate(teams)};prior=np.zeros(len(teams))
    for season in [2024,2025,2026]:
        sg=season_games(games,season); p=len(teams);gram=np.zeros((p,p));rhs=np.zeros(p)
        byday=defaultdict(list)
        for g in sg:byday[g['day']].append(g)
        ds=sorted(byday);available=0
        for day in ds:
            while available<len(ds) and ds[available]<=day-2:
                for g in byday[ds[available]]:
                    points=[g[s+'_points'+str(h)] for s in ['home','away'] for h in [1,2]]
                    if any(x is None for x in points):continue
                    i,j=index[g['home_id']],index[g['away_id']]
                    margin=points[0]+points[1]-points[2]-points[3]-3*(1-g['neutral'])
                    gram[i,i]+=1;gram[j,j]+=1;gram[i,j]-=1;gram[j,i]-=1
                    rhs[i]+=margin;rhs[j]-=margin
                available+=1
            coef=ridge_solve(gram,rhs,prior,np.full(p,10.))
            for g in byday[day]:g['adjusted_mismatch']=abs(coef[index[g['home_id']]]-coef[index[g['away_id']]])/10
        # Last two dates are intentionally omitted from carryover; availability
        # remains conservative and avoids special end-of-season outcome access.
        prior=.5*coef
    write(DATA/'games.json',games);write(DATA/'player_delta.json',player_delta)
    np.savez_compressed(DATA/'baseline.npz',**pdict)
    write(RESULTS/'input_manifest.json',{'created_at':now(),'contract':contract,
        'dataset_sha256':sha(db),'games_sha256':sha(DATA/'games.json'),'baseline_sha256':sha(DATA/'baseline.npz'),
        'players_sha256':sha(DATA/'player_delta.json'),'coach_registry_sha256':sha(HERE/'coach_sources.json'),
        'share_audit':share_audit,'period_eligibility':dict(zip(['rows','duration_eligible','state_eligible'],map(int,eligibility))),
        'features':'Two UTC date lag; prior-season membership only; fixture dates retrospective but known in principle pregame.',
        'baseline':{str(s):evaluate(season_games(games,s),pdict['p'+str(s)]) for s in [2024,2025,2026]},
        'source_hashes':{p.name:sha(p) for p in [HERE/'common.py',HERE/'prepare.py']}})
    print('Prepared',len(games),'games; exact baseline reproduced',flush=True)

if __name__=='__main__':prepare()
