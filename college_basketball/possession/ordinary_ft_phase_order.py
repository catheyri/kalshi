"""Preserve corroborated ordinary FT phases through rebound clock windows.

Only actual complete numbered attempts, one ordinary foul, and the named drawn
player establish an award. Both raw feeds must agree on identities, clocks and
relative phase sequence. No provider possession fields or box totals are used.
Dependencies constrain distinct-clock phases only; no order is guessed within
one displayed clock. All raw rows and original statistics remain unchanged.
"""
from collections import defaultdict,Counter
import copy,re
from event_alignment import _ncaa_identity,_espn_identity,_seconds,_name

def _ftref(row):
 m=re.fullmatch(r'(.+?)\s+(made|makes|missed|misses)\s+free\s*throw(?:\s+([123])\s*(?:of|/|-of-)\s*([123]))?\s*\.?',row.get('text') or '',re.I)
 if not m:return None
 player,verb,number,total=m.groups();result='made' if verb.casefold() in ['made','makes'] else 'missed'
 if result=='made' and row.get('score_value') not in [None,1]:return None
 return (row.get('period_number'),str(row.get('team_id')),_name(player),number,total,result)

class Preserver:
 def __init__(self,raw,refs):
  self.rows={r['game_play_number']:r for r in raw};self.refs=refs;self.require_espn=True
  self.by_clock=defaultdict(list);self.rby_clock=defaultdict(list)
  for r in raw:self.by_clock[(r.get('period'),_seconds(r.get('clock')))].append(r)
  for r in refs:self.rby_clock[(r.get('period_number'),_seconds(r.get('clock_display_value')))].append(r)
 def _refphase(self,rows,foul):
  clock=(rows[0]['period'],_seconds(rows[0]['clock']));refs=self.rby_clock[clock]
  keys=[_ncaa_identity(r) for r in rows];fk=_ncaa_identity(foul)
  if not fk or any(k is None for k in keys) or len({k[:3] for k in keys})!=1:return None
  rf=[r for r in refs if _espn_identity(r)==fk]
  if len(rf)!=1 or sum('foul' in (r.get('text') or '').casefold() for r in refs)!=1:return None
  rs=[(r,_ftref(r)) for r in refs if _ftref(r)]
  if len(rs)!=len(rows) or {x[:3] for r,x in rs}!={keys[0][:3]}:return None
  if Counter(x[-1] for r,x in rs)!=Counter(k[5] for k in keys):return None
  numbered=[x[3] is not None for r,x in rs]
  if any(numbered):
   if not all(numbered):return None
   if {(f'{x[3]}of{x[4]}',x[-1]) for r,x in rs}!={(k[4],k[5]) for k in keys}:return None
  try:
   seq=[int(rf[0]['sequence_number'])]+[int(r['sequence_number']) for r,x in rs]
  except (KeyError,ValueError,TypeError):return None
  if len(set(seq))!=len(seq):return None
  return {'range':(min(seq),max(seq)), 'event_ids':[rf[0].get('id')]+[r.get('id') for r,x in rs]}
 def _phase(self,trip,actions):
  if trip['kind']!='ft_trip':return None
  events=trip.get('events',[]);n=trip.get('attempts')
  if n not in (2,3) or len(events)!=n or any(e['kind']!='ft' or e.get('attempts')!=n or e.get('canonical_clock') for e in events):return None
  if any(e.get('attempt') not in range(1,n+1) for e in events):return None
  if sorted(e.get('attempt') for e in events)!=list(range(1,n+1)):return None
  if any((e.get('player'),e.get('team'))!=(trip['player'],trip['team']) for e in events):return None
  orig={e.get('time') for e in events}
  if len(orig)!=1:return None
  time=next(iter(orig));period=trip['period'];clock=(period,1200-time if period<=2 else 300-time)
  rows=[self.rows[e['id']] for e in events];bucket=self.by_clock[clock]
  fouls=[r for r in bucket if r.get('event_type')=='Commits Foul']
  fts=[r for r in bucket if r.get('event_type')=='Free Throw']
  if len(fouls)!=1 or {r['game_play_number'] for r in fts}!={e['id'] for e in events}:return None
  f=fouls[0];low=(f.get('event_description')or'').casefold();key=_ncaa_identity(f)
  if not key or key[3:5]!=('foul','personal') or f['event_team']==trip['team']:return None
  if not (re.search(rf'\b{n}freethrow\b',low) or(n==2 and 'oneandone' in low)):return None
  drawn=[r for r in bucket if r.get('event_type')=='Draw Foul' and r['event_team']==trip['team'] and _name((r.get('event_description')or'').split(',',1)[0])==_name(trip['player'])]
  if len(drawn)!=1:return None
  fa=[a for a in actions if a['id']==f['game_play_number'] and a['kind']=='foul' and not a.get('retained_ball_award')]
  if len(fa)!=1:return None
  sourceids=[r['game_play_number'] for r in rows+[f,drawn[0]]]
  ref_range=self._refphase(rows,f)
  if self.require_espn and ref_range is None:return None
  return {'action':trip,'foul':fa[0],'time':time,'ids':sourceids,'refs':ref_range,'ft_ids':[e['id'] for e in events],'drawn_id':drawn[0]['game_play_number']}
 def apply(self,actions):
  result=copy.deepcopy(actions);phases=[p for a in result if(p:=self._phase(a,result))];edges=[]
  def add(earlier,later,evidence):
   if earlier['id'] in later.get('must_follow_ids',[]):return
   later['must_follow_ids']=sorted(set(later.get('must_follow_ids',[])+[earlier['id']]))
   edges.append({'before':earlier['id'],'after':later['id'],'period':later['period'],'evidence':evidence})
  for p in phases:
   for a in result:
    if a['kind']!='fg' or a['period']!=p['action']['period'] or abs(a.get('raw_time',a['time'])-p['time'])>10:continue
    ev=a.get('events',[])
    if len(ev)!=1 or ev[0].get('canonical_clock') or ev[0]['time']==p['time']:continue
    row=self.rows[a['id']];key=_ncaa_identity(row)
    if not key:continue
    refs=[r for r in self.rby_clock[(row['period'],_seconds(row['clock']))] if _espn_identity(r)==key]
    rr=None
    if len(refs)==1:
     try:rr=int(refs[0]['sequence_number'])
     except(TypeError,ValueError,KeyError):pass
    if self.require_espn and(rr is None or p['refs'] is None):continue
    evidence={'ft_event_ids':p['ft_ids'],'foul_event_id':p['foul']['id'],'drawn_event_id':p['drawn_id'],'fg_event_id':a['id'],'ft_original_time':p['time'],'fg_original_time':ev[0]['time'],'corroborated':rr is not None and p['refs'] is not None, 'reference_event_ids':p['refs']['event_ids']+[refs[0].get('id')]}
    if p['time']<ev[0]['time'] and max(p['ids'])<a['id'] and(not self.require_espn or p['refs']['range'][1]<rr):
     add(p['foul'],p['action'],evidence);add(p['action'],a,evidence)
    elif ev[0]['time']<p['time'] and a['id']<min(p['ids']) and(not self.require_espn or rr<p['refs']['range'][0]):
     add(a,p['foul'],evidence);add(p['foul'],p['action'],evidence)
  for p in phases:
   for q in phases:
    if p['action']['period']!=q['action']['period'] or abs(p['time']-q['time'])>10 or not p['time']<q['time']:continue
    if max(p['ids'])>=min(q['ids']):continue
    if self.require_espn and(p['refs'] is None or q['refs']is None or p['refs']['range'][1]>=q['refs']['range'][0]):continue
    evidence={'first_ft_event_ids':p['ft_ids'],'second_ft_event_ids':q['ft_ids'],'first_original_time':p['time'],'second_original_time':q['time'],'foul_event_ids':[p['foul']['id'],q['foul']['id']],'drawn_event_ids':[p['drawn_id'],q['drawn_id']],'corroborated':p['refs']is not None and q['refs']is not None, 'reference_event_ids':p['refs']['event_ids']+q['refs']['event_ids']}
    add(p['foul'],p['action'],evidence);add(p['action'],q['foul'],evidence);add(q['foul'],q['action'],evidence)
  return result,edges


