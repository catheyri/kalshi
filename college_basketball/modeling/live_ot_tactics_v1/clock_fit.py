"""Final-possession clock refinement, fitted only on 2024-2025 events."""
from context import *
from fit import exact_margin_bin
from behavior import time_bin, shot_bin
from numba import njit

TIME_PARENT=np.array([0,0,0,1,2,3,4,5,6])


@njit(cache=True)
def late_time_bin(r,period):
    if period==1:return 8
    if r<=3:return 0
    if r<=7:return 1
    if r<=15:return 2
    return time_bin(r,period)+2


@njit(cache=True)
def counts(rows):
    out=np.zeros((9,13,6,9))
    for e in rows:
        season,period,r,lead,sc,duration,action,ppp,pace,made,ao,ib,weight=e
        n=int(np.ceil(duration));mb=exact_margin_bin(lead)
        for j in range(n):
            tb=late_time_bin(max(0,r-j),int(period));sb=shot_bin(max(.1,sc-j))
            target=int(action)+1 if j==n-1 and action>=0 else 0
            out[tb,mb,sb,target]+=min(1.,max(0.,duration-j))*weight
    return out


def main():
    if (DATA/"clock_fitted.npz").exists():raise RuntimeError("Clock fit already frozen")
    raw=np.load(ROOT/"data/modeling/live_v1/training_rows.npz")
    e=raw["episodes"];e=e[np.isin(e[:,0],[2024,2025])];e=np.c_[e,np.ones(len(e))]
    extra=np.load(ROOT/"data/modeling/live_fouls_v2/added_episodes.npz")["episodes"]
    extra=extra[np.isin(extra[:,0],[2024,2025])]
    c=counts(e)+counts(extra)
    source=np.load(DATA/"fitted.npz")
    a={k:source[k][TIME_PARENT].copy() for k in ["hazards","make_probability","and_one","pppbase"]}
    parents={k:v.copy() for k,v in a.items()}
    shots=raw["shots"];shots=shots[np.isin(shots[:,0],[2024,2025])]
    tb=np.array([late_time_bin(x[2],int(x[1])) for x in shots])
    mb=np.array([exact_margin_bin(x[3]) for x in shots])
    diagnostics=[]
    for t in range(3):
        for m in range(3,10):
            a["hazards"][t,m]=(c[t,m]+120*a["hazards"][t,m])/(c[t,m].sum(axis=-1,keepdims=True)+120)
            for i,value in enumerate([2,3]):
                s=shots[(tb==t)&(mb==m)&(shots[:,4]==value)];made=s[s[:,5]==1]
                a["make_probability"][t,m,i]=(s[:,5].sum()+200*a["make_probability"][t,m,i])/(len(s)+200)
                a["and_one"][t,m,i]=(made[:,7].sum()+200*a["and_one"][t,m,i])/(len(made)+200)
                a["pppbase"][t,m,i]=(s[:,6].sum()+200*a["pppbase"][t,m,i])/(len(s)+200)
            selected=shots[(tb==t)&(mb==m)]
            diagnostics.append(dict(clock_bin=t,lead=m-6,shots=len(selected),three_share=float(np.mean(selected[:,4]==3))))
    np.savez_compressed(DATA/"clock_fitted.npz",**a,**{"parent_"+k:v for k,v in parents.items()},counts=c)
    held=raw["episodes"];held=held[held[:,0]==2026];hc=counts(np.c_[held,np.ones(len(held))])
    mask=np.zeros(hc.shape[:-1],bool);mask[:3,3:10,:]=True
    loss={k:float(-(hc[mask]*np.log(v[mask])).sum()/hc[mask].sum()) for k,v in [("margin_only",parents["hazards"]),("clock_and_margin",a["hazards"])]}
    write(OUT/"clock_fit.json",dict(created_at_utc=now(),training_seasons=[2024,2025],shot_diagnostics=diagnostics,
            heldout_2026_hazard_logloss=loss,heldout_exposure=float(hc[mask].sum()),fitted_sha256=sha(DATA/"clock_fitted.npz")))
    source=(HERE/"tactics_kernel.py").read_text()
    source=source.replace("from fit import exact_margin_bin","from fit import exact_margin_bin\nfrom clock_fit import late_time_bin")
    source=source.replace("tb = time_bin(s[R], period)","tb = late_time_bin(s[R], period)")
    (HERE/"clock_kernel.py").write_text(source)
    source=(HERE/"tactics_model.py").read_text();start=source.index("    def draws(");end=source.index("    def simulate(")
    header='''"""Final-possession clock and exact-margin repair."""
from context import *
from clock_kernel import run_paths


class ClockSimulator(VolumeSimulator):
    def __init__(self, repair_reference=True, parent=False):
        super().__init__("frozen",read(V2/"results/calibration.json")["parameters"],repair_reference)
        fit=np.load(DATA/"clock_fitted.npz")
        for key in ["hazards","make_probability","and_one","pppbase"]:
            self.arrays[key]=fit[("parent_" if parent else "")+key].copy()

'''
    tail='''    def simulate(self,*args,**kwargs):
        result,reg,final,stats=super().simulate(*args,**kwargs)
        result["model"]="live_ot_tactics_clock_v1_candidate"
        return result,reg,final,stats
'''
    (HERE/"clock_model.py").write_text(header+source[start:end]+tail)
    print("Final-clock held-out event log loss",loss,flush=True)


if __name__=="__main__":main()
