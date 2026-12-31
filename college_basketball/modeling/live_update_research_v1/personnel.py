"""Forward-only personnel features; retrospective lineups are validation labels only."""
from support import *
from components import model_comparison
from replay import normalized,FG,stream
from collections import Counter,defaultdict
from itertools import groupby
import duckdb

FEATURES=['max_player_fouls','players_2plus','players_3plus','players_4plus','players_5plus',
          'lineup_known','active_foul_sum','active_4plus','active_5plus',
          'substitutions_per_minute','changes_from_first_confirmed_five','unidentified_foul_events']
ACTORS=FG|{'Turnover','Offensive Rebound','Defensive Rebound','Steal','Block'}

def reconstruct(rows,reverse):
    events=[]
    for r in rows:
        e=normalized(r,reverse)
        e['identified']=r.get('player_1_id') is not None and str(r['player_1_id']) not in ['','0','None']
        if e['period'] in [1,2] and e['remaining'] is not None:events.append(e)
    events.sort(key=lambda e:(e['period'],-e['remaining'],e['id']))
    fouls=[Counter(),Counter()];missing=[0,0];out={};issues=Counter()
    for period in [1,2]:
        known=[set(),set()];first=[None,None];subs=[0,0]
        cuts=[300,600,1200] if period==1 else [300,600]
        last_elapsed=0
        def save(cut):
            assert last_elapsed<=cut
            ss=[]
            for side in [0,1]:
                counts=list(fouls[side].values());valid=len(known[side])==5
                active=[fouls[side][p] for p in known[side]] if valid else []
                features=[max(counts,default=0),sum(x>=2 for x in counts),sum(x>=3 for x in counts),sum(x>=4 for x in counts),sum(x>=5 for x in counts),int(valid),sum(active),sum(x>=4 for x in active),sum(x>=5 for x in active),subs[side]/max(1,cut/60),5-len(known[side]&first[side]) if valid and first[side] is not None else 0,missing[side]]
                ss.append(dict(features=features,known_ncaa_ids=sorted(known[side]) if valid else None))
            out[(period,cut)]=dict(teams=ss,latest_elapsed_observed=last_elapsed)
        pp=[e for e in events if e['period']==period]
        for remaining,gg in groupby(pp,key=lambda e:e['remaining']):
            t=1200-remaining;group=list(gg)
            for cut in cuts:
                if cut<t and (period,cut) not in out:save(cut)
            for side in [0,1]:
                own=[e for e in group if e['side']==side]
                actors=set();ins=set();outs=set()
                for e in own:
                    if e['kind']=='Commits Foul' and e['foul']['counts'] and not e['foul']['special']:
                        if e['identified']:fouls[side][e['player']]+=1;actors.add(e['player'])
                        else:missing[side]+=1
                    if not e['identified']:continue
                    if e['kind'] in ACTORS:actors.add(e['player'])
                    if e['kind']=='Enters Game':ins.add(e['player']);subs[side]+=1
                    if e['kind']=='Leaves Game':outs.add(e['player'])
                # Actors are evidence of court presence before the group's
                # substitutions. Same-clock ambiguity is checked retrospectively
                # but never repaired with future knowledge in these features.
                if len(known[side]|actors)>5 or (len(known[side])==5 and outs-known[side]-actors):
                    issues['observed_lineup_contradiction']+=1;known[side]=set(actors)
                else:known[side]|=actors
                known[side]-=outs;known[side]|=ins
                if len(known[side])>5:
                    issues['substitution_overfull']+=1;known[side]=set(ins) if len(ins)<=5 else set()
                if len(known[side])==5 and first[side] is None:first[side]=set(known[side])
            last_elapsed=t
        for cut in cuts:
            if (period,cut) not in out:save(cut)
    return out,issues

def build():
    panel=priors();fs=read(ROOT/'data/bulk/manifest.json')['files']
    with duckdb.connect(str(ROOT/'data/dataset/v1/dataset.duckdb'),read_only=True) as c:
        reverse=dict(c.execute('select game_id,source_home_away_reversed from games').fetchall())
    output=[];audit=Counter()
    for year in [2025,2026]:
        p=ROOT/next(f['path'] for f in fs if f['dataset']=='ncaa_pbp' and f['season']==year)
        with duckdb.connect(config={'threads':2,'memory_limit':'2GB'}) as c:
            c.read_parquet(str(p)).create_view('source')
            sql='select cast(espn_game_id as varchar) gid,game_play_number,period,clock,home,away,event_team,event_type,event_description,event_result,shot_value,player_1_id from source where period in (1,2) order by cast(espn_game_id as varchar),game_play_number'
            done=0
            for gid,rows in stream(c,sql):
                if gid not in panel:continue
                snapshots,issues=reconstruct(rows,reverse[gid]);audit.update(issues)
                for (period,cut),s in snapshots.items():output.append(dict(game_id=gid,season=year,period=period,elapsed=cut,**s))
                done+=1
                if done%1000==0:print('personnel prefixes',year,done,flush=True)
    write(DATA/'personnel_prefixes.json',output);return output,dict(audit)

