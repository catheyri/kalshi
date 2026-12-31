"""Bound the existing court-location assumption after newly learned offensive fouls."""
from support import *
import inspect,importlib
import simulator as simulator_module

def main():
    # Generated derivative of the unchanged local kernel: one reset argument.
    source=inspect.getsource(simulator_module.run_paths.py_func)
    old='foul(s, offense, OFFENSIVE, 2, False, ftprob[defense])'
    assert source.count(old)==1
    source=source.replace('def run_paths(', 'def run_paths_clock20(',1).replace(old,'foul(s, offense, OFFENSIVE, 2, True, ftprob[defense])')
    path=HERE/'offensive_clock_kernel.py'
    path.write_text('"""Generated for isolated clock sensitivity; no production changes."""\nfrom simulator import *\n\n'+source)
    sys.path.insert(0,str(HERE));kernel=importlib.import_module('offensive_clock_kernel')
    original=simulator_module.run_paths
    model=LiveSimulator('frozen');model.arrays['hazards']=np.load(DATA/'frozen_offensive_repair.npz')['hazards']
    pool=[s for s in read(DATA/'states.json') if s['season']==2026 and s['snapshot_kind']=='halftime' and s['scope']=='random']
    rng=np.random.default_rng(PROTOCOL['seed']);states=[pool[i] for i in rng.choice(len(pool),100,replace=False)]
    rows=[]
    try:
        for s in states:
            seed=(int(s['game_id'])+int(s['anchor_id'])*31+PROTOCOL['seed'])%(2**31-1)
            features=state_for({k:v for k,v in s.items() if not k.startswith('actual_')},'none',None)
            r=dict(game_id=s['game_id'])
            for label,fn in [('clock30',original),('clock20',kernel.run_paths_clock20)]:
                simulator_module.run_paths=fn
                _,final,stats=model.draws(features,PROTOCOL['draws_per_state'],seed)
                r[label]=dict(mean_total=float(final.sum(axis=1).mean()),mean_margin=float((final[:,0]-final[:,1]).mean()),mean_fta=float(stats[:,2:4].sum(axis=1).mean()))
            rows.append(r)
    finally:simulator_module.run_paths=original
    summary={key:float(np.mean([r['clock30'][key]-r['clock20'][key] for r in rows])) for key in ['mean_total','mean_margin','mean_fta']}
    write(OUT/'offensive_clock_sensitivity.json',dict(games=len(rows),difference_clock30_minus_clock20=summary,rows=rows,interpretation='Bounds on the existing reset assumption, not a learned court-location mixture. Primary repair comparison preserves the original legal engine. Court position remains unobserved.',rule_source='https://ncaaorg.s3.amazonaws.com/championships/sports/basketball/rules/men/2023-24PRMBB_TableCrewReferenceSheet.pdf',kernel_sha256=sha(path),defaults_changed=False))
    verify_frozen();print(summary,flush=True)

if __name__=='__main__':main()
