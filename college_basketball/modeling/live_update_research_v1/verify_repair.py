from support import *
from audit_fouls import repaired_episode
from rules import OFFENSIVE

def main():
    verify_frozen()
    prior=dict(period=1,remaining=600.,possession=0,shot_clock=25.,shot_clock_uncertain=False,phase='live',clock_running=True)
    f=dict(period=1,remaining=590.,kind='Commits Foul',side=0,player='42',foul=dict(kind='offensive',special=False))
    t=dict(period=1,remaining=590.,kind='Turnover',side=0,player='42',foul=None)
    e=repaired_episode(prior,[f,t]);assert e is not None and e['action']==OFFENSIVE and e['duration']==10
    assert repaired_episode(prior,[t,f])==e
    assert repaired_episode(prior,[f,{**t,'side':1}]) is None
    assert repaired_episode(prior,[f,{**t,'player':'43'}]) is None
    assert repaired_episode({**prior,'shot_clock_uncertain':True},[f,t]) is None
    assert repaired_episode({**prior,'shot_clock':5},[f,t]) is None
    assert repaired_episode(prior,[f,t,{**t,'kind':'Layup'}]) is None
    a=np.load(DATA/'offensive_foul_episodes.npz')['episodes']
    assert set(a[:,0])=={2024,2025} and np.all(a[:,6]==OFFENSIVE)
    for tag in ['development','frozen']:
        z=np.load(DATA/(tag+'_offensive_repair.npz'));np.testing.assert_allclose(z['hazards'].sum(axis=-1),1,atol=1e-12)
    original={r['state_id']:r for r in read(DATA/'simulations.json')}
    repair=read(DATA/'foul_repair_simulations.json')
    for r in repair:
        for model in PROTOCOL['variants']:assert r['models'][model]==original[r['state_id']]['models'][model]
    write(OUT/'repair_verification.json',dict(paired_event_recognition_cases=7,training_seasons=[2024,2025],added_episodes=len(a),original_simulation_rows_preserved=len(repair),frozen_files_unchanged=True,defaults_changed=False))
    print('repair verification passed',flush=True)

if __name__=='__main__':main()
