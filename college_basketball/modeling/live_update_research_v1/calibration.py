from support import *
from collections import defaultdict

def estimate(rows,getter):
    groups=defaultdict(list)
    for r in rows:
        value=getter(r)
        if value is not None:groups[r['game_id']].append(value)
    v=np.array([np.mean(x) for x in groups.values()])
    if not len(v):return None
    rng=np.random.default_rng(PROTOCOL['seed'])
    b=[v[rng.integers(len(v),size=len(v))].mean() for _ in range(2000)]
    return dict(mean=float(v.mean()),ci95=np.quantile(b,[.025,.975]).tolist(),games=len(v))

def main():
    rows=read(DATA/'simulations.json');out=dict(created_at_utc=now(),years={},defaults_changed=False)
    for year in [2025,2026]:
        selected=[r for r in rows if r['season']==year and r['scope']=='random']
        slices={label:[r for r in selected if r['time_bucket']==label] for label in ['first_half','halftime','1200','300','120','60','30','15']}
        out['years'][str(year)]={}
        for name,rr in slices.items():
            out['years'][str(year)][name]={variant:{'fta_bias':estimate(rr,lambda r:r['models'][variant].get('fta',{}).get('bias')),'ot_probability_bias':estimate(rr,lambda r:r['models'][variant]['ot_probability']-r['actual_ot'])} for variant in ['current100','none','phase100','phase500']}
    tied=[r for r in rows if r['scope']=='tied_late'];out['tied_late']={}
    for variant in ['current100','none','phase100','phase500']:
        bins=[]
        for lo,hi in [(0,.1),(.1,.2),(.2,.3),(.3,.4),(.4,.5),(.5,.6),(.6,1.01)]:
            rr=[r for r in tied if lo<=r['models'][variant]['ot_probability']<hi]
            if rr:bins.append(dict(predicted=float(np.mean([r['models'][variant]['ot_probability'] for r in rr])),observed=float(np.mean([r['actual_ot'] for r in rr])),games=len(rr)))
        out['tied_late'][variant]=dict(probability_bias=estimate(tied,lambda r:r['models'][variant]['ot_probability']-r['actual_ot']),bins=bins)
    write(OUT/'calibration.json',out)

if __name__=='__main__':main()
