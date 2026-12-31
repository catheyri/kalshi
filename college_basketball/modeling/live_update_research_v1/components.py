from support import *
import duckdb
from collections import defaultdict,Counter

NAMES=['efg','three_attempt_share','fta_per_exposure','ft_accuracy','oreb_per_fga','turnovers_per_exposure']

def fit(x,y):return np.linalg.lstsq(x,y,rcond=None)[0]

def score(y,p):
    e=p-y
    return dict(rmse=float(np.sqrt(np.mean(e*e))),mae=float(abs(e).mean()),bias=float(e.mean()))

def interval(diff,gids):
    groups=defaultdict(list)
    for g,v in zip(gids,diff):groups[g].append(v)
    sums=np.array([np.sum(x) for x in groups.values()]);counts=np.array([len(x) for x in groups.values()])
    rng=np.random.default_rng(PROTOCOL['seed']);b=[]
    for _ in range(1500):
        ix=rng.integers(len(sums),size=len(sums));b.append(sums[ix].sum()/counts[ix].sum())
    return dict(change=float(sums.sum()/counts.sum()),ci95=np.quantile(b,[.025,.975]).tolist(),clusters=len(sums))

def vector(b):
    fga=b['field_goals_attempted'];fta=b['free_throws_attempted'];orb=b['offensive_rebounds'];to=b['turnovers']
    n=fga+.44*fta-orb+to
    return np.array([[b['field_goals_made']+.5*b['three_point_field_goals_made'],b['three_point_field_goals_attempted'],fta,b['free_throws_made'],orb,to],[fga,fga,n,fta,fga,n]],float)

def pregame_priors(panel):
    with duckdb.connect(str(ROOT/'data/dataset/v1/dataset.duckdb'),read_only=True) as c:
        q=c.execute('select t.game_id,t.season,t.team_id,t.opponent_team_id,cast(floor(epoch(g.start_time_utc)/86400) as bigint),t.archived_box_statistics from game_teams t join games g using(game_id) where t.box_identity_verified and t.box_score_matches_schedule and g.start_time_valid order by g.start_time_utc,t.game_id,t.side')
        boxes=q.fetchall()
    history=[];bad=0
    for gid,year,team,opp,day,b in boxes:
        try:v=vector(b)
        except (TypeError,KeyError):bad+=1;continue
        if np.any(v<0) or np.any(v[1]<0):bad+=1;continue
        history.append((day,year,str(team),str(opp),v,gid))
    league=sum((v for day,y,t,o,v,g in history if y==2024),np.zeros((2,6)))
    league_mean=league[0]/league[1]
    offense=defaultdict(lambda:np.zeros((2,6)));defense=defaultdict(lambda:np.zeros((2,6)))
    predictions={};j=0;last=None;max_lag=-999
    for g in sorted(panel.values(),key=lambda g:(g['day'],g['game_id'])):
        while j<len(history) and history[j][0]<=g['day']-2:
            day,year,team,opp,v,gid=history[j]
            offense[(year,team)]+=v;defense[(year,opp)]+=v;j+=1;last=day
        assert last is None or last<=g['day']-2
        rows=[]
        for side in ['home','away']:
            team=str(g[side+'_id']);opp=str(g[('away' if side=='home' else 'home')+'_id'])
            off=sum((.5**(g['season']-year)*offense[(year,team)] for year in [2024,2025,2026] if year<=g['season']),np.zeros((2,6)))
            deff=sum((.5**(g['season']-year)*defense[(year,opp)] for year in [2024,2025,2026] if year<=g['season']),np.zeros((2,6)))
            strength=np.array([200,200,150,100,200,150])
            op=(off[0]+strength*league_mean)/(off[1]+strength)
            dp=(deff[0]+strength*league_mean)/(deff[1]+strength)
            combined=np.clip(op+dp-league_mean,[.05,.01,.01,.05,.01,.01],[1.45,.99,1.5,.98,.9,.9])
            rows.append(dict(offense=op.tolist(),opponent_defense=dp.tolist(),combined=combined.tolist(),history_exposures=off[1].tolist()))
        predictions[g['game_id']]=dict(teams=rows,latest_source_day=last,game_day=g['day'])
    write(DATA/'component_priors.json',predictions)
    write(OUT/'component_prior_audit.json',dict(games=len(predictions),historical_team_boxes=len(history),invalid_boxes=bad,league_warmup_season=2024,league_rates=dict(zip(NAMES,league_mean.tolist())),minimum_observation_lag_days=2,previous_season_carryover=.5,shrinkage_exposures=[200,200,150,100,200,150],future_outcomes_used=False))
    return predictions

