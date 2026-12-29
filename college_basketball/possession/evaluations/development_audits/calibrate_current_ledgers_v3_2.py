"""Run from repo root; known3671 only; no fresh outcomes or reference gates."""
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
from isolated_ft import mark_isolated_made_ft_counts
from basket_foul_phases import model_basket_foul_phases
from ordinary_ft_phase_order import constrain_ordinary_ft_phases
from source_control_dependencies import constrain_from_turnover_shots
from endpoint_time import preserve_endpoint_times
from source_normalization import canonicalize
from cross_source import cross_source_penalty_clocks
from held_awards import cross_source_held_awards
from source_type_repairs import corroborate_untyped_fouls
from event_alignment import cross_source_scoring_foul_phases
from native_rebound_intervals import cross_source_rebound_intervals
from count_ledger import certify_counts
from evaluate_v3_2 import state_hashes
p=Path('college_basketball/possession')
selection=json.load(open(p/'selection_v3_2.json'));ids=selection['excluded_game_ids']
assert len(ids)==len(set(ids))==3671 and not set(ids)&{g['game_id'] for g in selection['holdout']}
c=duckdb.connect('college_basketball/data/bulk/basketball.duckdb',read_only=True,
                 config={'threads':2,'memory_limit':'1GB'})

def grouped_rows(dataset,key):
 cursor=c.cursor()
 query=cursor.execute(f'select * from {dataset} where cast({key} as varchar) in (select unnest(?)) order by {key},game_play_number',[ids])
 columns=[x[0] for x in query.description]
 def rows():
  while batch:=query.fetchmany(2000):
   for row in batch:yield dict(zip(columns,row))
 from itertools import groupby
 for gid,group in groupby(rows(),key=lambda row:str(row[key])):
  yield gid,list(group)
 cursor.close()

hashes=state_hashes()
ncaa_groups=grouped_rows('ncaa_pbp','espn_game_id')
espn_groups=iter(grouped_rows('espn_pbp','game_id'))
espn_next=next(espn_groups,None)
summary=collections.Counter();mismatch=[];seen=set()
for index,(gid,raw_rows) in enumerate(ncaa_groups):
 seen.add(gid)
 while espn_next is not None and espn_next[0]<gid:espn_next=next(espn_groups,None)
 reference_rows=espn_next[1] if espn_next is not None and espn_next[0]==gid else []
 raw,_=corroborate_untyped_fouls(raw_rows,reference_rows);raw,_=cross_source_penalty_clocks(raw,reference_rows);raw,_=cross_source_held_awards(raw,reference_rows);raw,_=cross_source_scoring_foul_phases(raw,reference_rows);raw,_=cross_source_rebound_intervals(raw,reference_rows);raw,repairs=canonicalize(raw);es=normalize(raw,lambda *a,**kw:None);aa=prepare(es,lambda *a,**kw:None,lambda *a:None);aa,resolved=repair_actions(aa,es,lambda *a,**kw:None,lambda *a:None);aa=ordinary_award_evidence(aa,es,lambda *a,**kw:None,lambda *a:None);aa=model_basket_foul_phases(aa,es,lambda *a:None);aa=constrain_rebound_foul_awards(aa,es,lambda *a,**kw:None,lambda *a:None);aa=constrain_technical_turnover_alternatives(aa,es,lambda *a,**kw:None,lambda *a:None);aa=constrain_deadball_awards(aa,es,lambda *a,**kw:None,lambda *a:None);aa=infer_held_rebound_awards(aa,es,lambda *a,**kw:None,lambda *a:None);aa=infer_held_control_retention(aa,es,lambda *a,**kw:None,lambda *a:None);aa=refresh_ordinary_foul_awards(aa,es,lambda *a,**kw:None,lambda *a:None)
 aa=mark_isolated_made_ft_counts(aa,es,lambda *a:None)
 aa=constrain_ordinary_ft_phases(aa,raw,reference_rows,lambda *a:None)
 aa=constrain_from_turnover_shots(aa,es,lambda *a:None)
 aa=preserve_endpoint_times(aa,lambda *a:None)
 teams=[raw[0]['home'],raw[0]['away']];periods=sorted({e['period'] for e in es})
 for period in periods:
  actions=[a for a in aa if a['period']==period];si=[];graph=solve(actions,teams,[period],lambda code,*a,**kw:si.append(code),lambda *a:None)
  if graph is None and set(si)=={'no_consistent_event_order'}:
   wide=control_windows(actions,lambda *a:None)
   if wide is not None:
    si=[]
    graph=solve(wide,teams,[period],lambda code,*a,**kw:si.append(code),lambda *a:None)
  r=certify_counts(aa,es,teams,[period],accounted_held_awards=True)
  summary['periods']+=1;summary['ledger_eligible' if r['eligible'] else r['reason']]+=1
  if graph is not None and r['eligible']:
   summary['overlap']+=1
   if tuple(graph['period_counts'][0])!=tuple(r['period_counts'][0]):mismatch.append({'game_id':gid,'period':period,'graph_counts':graph['period_counts'],'ledger':r})
  if graph is None and r['eligible']:
   summary['ledger_only_diagnostic_periods']+=1
   summary['graph_ambiguous_diagnostics_not_eligible' if 'ambiguous_possession_count' in si else 'potential_chronology_only_certificates']+=1
 if index%100==0:print(index,dict(summary),len(mismatch),flush=True)
assert seen==set(ids), 'Known calibration missing one or more NCAA games.'
print('FINAL',dict(summary),'MISMATCHES',[(m['game_id'],m['period'],m['graph_counts'],m['ledger']['period_counts']) for m in mismatch],flush=True)
end_hashes=state_hashes()
if hashes!=end_hashes:raise SystemExit('Bundle changed; no final calibration written.')
(p/'current_ledger_calibration_v3_2.json').write_text(json.dumps({'engine_hashes':hashes,'end_hashes':end_hashes,'bundle_unchanged_during_run':True,'summary':dict(summary),'mismatches':mismatch,'script_sha256':__import__('hashlib').sha256(Path(__file__).read_bytes()).hexdigest(),'description':'All3671 previously inspected games only; current default prepared actions after source-type/penalty-clock/held-award/native-FT-phase/native-rebound-interval evidence and ordinary/rebound-foul/deadball/named-held-rebound/held-control/technical-control/refreshed-foul/basket-phase/corroborated-FT-phase/from-turnover/endpoint-time helpers, graph versus two-ledger counts. Independent event-alignment fallback is not applied. Preparation and source eligibility gates are not assessed. No ambiguous penalty assignment is selected for direct ledgers; production assignment variants require full graphs.'},indent=2)+'\n')

if mismatch:
 raise SystemExit('Calibration requires review; do not freeze a changed bundle or inconsistent proof.')
