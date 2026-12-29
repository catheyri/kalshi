"""Run from repo root; known1671 only; no fresh outcomes or reference gates."""
import sys,json,duckdb,collections
from pathlib import Path
sys.path.insert(0,'college_basketball/possession')
from reconstruct import normalize
from ordering import prepare,solve
from control_repairs import repair_actions,control_windows
from additional_control import ordinary_award_evidence,refresh_ordinary_foul_awards
from rebound_foul_awards import constrain_rebound_foul_awards
from held_control_evidence import infer_held_control_retention
from deadball_awards import constrain_deadball_awards
from held_rebound_awards import infer_held_rebound_awards
from penalty_control_repairs import constrain_technical_turnover_alternatives
from source_normalization import canonicalize
from cross_source import cross_source_penalty_clocks
from held_awards import cross_source_held_awards
from count_ledger import certify_counts
from evaluate_v3 import state_hashes
p=Path('college_basketball/possession')
selection=json.load(open(p/'selection_v3.json'));ids=selection['excluded_game_ids']
assert len(ids)==len(set(ids))==1671 and not set(ids)&{g['game_id'] for g in selection['holdout']}
c=duckdb.connect('college_basketball/data/bulk/basketball.duckdb',read_only=True)
query=c.execute('select * from ncaa_pbp where cast(espn_game_id as varchar) in (select unnest(?)) order by espn_game_id,game_play_number',[ids]);cols=[x[0] for x in query.description];rows=query.fetchall();by=collections.defaultdict(list)
for row in rows:
 value=dict(zip(cols,row));by[str(value['espn_game_id'])].append(value)
query=c.execute('select * from espn_pbp where cast(game_id as varchar) in (select unnest(?)) order by game_id,game_play_number',[ids]);cols=[x[0] for x in query.description];rows=query.fetchall();refs=collections.defaultdict(list)
for row in rows:
 value=dict(zip(cols,row));refs[str(value['game_id'])].append(value)
summary=collections.Counter();mismatch=[];hashes=state_hashes()
for index,gid in enumerate(ids):
 raw,_=cross_source_penalty_clocks(by[gid],refs[gid]);raw,_=cross_source_held_awards(raw,refs[gid]);raw,repairs=canonicalize(raw);es=normalize(raw,lambda *a,**kw:None);aa=prepare(es,lambda *a,**kw:None,lambda *a:None);aa,resolved=repair_actions(aa,es,lambda *a,**kw:None,lambda *a:None);aa=ordinary_award_evidence(aa,es,lambda *a,**kw:None,lambda *a:None);aa=constrain_rebound_foul_awards(aa,es,lambda *a,**kw:None,lambda *a:None);aa=constrain_technical_turnover_alternatives(aa,es,lambda *a,**kw:None,lambda *a:None);aa=constrain_deadball_awards(aa,es,lambda *a,**kw:None,lambda *a:None);aa=infer_held_rebound_awards(aa,es,lambda *a,**kw:None,lambda *a:None);aa=infer_held_control_retention(aa,es,lambda *a,**kw:None,lambda *a:None);aa=refresh_ordinary_foul_awards(aa,es,lambda *a,**kw:None,lambda *a:None)
 teams=[raw[0]['home'],raw[0]['away']];periods=sorted({e['period'] for e in es})
 for period in periods:
  actions=[a for a in aa if a['period']==period];si=[];graph=solve(actions,teams,[period],lambda code,*a,**kw:si.append(code),lambda *a:None)
  if graph is None and set(si)=={'no_consistent_event_order'}:
   wide=control_windows(actions,lambda *a:None)
   if wide is not None:graph=solve(wide,teams,[period],lambda *a,**kw:None,lambda *a:None)
  r=certify_counts(aa,es,teams,[period],accounted_held_awards=True)
  summary['periods']+=1;summary['ledger_eligible' if r['eligible'] else r['reason']]+=1
  if graph is not None and r['eligible']:
   summary['overlap']+=1
   if tuple(graph['period_counts'][0])!=tuple(r['period_counts'][0]):mismatch.append({'game_id':gid,'period':period,'graph_counts':graph['period_counts'],'ledger':r})
  if graph is None and r['eligible']:summary['additional_periods']+=1
 if index%100==0:print(index,dict(summary),len(mismatch),flush=True)
print('FINAL',dict(summary),'MISMATCHES',[(m['game_id'],m['period'],m['graph_counts'],m['ledger']['period_counts']) for m in mismatch],flush=True)
(p/'current_ledger_calibration.json').write_text(json.dumps({'engine_hashes':hashes,'end_hashes':state_hashes(),'bundle_unchanged_during_run':hashes==state_hashes(),'summary':dict(summary),'mismatches':mismatch,'description':'All1671 previously inspected games only; current prepared actions after cross-source penalty-clock/held-award evidence and ordinary/rebound-foul/deadball/named-held-rebound/held-control/technical-control/refreshed-foul helpers, graph versus two-ledger counts. Independent event-alignment fallback is not applied. Preparation and source eligibility gates are not assessed.'},indent=2)+'\n')

if mismatch or hashes != state_hashes():
 raise SystemExit('Calibration requires review; do not freeze a changed bundle or inconsistent proof.')