def model_comparison(x,extras,y,seasons,gids,days):
    train=seasons==2025;test=seasons==2026
    assert set(gids[train]).isdisjoint(gids[test]);assert max(days[train])<min(days[test])
    baseline=x@fit(x[train],y[train]);out=dict(train_games=len(set(gids[train])),test_games=len(set(gids[test])),baseline=score(y[test],baseline[test]),models={})
    for label,extra in extras.items():
        xx=np.c_[x,extra];pred=xx@fit(xx[train],y[train]);m=score(y[test],pred[test])
        m['rmse_improvement_pct']=100*(1-m['rmse']/out['baseline']['rmse'])
        diff=(pred[test]-y[test])**2-(baseline[test]-y[test])**2
        m['paired_mse']=interval(diff,gids[test]);m['paired_mse_week']=interval(diff,days[test]//7)
        m['coefficients']=fit(xx[train],y[train]).tolist();out['models'][label]=m
    return out

def main():
    panel=priors();pregame=pregame_priors(panel)
    with duckdb.connect() as c:
        q=c.execute('select * from read_parquet(?)',[str(ROOT/'data/modeling/efficiency_persistence_v1/analysis_rows.parquet')])
        names=[v[0] for v in q.description];rows=[dict(zip(names,r)) for r in q.fetchall()]
    report=dict(created_at_utc=now(),tasks={},defaults_changed=False)
    for task in sorted(set(r['task'] for r in rows)):
        rr=[r for r in rows if r['task']==task and np.isfinite(np.array(r['xstate']+r['comp']+r['future_comp'],float)).all()]
        pp=np.array([pregame[r['game_id']]['teams'][r['side']]['combined']+pregame[r['game_id']]['teams'][1-r['side']]['combined'] for r in rr])
        x=np.array([r['xbase']+r['xstate'] for r in rr]);x=np.c_[x,pp]
        early=np.array([r['comp'] for r in rr]);future=np.array([r['future_comp'] for r in rr]);y=np.array([r['future_ppp'] for r in rr])
        seasons=np.array([r['season'] for r in rr]);gids=np.array([r['game_id'] for r in rr]);days=np.array([r['day'] for r in rr])
        res=dict(component_targets={})
        for j,name in enumerate(NAMES):
            if j==3:continue # Saved FT-accuracy target is shrunk, not raw rate.
            res['component_targets'][name]=model_comparison(x,{'early_component':early[:,[j,j+6]]},future[:,j],seasons,gids,days)
        behavior=[1,2,4,5,7,8,10,11];makes=[0,3,6,9]
        res['future_ppp']=model_comparison(x,{'early_behavior':early[:,behavior],'early_makes':early[:,makes],'all_early_components':early},y,seasons,gids,days)
        # Test the value of new pregame style information separately from live updates.
        bare=np.array([r['xbase']+r['xstate'] for r in rr])
        res['pregame_styles_for_ppp']=model_comparison(bare,{'pregame_component_priors':pp},y,seasons,gids,days)
        report['tasks'][task]=res
        print(task,'PPP gains',{k:round(v['rmse_improvement_pct'],3) for k,v in res['future_ppp']['models'].items()},'component gains',{k:round(v['models']['early_component']['rmse_improvement_pct'],3) for k,v in res['component_targets'].items()},flush=True)
    report['input_hashes']={str(p.relative_to(ROOT)):sha(p) for p in [DATA/'component_priors.json',ROOT/'data/modeling/efficiency_persistence_v1/analysis_rows.parquet',HERE/'components.py']}
    write(OUT/'component_results.json',report)

if __name__=='__main__':main()
