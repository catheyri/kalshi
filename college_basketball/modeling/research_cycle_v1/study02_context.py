from common import *

if __name__=='__main__':
    candidates=[{'name':'baseline'}]
    for remove in ['conference','season_progress','neutral','strength_mismatch']:
        candidates.append({'name':'without_'+remove,'features':[f for f in BASE if f!=remove]})
    candidates.append({'name':'without_rotation','features':BASE[:4]})
    adjusted=[f for f in BASE if f!='strength_mismatch']+['adjusted_mismatch']
    candidates += [{'name':'adjusted_strength','features':adjusted},
        {'name':'calendar_spline','features':BASE+['jan_hinge','march_hinge']},
        {'name':'rest','features':BASE+['short_rest','rest_sum']},
        {'name':'repeat_opponent','features':BASE+['repeat_opponent']},
        {'name':'full_context','features':adjusted+['jan_hinge','march_hinge','short_rest','rest_sum','repeat_opponent']}]
    selected,_=study_mean('02_context',candidates)
    features=next(s.get('features',BASE) for s in candidates if s['name']==selected)
    study_mean('02_context_drift',[{'name':f'std_{s}','features':features,'monthly_std':s} for s in [0.,.5,1.,2.]])
