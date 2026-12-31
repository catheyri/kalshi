from pathlib import Path
import sys, os
for key in ['OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','VECLIB_MAXIMUM_THREADS']:
    os.environ[key]='1'
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE.parent/'live_v1'))
from common import read,write,sha,now,np,priors
from simulator import LiveSimulator
DATA=ROOT/'data/modeling/live_update_research_v1'
OUT=HERE/'results'
LIVE_DATA=ROOT/'data/modeling/live_v1'
PROTOCOL=read(HERE/'protocol.json')

def verify_frozen():
    for path,digest in read(HERE.parent/'live_v1/evaluation_freeze.json')['files'].items():
        assert sha(ROOT/path)==digest,path

def elapsed(s):
    return (s['period']-1)*1200+1200-s['remaining'] if s['period']<=2 else 2400+(s['period']-3)*300+300-s['remaining']

def bucket(s):
    if s['snapshot_kind']=='halftime':return 'halftime'
    if s['period']==1:return 'first_half'
    if s['period']>2:return 'overtime'
    return next(str(v) for v in [15,30,60,120,300,1200] if s['remaining']<=v)

def exposure(box):
    b=np.asarray(box,float)
    return b[:,0]+.44*b[:,1]-b[:,2]+b[:,3]

def state_for(s,variant,phase):
    if variant=='current100':return s
    out={k:v for k,v in s.items() if k!='observed_box'}
    if variant=='none' or 'observed_box' not in s:return out
    n=exposure(s['observed_box'])
    pts=np.asarray(s['observed_box'])[:,5]
    prior=np.asarray(s['ppp_prior'])
    offset=np.interp(elapsed(s),phase['elapsed'],phase['offset']) if variant.startswith('phase') else 0
    residual=pts-(prior+offset)*n
    if variant=='phase_shared500':
        delta=residual.sum()/(1000+n.sum())
    else:
        strength=100 if variant=='phase100' else 500
        delta=residual/(strength+n)
    out['ppp_prior']=np.maximum(.2,prior+delta).tolist()
    return out
