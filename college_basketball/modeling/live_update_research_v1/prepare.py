from support import *
import duckdb
from collections import Counter,defaultdict
from replay import Prefix,groups,espn_prefix
from plot_random_games import rows_for

def main():
    verify_frozen();DATA.mkdir(parents=True,exist_ok=True);OUT.mkdir(parents=True,exist_ok=True)
    prior=priors()
    selection_path=OUT/'selection.json'
    if selection_path.exists():selection=read(selection_path)
    else:
        rng=np.random.default_rng(PROTOCOL['seed'])
        selection={str(year):sorted(rng.choice(sorted(gid for gid,g in prior.items() if g['season']==year),n,replace=False).tolist()) for year,n in [(2025,300),(2026,600)]}
        write(selection_path,selection)
    with duckdb.connect(str(ROOT/'data/dataset/v1/dataset.duckdb'),read_only=True) as c:
        reverse=dict(c.execute('select game_id,source_home_away_reversed from games').fetchall())
        final_fta={}
        for gid,side,box in c.execute('select game_id,side,archived_box_statistics from game_teams where box_identity_verified and box_score_matches_schedule').fetchall():
            final_fta.setdefault(gid,[None,None])[0 if side=='home' else 1]=box['free_throws_attempted']
    with duckdb.connect() as c:
        q=c.execute('select * from read_parquet(?)',[str(ROOT/'data/modeling/efficiency_persistence_v1/windows.parquet')])
        names=[v[0] for v in q.description]
        windows={(r['game_id'],r['period'],r['elapsed']):r for r in [dict(zip(names,row)) for row in q.fetchall()]}
    def box(w,kind):
        return np.array([[w[f'{side}_{kind}_{stat}'] for stat in ['fga','fta','oreb','turnovers','ftm','points']] for side in ['home','away']],float)
    # Expected cumulative scoring relative to the supplied prior, fitted only on 2025.
    accum=defaultdict(lambda:[0.,0.,0])
    for gid,g in prior.items():
        if g['season']!=2025:continue
        w1=windows.get((gid,1,0))
        for p,t in [(1,300),(1,600),(1,1200),(2,300),(2,600),(2,1080),(2,1200)]:
            w=windows.get((gid,p,0 if t==1200 else t))
            if w is None or (p==2 and w1 is None):continue
            b=box(w,'remaining' if t==1200 else 'observed')
            if p==2:b+=box(w1,'remaining')
            n=exposure(b);res=b[:,5]-np.array(g['ppp_prior'])*n
            a=accum[(p-1)*1200+t];a[0]+=res.sum();a[1]+=n.sum();a[2]+=1
    phase=dict(training_season=2025,elapsed=[0]+sorted(accum),offset=[0]+[accum[t][0]/accum[t][1] for t in sorted(accum)],games={t:accum[t][2] for t in sorted(accum)})
    # At zero exposure the offset cannot affect an update; use the first learned
    # phase rate for interpolation through the first five minutes.
    phase['offset'][0]=phase['offset'][1]
    write(OUT/'phase_fit.json',phase)
    ids=set(selection['2025']+selection['2026'])
    existing=read(LIVE_DATA/'snapshots.json')+read(LIVE_DATA/'mid_snapshots.json')
    states=[dict(s,scope='random') for s in existing if s['game_id'] in ids and s['period']==2]
    tied={}
    for s in existing:
        if s['season']!=2026 or s['period']!=2 or not 0<s['remaining']<=60 or s['score'][0]!=s['score'][1]:continue
        if s['snapshot_kind']=='pending_ft':continue
        old=tied.get(s['game_id'])
        if old is None or s['remaining']>old['remaining']:tied[s['game_id']]=s
    states += [dict(s,scope='tied_late') for s in tied.values()]
    audit=Counter()
    for gid in sorted(ids):
        g=prior[gid];w=windows.get((gid,1,0))
        if w is None:audit['halftime_missing_crosschecked_box']+=1;continue
        b=box(w,'remaining');score=b[:,5].astype(int).tolist()
        assert score==[g['home_points1'],g['away_points1']]
        states.append(dict(period=1,remaining=0.,score=score,possession=0,shot_clock=30.,team_fouls=[0,0],phase='live',arrow=0,timeouts=[3,3],clock_running=False,pending_ft=None,season=g['season'],shot_clock_uncertain=False,arrow_uncertain=True,bonus_uncertain=False,observed_box=b.tolist(),anchor_id=-1,snapshot_kind='halftime',score_crosschecked=True,game_id=gid,day=g['day'],pace_prior=g['pace_prior'],ppp_prior=g['ppp_prior'],team_ids=[g['home_id'],g['away_id']],actual_reg=[g['home_points1']+g['home_points2'],g['away_points1']+g['away_points2']],actual_final=[g['home_score'],g['away_score']],actual_ot=int(g['status_period']>2),mean_prior=g['mean_prior'],cov_prior=g['cov_prior'],scope='random'))
    fs=read(ROOT/'data/bulk/manifest.json')['files']
    c=duckdb.connect(config={'threads':2})
    for year in [2025,2026]:
        paths={ds:ROOT/next(f['path'] for f in fs if f['dataset']==ds and f['season']==year) for ds in ['ncaa_pbp','espn_pbp']}
        for j,gid in enumerate(selection[str(year)]):
            g=prior[gid]
            n=rows_for(c,paths['ncaa_pbp'],gid,True);e=rows_for(c,paths['espn_pbp'],gid,False)
            cross=espn_prefix(e,g['home_id'],g['away_id'])
            if cross is None:audit['early_missing_crosscheck']+=1;continue
            p=Prefix(year);seen=set()
            for group in groups(n,reverse[gid]):
                if group[0]['period']>1:break
                if group[0]['remaining'] is None:continue
                p.consume(group);r=p.remaining;t=1200-r
                for target in [300,600]:
                    if target in seen or not target<=t<=target+45:continue
                    s=p.state()
                    if s is None or s.get('bonus_uncertain'):continue
                    if cross(1,r,True)!=s['score']:continue
                    s.update(game_id=gid,season=year,day=g['day'],pace_prior=g['pace_prior'],ppp_prior=g['ppp_prior'],team_ids=[g['home_id'],g['away_id']],actual_reg=[g['home_points1']+g['home_points2'],g['away_points1']+g['away_points2']],actual_final=[g['home_score'],g['away_score']],actual_ot=int(g['status_period']>2),mean_prior=g['mean_prior'],cov_prior=g['cov_prior'],anchor_id=group[-1]['id'],snapshot_kind=f'first_half_{target//60}min',score_crosschecked=True,scope='random')
                    states.append(s);seen.add(target)
            audit[f'{year}_early_states']+=len(seen)
            if (j+1)%100==0:print('prepared early',year,j+1,flush=True)
    c.close()
    models={2025:LiveSimulator('development'),2026:LiveSimulator('frozen')}
    valid=[]
    for i,s in enumerate(states):
        if s['game_id'] not in prior:continue
        try:models[s['season']].inputs(s)
        except ValueError as e:audit['state_rejected:'+str(e)]+=1;continue
        s['state_id']=i;s['time_bucket']=bucket(s)
        s['actual_final_fta']=final_fta.get(s['game_id'])
        if s['actual_final_fta'] and all(x is not None for x in s['actual_final_fta']):
            a=np.array(s['actual_final_fta'])-np.array(s['observed_box'])[:,1]
            if np.min(a)<0:s['actual_remaining_fta']=None;audit['fta_counter_disagreement']+=1
            else:s['actual_remaining_fta']=a.tolist()
        else:s['actual_remaining_fta']=None
        n=exposure(s['observed_box']);offset=np.interp(elapsed(s),phase['elapsed'],phase['offset'])
        s['phase_centered_surprise']=float((np.asarray(s['observed_box'])[:,5]-(np.array(s['ppp_prior'])+offset)*n).sum()/max(1,n.sum()))
        valid.append(s)
    write(DATA/'states.json',valid)
    write(OUT/'preparation.json',dict(created_at_utc=now(),audit=dict(audit),states_by_season_scope={str(k):v for k,v in Counter((s['season'],s['scope']) for s in valid).items()},games_by_season_scope={str(k):len({s['game_id'] for s in valid if (s['season'],s['scope'])==k}) for k in {(s['season'],s['scope']) for s in valid}},phase_fit_sha256=sha(OUT/'phase_fit.json'),states_sha256=sha(DATA/'states.json'),selection_sha256=sha(selection_path),protocol_sha256=sha(HERE/'protocol.json'),defaults_changed=False))
    verify_frozen();print('prepared',len(valid),'states',dict(audit),flush=True)

if __name__=='__main__':main()
