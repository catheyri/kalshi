"""Proper scores plus separate OT-entry and OT-scoring diagnostics."""
from context import *
from scoring import quantities, FIELDS
from evaluate import metrics


def score(s, model, draws=2048):
    seed=(int(s["game_id"])+31*int(s["anchor_id"])+20270105)%(2**31-1)
    reg,final,st=model.draws(features(s),draws,seed)
    remaining=s["remaining"]+(1200 if s["period"]==1 else 0)
    center=np.asarray(s["score"])+np.asarray(s["mean_prior"])*remaining/2400
    thresholds=(np.floor(center.sum())+.5+np.array([-6,-3,0,3,6]),
                np.floor(center[0]-center[1])+.5+np.array([-6,-3,0,3,6]))
    prob=float(np.mean(st[:,4]>0))
    actual=s["actual_additional_ot"]
    end=reg.sum(axis=1) if s["period"]<=2 else st[:,42]
    actual_end=sum(s["actual_reg"]) if s["period"]<=2 else sum(s["score"])+s["actual_stats_period"][5]
    points=final.sum(axis=1)-end
    wp=float(np.mean(final[:,0]>final[:,1])); wa=int(s["actual_final"][0]>s["actual_final"][1])
    out=dict(final=metrics(final,s["actual_final"],thresholds),
             ot_probability=prob,ot_actual=actual,ot_brier=(prob-actual)**2,
             ot_logloss=-float(actual*np.log(max(prob,1/(2*draws)))+(1-actual)*np.log(max(1-prob,1/(2*draws)))),
             ot_points_expected=float(points.mean()),ot_points_actual=float(sum(s["actual_final"])-actual_end),
             ot_points_given_entry=float(points.mean()/prob) if prob else None,
             win_probability=wp,win_actual=wa,win_brier=(wp-wa)**2,
             quantities={},total_mcse=float(final.sum(axis=1).std(ddof=1)/np.sqrt(draws)))
    if s["period"]<=2:
        out["regulation"]=metrics(reg,s["actual_reg"],thresholds)
    for scope in ["final","regulation","period"]:
        if scope=="regulation" and s["period"]>2:continue
        values,actuals=quantities(s,reg,final,st,scope)
        if values is None:continue
        out["quantities"][scope]={field:dict(predicted=float(values[:,i].mean()),actual=float(actuals[i]),bias=float(values[:,i].mean()-actuals[i])) for i,field in enumerate(FIELDS)}
    return out
