from support import *
from evaluate import metrics
from concurrent.futures import ProcessPoolExecutor,as_completed
from collections import defaultdict
import multiprocessing,time

MODELS={}
PHASE=None

def init():
    global MODELS,PHASE
    MODELS={2025:LiveSimulator('development'),2026:LiveSimulator('frozen')}
    PHASE=read(OUT/'phase_fit.json')

def one(s):
    m=MODELS[s['season']]
    assert s['day']>m.bundle['training_latest_day']+1
    fraction=(s['remaining']+(1200 if s['period']==1 else 0))/2400
    center=np.array(s['score'])+np.array(s['mean_prior'])*fraction
    thresholds=(np.floor(center.sum())+.5+np.array([-6,-3,0,3,6]),np.floor(center[0]-center[1])+.5+np.array([-6,-3,0,3,6]))
    seed=(int(s['game_id'])+int(s['anchor_id'])*31+PROTOCOL['seed'])%(2**31-1)
    row={k:s[k] for k in ['state_id','game_id','season','day','period','remaining','score','snapshot_kind','scope','time_bucket','phase_centered_surprise','team_fouls']}
    row['actual_ot']=s['actual_ot'];row['models']={}
    # Outcome labels remain outside the features passed to the simulator.
    features={k:v for k,v in s.items() if not k.startswith('actual_')}
    for variant in PROTOCOL['variants']:
        state=state_for(features,variant,PHASE)
        reg,final,st=m.draws(state,PROTOCOL['draws_per_state'],seed)
        ft=st[:,2:4].sum(axis=1);p=float(np.mean(st[:,4]>0))
        r=dict(final=metrics(final,s['actual_final'],thresholds),regulation=metrics(reg,s['actual_reg'],thresholds),mean_final=final.mean(axis=0).tolist(),mean_reg=reg.mean(axis=0).tolist(),total_mcse=float(final.sum(axis=1).std(ddof=1)/np.sqrt(len(final))),ot_probability=p,ot_brier=(p-s['actual_ot'])**2,remaining_fta_mean=float(ft.mean()))
        if s.get('actual_remaining_fta') is not None:
            actual=sum(s['actual_remaining_fta']);q=np.quantile(ft,[.05,.95])
            r['fta']=dict(actual=actual,mean=float(ft.mean()),bias=float(ft.mean()-actual),mae=float(abs(ft.mean()-actual)),coverage90=float(q[0]<=actual<=q[1]))
        row['models'][variant]=r
    return row

def equal_game_mean(rows,getter):
    groups=defaultdict(list)
    for r in rows:
        v=getter(r)
        if v is not None:groups[r['game_id']].append(v)
    return float(np.mean([np.mean(v) for v in groups.values()])) if groups else None

def interval(rows,variant,scope,target,metric):
    groups=defaultdict(list)
    for r in rows:
        groups[r['game_id']].append(r['models'][variant][scope][target][metric]-r['models']['current100'][scope][target][metric])
    v=np.array([np.mean(v) for v in groups.values()]);rng=np.random.default_rng(PROTOCOL['seed'])
    if len(v)<2:return dict(change=float(v.mean()) if len(v) else None,ci95=None,games=len(v))
    b=[float(v[rng.integers(0,len(v),len(v))].mean()) for _ in range(1500)]
    return dict(change=float(v.mean()),ci95=np.quantile(b,[.025,.975]).tolist(),games=len(v))

def aggregate(rows,with_intervals=True):
    out=dict(states=len(rows),games=len({r['game_id'] for r in rows}),models={})
    if not rows:return out
    for variant in PROTOCOL['variants']:
        a={scope:{target:{metric:equal_game_mean(rows,lambda r:r['models'][variant][scope][target][metric]) for metric in ['mae','bias','crps','coverage90','brier']} for target in ['total','margin']} for scope in ['final','regulation']}
        a['ot_probability']=equal_game_mean(rows,lambda r:r['models'][variant]['ot_probability'])
        a['ot_observed']=equal_game_mean(rows,lambda r:r['actual_ot'])
        a['ot_brier']=equal_game_mean(rows,lambda r:r['models'][variant]['ot_brier'])
        a['fta']={k:equal_game_mean(rows,lambda r:r['models'][variant].get('fta',{}).get(k)) for k in ['actual','mean','bias','mae','coverage90']}
        if with_intervals and variant!='current100':
            a['paired_vs_current']={target:interval(rows,variant,'final',target,'crps') for target in ['total','margin']}
        out['models'][variant]=a
    return out

def summarize(rows):
    report=dict(created_at_utc=now(),protocol=PROTOCOL,years={},defaults_changed=False)
    for year in [2025,2026]:
        rr=[r for r in rows if r['season']==year and r['scope']=='random']
        slices={k:[r for r in rr if r['time_bucket']==k] for k in ['first_half','halftime','1200','300','120','60','30','15']}
        slices.update(late_under2=[r for r in rr if r['period']==2 and r['remaining']<=120],cold_early=[r for r in rr if r['time_bucket'] in ['first_half','halftime','1200'] and r['phase_centered_surprise']<-.15],hot_early=[r for r in rr if r['time_bucket'] in ['first_half','halftime','1200'] and r['phase_centered_surprise']>.15],bonus=[r for r in rr if max(r['team_fouls'])>=7 and r['period']==2],late_close=[r for r in rr if r['period']==2 and r['remaining']<=120 and abs(r['score'][0]-r['score'][1])<=8])
        report['years'][str(year)]=dict(overall=aggregate(rr),slices={k:aggregate(v) for k,v in slices.items()})
    ties=[r for r in rows if r['scope']=='tied_late']
    report['tied_late_supplement']=aggregate(ties)
    report['tied_late_by_clock']={str(hi):aggregate([r for r in ties if lo<r['remaining']<=hi]) for lo,hi in [(0,15),(15,30),(30,60)]}
    report['maximum_total_mcse']=max(r['models']['current100']['total_mcse'] for r in rows)
    report['files']={str(p.relative_to(ROOT)):sha(p) for p in [HERE/'protocol.json',HERE/'support.py',HERE/'prepare.py',HERE/'run.py',OUT/'phase_fit.json',OUT/'selection.json',DATA/'states.json',DATA/'simulations.json']}
    write(OUT/'simulation_summary.json',report)

def main():
    verify_frozen();states=read(DATA/'states.json');start=time.monotonic()
    rows=[]
    if (DATA/'simulations.json').exists():
        rows=read(DATA/'simulations.json');assert {r['state_id'] for r in rows}=={s['state_id'] for s in states}
    else:
        with ProcessPoolExecutor(max_workers=4,mp_context=multiprocessing.get_context('spawn'),initializer=init) as pool:
            tasks=[pool.submit(one,s) for s in states]
            for i,task in enumerate(as_completed(tasks)):
                rows.append(task.result())
                if (i+1)%250==0:print('simulated',i+1,'/',len(states),'seconds',round(time.monotonic()-start,1),flush=True)
        rows.sort(key=lambda r:r['state_id']);write(DATA/'simulations.json',rows)
    summarize(rows);verify_frozen();print('finished',len(rows),'states in',round(time.monotonic()-start,1),'seconds',flush=True)

if __name__=='__main__':main()
