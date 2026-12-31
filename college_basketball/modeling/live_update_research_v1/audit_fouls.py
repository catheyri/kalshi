from support import *
from replay import Prefix,groups,stream,FG
from behavior import risk_counts
from rules import OFFENSIVE
from collections import Counter,defaultdict
import duckdb,time

def repaired_episode(prior,group):
    live=[e for e in group if e['kind'] in FG|{'Turnover','Commits Foul'}]
    fs=[e for e in live if e['kind']=='Commits Foul'];ts=[e for e in live if e['kind']=='Turnover']
    if len(live)!=2 or len(fs)!=1 or len(ts)!=1:return None
    f,t=fs[0],ts[0]
    if f['foul']['kind']!='offensive' or f['foul']['special'] or f['side'] not in [0,1] or f['side']!=t['side'] or f['player']!=t['player']:return None
    if prior is None or prior['period']!=f['period'] or prior['possession']!=f['side'] or prior['shot_clock_uncertain'] or f['remaining'] is None:return None
    inbound=prior['phase']=='inbound' and prior['clock_running']
    corrected=prior['remaining']-f['remaining']-(1.5 if inbound else 0)
    if not .3<=corrected<=prior['shot_clock']+1.5:return None
    return dict(state=prior,duration=max(.3,corrected),action=OFFENSIVE,inbound_running=bool(inbound))

def hazards(counts):
    pooled=counts.sum(axis=(0,1));overall=pooled.sum(axis=0)+.01;overall/=overall.sum()
    sc=(pooled+100*overall)/(pooled.sum(axis=-1,keepdims=True)+100)
    tc=counts.sum(axis=1);tp=(tc+400*sc[None,:,:])/(tc.sum(axis=-1,keepdims=True)+400)
    return (counts+120*tp[:,None,:,:])/(counts.sum(axis=-1,keepdims=True)+120)

def main():
    verify_frozen();prior=priors();meta={}
    with duckdb.connect(str(ROOT/'data/dataset/v1/dataset.duckdb'),read_only=True) as c:
        for gid,year,day,rev,hs,ass in c.execute("select game_id,season,cast(floor(epoch(start_time_utc)/86400) as bigint),source_home_away_reversed,home_period_scores,away_period_scores from games where pace_tier in ('strict','estimated') and score_labels_usable and home_conference_id is not null and away_conference_id is not null").fetchall():
            meta[gid]=(rev,hs,ass)
            if year==2024:prior[gid]=dict(game_id=gid,season=year,day=day,pace_prior=70.,ppp_prior=[1.05,1.05])
    fs=read(ROOT/'data/bulk/manifest.json')['files'];audit=Counter();added=[];start=time.monotonic()
    for year in [2024,2025]:
        path=ROOT/next(f['path'] for f in fs if f['dataset']=='ncaa_pbp' and f['season']==year)
        with duckdb.connect(config={'threads':2,'memory_limit':'2GB'}) as c:
            c.read_parquet(str(path)).create_view('src')
            sql='select cast(espn_game_id as varchar) gid,game_play_number,period,clock,home,away,event_team,event_type,event_description,event_result,shot_value,player_1_id from src order by cast(espn_game_id as varchar),game_play_number'
            done=0
            for gid,rows in stream(c,sql):
                if gid not in prior or gid not in meta:continue
                g=prior[gid];rev,hs,ass=meta[gid];m=Prefix(year);eps=[];scores=defaultdict(lambda:[0,0]);bad=set()
                for group in groups(rows,rev):
                    anchor=m.anchor
                    for e in group:
                        if e['side'] in [0,1]:scores[e['period']][e['side']]+=e['points']
                        elif e['points']:bad.add(e['period'])
                        if 'wrongbasket' in e['text'].lower():bad.add(e['period'])
                        if e['kind']=='Commits Foul':
                            f=e['foul'];audit[f'{year}_raw_foul_'+f['kind']]+=1
                            if f['kind']=='common' and f['attempts'] in [2,3] and e['side'] in [0,1] and m.fouls[e['side']]+1<7:
                                audit[f'{year}_explicit_nonbonus_common_award']+=1
                    candidate=repaired_episode(anchor,group)
                    _,old=m.consume(group)
                    if candidate is not None:
                        assert old is None
                        s=candidate['state'];o=s['possession']
                        eps.append([year,s['period'],s['remaining'],s['score'][o]-s['score'][1-o],s['shot_clock'],candidate['duration'],OFFENSIVE,g['ppp_prior'][o],g['pace_prior'],0,0,int(candidate['inbound_running'])])
                for p,score in scores.items():
                    if p>len(hs or []) or p>len(ass or []) or score!=[hs[p-1],ass[p-1]]:bad.add(p)
                kept=[e for e in eps if int(e[1]) not in bad];added.extend(kept);audit[f'{year}_added_offensive_episodes']+=len(kept)
                done+=1
                if done%1000==0:print('foul audit',year,done,'seconds',round(time.monotonic()-start),flush=True)
    added=np.asarray(added,float);np.savez_compressed(DATA/'offensive_foul_episodes.npz',episodes=added)
    original=np.load(LIVE_DATA/'training_rows.npz')['episodes']
    audit['original_training_offensive_actions']=int(np.sum(np.isin(original[:,0],[2024,2025])&(original[:,6]==OFFENSIVE)))
    assert audit['original_training_offensive_actions']==0
    for tag,years in [('development',[2024]),('frozen',[2024,2025])]:
        z=np.load(LIVE_DATA/(tag+'.npz'));add=risk_counts(added[np.isin(added[:,0],years)])
        arr=hazards(z['risk_counts']+add)
        np.testing.assert_allclose(arr.sum(axis=-1),1,atol=1e-12)
        assert np.all(arr>=0)
        np.savez_compressed(DATA/(tag+'_offensive_repair.npz'),hazards=arr,added_risk_counts=add)
    write(OUT/'foul_audit.json',dict(created_at_utc=now(),counts=dict(audit),added_episode_shape=list(added.shape),protocol=read(HERE/'foul_repair_protocol.json'),source_sha256=sha(HERE/'audit_fouls.py'),defaults_changed=False))
    verify_frozen();print(dict(audit),flush=True)

if __name__=='__main__':main()
