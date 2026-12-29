from pathlib import Path
from copy import deepcopy
from unittest.mock import patch
import sys,duckdb,json,hashlib,datetime
sys.path.insert(0,str(Path('college_basketball/possession').resolve()))
import ordering,isolated_ft
from validate import read_rows,DATASETS,check_game
c=duckdb.connect('college_basketball/data/bulk/basketball.duckdb',read_only=True)
tables={t:read_rows(c,f'select * from {"ncaa_pbp" if t=="ncaa_pbp" else t} where cast({"espn_game_id" if t.startswith("ncaa") else "game_id"} as varchar)=?',['401721744']) for t in DATASETS}
original_transitions=ordering.transitions
original_mark=isolated_ft.mark_isolated_made_ft_counts
saved={}
def capture(actions,events,repair):
 result=original_mark(actions,events,repair)
 saved.update(actions=deepcopy(result),events=deepcopy(events))
 return result
with patch('isolated_ft.mark_isolated_made_ft_counts',capture):base,bq=check_game(tables)
teams=[base['home'],base['away']]
print('TEAMS',teams,'BASE',base['ordering_status'],base['counts'])
print('ACTIONS',[(a['id'],a['kind'],a['team'],a['time'],a.get('observed_foul_award'),a.get('retention_candidate')) for a in saved['actions'] if a['id'] in [57,58,60,241,242,243,244]])
def phase_transitions(state,action,teams,length,**kwargs):
 opts=original_transitions(state,action,teams,length,**kwargs)
 if action['id']==58 and state==(teams.index('Brown'),-1):
  opts.append(((teams.index('Penn'),-1),teams.index('Brown'),-1))
 return opts
report={'game_id':'401721744','cohort':'known only','created_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'team_order':teams,'known2_certificate_period_counts':[[33,33],[33,32]],'source_events':[{k:e.get(k) for k in ['id','period','time','kind','type','team','player','text','result']} for e in saved['events'] if e['id'] in [56,57,58,59,60,61,240,241,242,243,244,245]],'interpretations':{'retained_basket':'Actual explicit loose-ball foul58 may interrupt scorer57 while shot is in flight; no missing attempt is invented.','after_basket_foul':'REJECTED historical experiment: bare inbound entitlement after basket57 does not prove a new Brown offensive possession. The added foul58 ending is unsupported and is not an admissible count interpretation.','both':'REJECTED historical combined experiment: includes the unsupported post-basket extra-ending branch. Preserve only as audit history, not as evidence of two admissible historical counts.'},'experiments':[]}
for horn_guard in [False,True]:
 for variant in ['retained_basket','after_basket_foul','both']:
  aa=deepcopy(saved['actions'])
  for a in aa:
   if a['id']==57 and variant in ['retained_basket','both']:a['retention_candidate']=True
   if a['id']==242 and horn_guard:a['must_follow_ids']=sorted(set(a.get('must_follow_ids',[])+[244]))
  def restricted(state,action,teams,length,**kwargs):
   opts=phase_transitions(state,action,teams,length,**kwargs) if variant in ['after_basket_foul','both'] else original_transitions(state,action,teams,length,**kwargs)
   if action['id']==57 and variant=='retained_basket':opts=[o for o in opts if o[1]<0]
   return opts
  with patch('ordering.transitions',restricted):
   issues=[]
   widened=__import__('control_repairs').control_windows(aa,lambda *a:None) or aa
   sol=ordering.solve(widened,teams,[1,2],lambda code,ids=None,detail=None:issues.append({'code':code,'ids':ids,'detail':detail}),lambda *a:None)
  entry={'horn_turnover_before_shot':horn_guard,'phase':variant,'period_counts':sol['period_counts'] if sol else None,'issues':issues,'admissibility':'source_supported_counterexample' if variant=='retained_basket' else 'rejected_unsupported_extra_ending','reason':'Optional retained-basket phase uses the actual loose-ball foul and does not invent a new offensive possession.' if variant=='retained_basket' else 'Bare same-clock inbound entitlement is insufficient to establish another offensive possession; this synthetic extra-ending branch is retained only as history.'}
  if sol:
   entry['p1_final_owner']=sol['periods'][0]['final_owner']
   entry['p1_complete_witness']=[{'action_id':st['action']['id'],'kind':st['action']['kind'],'team':st['action']['team'],'time':st['action']['time'],'source_event_ids':[e['id'] for e in st['action']['events']],'before':st['before'],'after':st['after'],'ended':st['ended'],'started':st['started']} for st in sol['periods'][0]['path']]
  report['experiments'].append(entry)

report['finding']='The source-supported retained-basket path gives P1 Brown33/Penn32 and is the valid counterexample to the old ledger33/33. This is not video-ground-truth validation. The experimental34/33 extra-ending path and combined two-phase ambiguity are rejected: bare same-clock inbound entitlement does not prove a new offensive possession. Preserve those experiments only as history. The horn prerequisite does not change the valid33/32 counterexample.'
report['limits']='Only retained_basket is a source-supported count counterexample. Other branch families are rejected experimental history; none is asserted video-ground-truth. All source events, FT attempts, shooter identities, points and statistical totals are unchanged. No production code or inputs are edited.'
report['script_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
p=Path(__file__).with_name('brown_penn_count_counterexample_v3_1.json');p.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n');print(p)
