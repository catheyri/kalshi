from support import *
from evaluate import metrics
import run as primary_run
from concurrent.futures import ProcessPoolExecutor,as_completed
import multiprocessing,time

MODELS={}
VARIANTS=['current100','none','offensive_repair_current100','offensive_repair_none']

def init():
    global MODELS
    for year,tag in [(2025,'development'),(2026,'frozen')]:
        m=LiveSimulator(tag);m.arrays['hazards']=np.load(DATA/(tag+'_offensive_repair.npz'))['hazards'];MODELS[year]=m

def one(s):
    m=MODELS[s['season']]
    fraction=(s['remaining']+(1200 if s['period']==1 else 0))/2400
    center=np.array(s['score'])+np.array(s['mean_prior'])*fraction
    thresholds=(np.floor(center.sum())+.5+np.array([-6,-3,0,3,6]),np.floor(center[0]-center[1])+.5+np.array([-6,-3,0,3,6]))
    seed=(int(s['game_id'])+int(s['anchor_id'])*31+PROTOCOL['seed'])%(2**31-1)
    features={k:v for k,v in s.items() if not k.startswith('actual_')};out={}
    for variant,mode in [('offensive_repair_current100','current100'),('offensive_repair_none','none')]:
        state=state_for(features,mode,None)
        reg,final,st=m.draws(state,PROTOCOL['draws_per_state'],seed)
        ft=st[:,2:4].sum(axis=1);p=float(np.mean(st[:,4]>0))
        r=dict(final=metrics(final,s['actual_final'],thresholds),regulation=metrics(reg,s['actual_reg'],thresholds),mean_final=final.mean(axis=0).tolist(),mean_reg=reg.mean(axis=0).tolist(),total_mcse=float(final.sum(axis=1).std(ddof=1)/np.sqrt(len(final))),ot_probability=p,ot_brier=(p-s['actual_ot'])**2,remaining_fta_mean=float(ft.mean()))
        if s.get('actual_remaining_fta') is not None:
            actual=sum(s['actual_remaining_fta']);q=np.quantile(ft,[.05,.95]);r['fta']=dict(actual=actual,mean=float(ft.mean()),bias=float(ft.mean()-actual),mae=float(abs(ft.mean()-actual)),coverage90=float(q[0]<=actual<=q[1]))
        out[variant]=r
    return s['state_id'],out

def main():
    verify_frozen();states=read(DATA/'states.json');base=read(DATA/'simulations.json');byid={r['state_id']:r for r in base};start=time.monotonic()
    if (DATA/'foul_repair_simulations.json').exists():rows=read(DATA/'foul_repair_simulations.json')
    else:
        with ProcessPoolExecutor(max_workers=4,mp_context=multiprocessing.get_context('spawn'),initializer=init) as pool:
            jobs=[pool.submit(one,s) for s in states]
            for i,job in enumerate(as_completed(jobs)):
                key,result=job.result();byid[key]['models'].update(result)
                if (i+1)%500==0:print('repaired model',i+1,'/',len(states),'seconds',round(time.monotonic()-start,1),flush=True)
        rows=sorted(byid.values(),key=lambda r:r['state_id']);write(DATA/'foul_repair_simulations.json',rows)
    primary_run.PROTOCOL={**PROTOCOL,'variants':VARIANTS}
    report=dict(created_at_utc=now(),protocol=read(HERE/'foul_repair_protocol.json'),years={},defaults_changed=False)
    for year in [2025,2026]:
        rr=[r for r in rows if r['season']==year and r['scope']=='random']
        slices={k:[r for r in rr if r['time_bucket']==k] for k in ['first_half','halftime','1200','300','120','60','30','15']}
        slices.update(late_under2=[r for r in rr if r['period']==2 and r['remaining']<=120],cold_early=[r for r in rr if r['time_bucket'] in ['first_half','halftime','1200'] and r['phase_centered_surprise']<-.15],hot_early=[r for r in rr if r['time_bucket'] in ['first_half','halftime','1200'] and r['phase_centered_surprise']>.15])
        report['years'][str(year)]=dict(overall=primary_run.aggregate(rr),slices={k:primary_run.aggregate(v) for k,v in slices.items()})
    report['tied_late']=primary_run.aggregate([r for r in rows if r['scope']=='tied_late'])
    report['files']={str(p.relative_to(ROOT)):sha(p) for p in [HERE/'foul_repair_protocol.json',HERE/'audit_fouls.py',HERE/'run_foul_repair.py',DATA/'development_offensive_repair.npz',DATA/'frozen_offensive_repair.npz',DATA/'foul_repair_simulations.json']}
    write(OUT/'foul_repair_summary.json',report);verify_frozen();print('repair evaluation complete',round(time.monotonic()-start,1),flush=True)

if __name__=='__main__':main()