def validate(rows):
    # Current-game identity links and retrospective stints are accessed only
    # after all prefix features have been created and saved.
    with duckdb.connect(str(ROOT/'data/dataset/v1/dataset.duckdb'),read_only=True) as c:
        link_rows=c.execute('select game_id,side,ncaa_player_id,espn_player_id from player_identity_links where season in (2025,2026)').fetchall()
        ref_rows=c.execute('select game_id,side,period,t.elapsed,player_ids from lineup_team_stints cross join (values(300),(600),(1200)) t(elapsed) where season in (2025,2026) and period in (1,2) and duration_seconds>0 and eligible_for_lineup_features and start_seconds<=t.elapsed and (end_seconds>t.elapsed or (t.elapsed=1200 and end_seconds=1200))').fetchall()
    links=defaultdict(set)
    for g,side,n,e in link_rows:links[(g,side,n)].add(e)
    reference={(g,side,p,t):set(ids) for g,side,p,t,ids in ref_rows}
    overall=Counter();bycut=defaultdict(Counter)
    for r in rows:
        for side,t in zip(['home','away'],r['teams']):
            counts=Counter(candidate=1)
            if t['known_ncaa_ids'] is not None:
                counts['causally_known_five']=1
                matched=[links.get((r['game_id'],side,n),set()) for n in t['known_ncaa_ids']]
                ref=reference.get((r['game_id'],side,r['period'],r['elapsed']))
                if ref is not None and all(len(m)==1 for m in matched):
                    mapped={next(iter(m)) for m in matched};counts['validation_available']=1
                    counts['agreement']=int(mapped==ref)
            overall.update(counts);bycut[f"half{r['period']}_{r['elapsed']//60}min"].update(counts)
    return dict(overall=dict(overall),by_cut={k:dict(v) for k,v in bycut.items()},label_caveat='Agreement with reliable retrospective reconstruction, not independently observed video ground truth. No mismatch is used to filter model features.')

def main():
    if (DATA/'personnel_prefixes.json').exists() and (OUT/'personnel_results.json').exists():
        prefixes=read(DATA/'personnel_prefixes.json')
        previous=read(OUT/'personnel_results.json')
        audit=previous['prefix_audit'];validation=previous['lineup_validation']
    else:
        prefixes,audit=build();validation=validate(prefixes)
    lookup={(r['game_id'],r['period'],r['elapsed']):r for r in prefixes}
    pregame=read(DATA/'component_priors.json')
    with duckdb.connect() as c:
        q=c.execute('select * from read_parquet(?)',[str(ROOT/'data/modeling/efficiency_persistence_v1/analysis_rows.parquet')]);names=[v[0] for v in q.description];rows=[dict(zip(names,r)) for r in q.fetchall()]
    report=dict(created_at_utc=now(),prefix_audit=audit,lineup_validation=validation,features=FEATURES,tasks={},defaults_changed=False)
    for task in sorted({r['task'] for r in rows}):
        period=1 if task=='first_half_to_second_half' else int(task[4]);cut=1200 if task=='first_half_to_second_half' else (300 if 'first5_' in task else 600)
        rr=[r for r in rows if r['task']==task and (r['game_id'],period,cut) in lookup and np.isfinite(np.array(r['xstate']+r['comp'],float)).all()]
        x=[];extras=[]
        for r in rr:
            pp=pregame[r['game_id']]['teams'];side=r['side'];opp=1-side
            x.append(r['xbase']+r['xstate']+pp[side]['combined']+pp[opp]['combined']+r['comp'])
            feat=lookup[(r['game_id'],period,cut)]['teams'];extras.append(feat[side]['features']+feat[opp]['features'])
        x=np.asarray(x);extras=np.asarray(extras);y=np.array([r['future_ppp'] for r in rr]);seasons=np.array([r['season'] for r in rr]);gids=np.array([r['game_id'] for r in rr]);days=np.array([r['day'] for r in rr])
        foulcols=list(range(5))+list(range(12,17))+[11,23]
        report['tasks'][task]=model_comparison(x,{'player_foul_trouble':extras[:,foulcols],'fouls_and_causal_lineup_evidence':extras},y,seasons,gids,days)
        print(task,{k:round(v['rmse_improvement_pct'],3) for k,v in report['tasks'][task]['models'].items()},flush=True)
    report['files']={str(p.relative_to(ROOT)):sha(p) for p in [HERE/'personnel.py',DATA/'personnel_prefixes.json',DATA/'component_priors.json']}
    write(OUT/'personnel_results.json',report);print('lineup validation',validation,flush=True)

if __name__=='__main__':main()
