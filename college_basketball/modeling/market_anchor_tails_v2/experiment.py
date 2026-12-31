"""Isolated stronger-anchor and final-outcome-tail experiment."""
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
OLD=HERE.parent/"market_priors_v1"
sys.path.insert(0,str(OLD))
import market_context as old
from market_context import ROOT,read,write,sha,now,np,EDGE,ARCHIVE,records,inputs,pregame,ot_context
from anchor_model import fit,adjusted,draw,MODELS
from score import crps,average,paired,metrics
DATA=ROOT/"data/modeling/market_anchor_tails_v2"
OUT=HERE/"results"
SEED=20270124
PRIMARY=["pregame","p1_600","halftime","p2_600","p2_300","p2_240"]
DIAGNOSTICS=["p2_120"]
CHECKPOINTS=PRIMARY+DIAGNOSTICS
VARIANTS=["winner_50","winner_75","winner_100","joint_50","joint_75","joint_100"]
PHASES=["pregame","first_half","halftime","second_half"]


def phase(cp):
    return cp if cp in ["pregame","halftime"] else "first_half" if cp.startswith("p1_") else "second_half"


def verify():
    old.verify()
    manifest=read(OLD/"results/artifact_manifest.json")
    for path,h in manifest["files"].items():
        assert sha(ROOT/path)==h,path


def initialize():
    # Only the promoted V2 engine; the clock/tactics candidate is not retuned.
    MODELS["default"]=old.VolumeSimulator("frozen",read(old.V2/"results/calibration.json")["parameters"],False)
    assert MODELS["default"].bundle["in_game_efficiency_prior_possessions"]==0


def shifts(anchor,variant):
    name,percent=variant.split("_")
    a=anchor[name];weight=int(percent)/100
    return weight*a["d"],weight*a["c"]


def simulate(job):
    gid,states,anchor=job
    arrays={};keys=[]
    for cp,s in states:
        assert set(s)<=old.INPUT_FIELDS
        seed=(int(gid)+SEED+1000003+CHECKPOINTS.index(cp)*31013)%(2**31-1)
        for v in VARIANTS:
            d,c=shifts(anchor,v)
            final,ot=draw(MODELS["default"],adjusted(s,d,c),2048,seed,cp=="pregame")
            assert np.all(final>=np.asarray(s["score"])) and not np.any(final[:,0]==final[:,1])
            key=cp+"__"+v;arrays[key]=final.astype(np.int16);arrays[key+"__ot"]=ot;keys.append(key)
    path=DATA/"draws"/(gid+".npz")
    np.savez_compressed(path,**arrays)
    return dict(game_id=gid,keys=keys,draws=2048,sha256=sha(path))