def constrain_ordinary_ft_phases(actions, rows, reference_events, repair):
    """Attach positive phase dependencies before any clock window is widened.

    Only pairs within the existing maximum10-second rebound-window span are
    candidates. Strict different-clock solving is unchanged; a later window
    must retain these separately corroborated non-rebound phase relationships.
    """
    if not rows or not reference_events:
        return actions
    left={str(r.get('espn_game_id')) for r in rows}
    right={str(r.get('game_id')) for r in reference_events}
    if len(left)!=1 or left!=right or 'None' in left:
        return actions
    result, edges=Preserver(rows, reference_events).apply(actions)
    for edge in edges:
        evidence=edge['evidence']
        ids={edge['before'],edge['after']}
        for key in ['ft_event_ids','first_ft_event_ids','second_ft_event_ids','foul_event_ids','drawn_event_ids']:
            ids.update(evidence.get(key,[]))
        if 'foul_event_id' in evidence:ids.add(evidence['foul_event_id'])
        if 'drawn_event_id' in evidence:ids.add(evidence['drawn_event_id'])
        repair('corroborated_ordinary_ft_phase_order', [{'id':eid} for eid in sorted(ids)],
               {**edge,'rule':'Complete ordinary FT award and distinct-clock live phase agree in both raw event feeds. Preserve this phase order when a rebound-clock window merges their buckets; no same-clock event order, missing event or statistical count is invented.'})
    return result
