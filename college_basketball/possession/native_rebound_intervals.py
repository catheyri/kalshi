"""Source-supported intervals for misplaced named rebound timestamps.

Exact NCAA/ESPN identities and original clocks match one-to-one. Adjacent
native ESPN control records establish miss -> rebound -> next field goal,
same-team live turnover, or opposing ordinary foul with a named beneficiary;
provider-repaired order and possession columns are never consulted. Only the
rebound is placed at the later interval boundary for constraint solving. This
is an uncertain interval, not an asserted exact event time or video proof.
"""
from collections import defaultdict,Counter
from copy import deepcopy
from event_alignment import _ncaa_identity,_espn_identity,_seconds
FG={'Three Point Jumper','Two Point Jumper','Layup','Dunk','Hook','Tip In'}
LIVE=FG|{'Free Throw','Offensive Rebound','Defensive Rebound','Turnover','won Jumpball','Commits Foul','Draw Foul'}
def identity(row,reference=False):
 k=_espn_identity(row)if reference else _ncaa_identity(row)
 if k and k[3]=='fg'and'tip'in(row.get('text'if reference else'event_description')or'').casefold():k=(*k[:4],'tip',*k[5:])
 return k

def _propose(rows,refs):
 out=deepcopy(rows);proofs=[]
 left={str(r.get('espn_game_id'))for r in rows};right={str(r.get('game_id'))for r in refs}
 if len(left)!=1 or left!=right or 'None'in left:return out,[]
 ni,ri=defaultdict(list),defaultdict(list);sequences=Counter();periods=defaultdict(list);invalid_periods=set()
 for r in out:
  k=identity(r)
  if k:ni[(k,_seconds(r.get('clock')))].append(r)
 for r in refs:
  k=identity(r,True)
  typ=(r.get('type_text')or'').lower().replace(' ','')
  admin=any(word in typ for word in ['substitution','timeout','endperiod','startperiod','startgame','endgame','block'])
  core=bool(k) or not admin
  try:
   native=r['sequence_number'];seq=int(native)
   if isinstance(native,bool) or str(native).strip()!=str(seq):raise ValueError('Nonintegral native sequence')
  except(ValueError,TypeError,KeyError):
   if core:invalid_periods.add(r.get('period_number'))
   continue
  sequences[(r.get('period_number'),seq)]+=1
  k=identity(r,True)
  if k:ri[(k,_seconds(r.get('clock_display_value')))].append(r)
  if core:periods[r.get('period_number')].append(r)
 for p,rr in periods.items():rr.sort(key=lambda r:int(r['sequence_number']))
 for rebound in out:
  if rebound.get('event_type')not in ['Offensive Rebound','Defensive Rebound']or rebound.get('_canonical_clock')or rebound.get('period')in invalid_periods:continue
  rk=identity(rebound);rt=_seconds(rebound.get('clock'));matches=ri.get((rk,rt),[])
  if not rk or rt is None or len(matches)!=1 or len(ni[(rk,rt)])!=1:continue
  rr=periods.get(rebound['period'],[]);ref=matches[0]
  if ref not in rr:continue
  i=rr.index(ref)
  if not 0<i<len(rr)-1:continue
  before,after=rr[i-1],rr[i+1];bk,ak=identity(before,True),identity(after,True)
  if not bk or not ak or bk[3]!='fg' or bk[5]!='missed' or ak[3]not in ['fg','to','foul']:continue
  if ak[3]in ['fg','to']and ak[1]!=rk[1]:continue
  if ak[3]=='foul'and(ak[4]!='personal'or ak[1]==rk[1]):continue
  if (bk[1]==rk[1])!=(rk[3]=='oreb'):continue
  bt,at=_seconds(before.get('clock_display_value')),_seconds(after.get('clock_display_value'))
  length=1200 if rebound['period']<=2 else 300
  if bt is None or at is None or not 0<=at<=bt<=length or not 0<=rt<=length or not 0<=bt-at<=20 or at<=rt<=bt:continue
  if any(sequences[(rebound['period'],int(r['sequence_number']))]!=1 for r in [before,ref,after]):continue
  bm,am=ni.get((bk,bt),[]),ni.get((ak,at),[])
  if len(bm)!=1 or len(am)!=1:continue
  miss,shot=bm[0],am[0]
  if miss.get('_canonical_clock') or shot.get('_canonical_clock')or not miss['game_play_number']<shot['game_play_number']:continue
  if rk[3]=='oreb'and ak[3]=='fg'and'2ndchance'not in(shot.get('event_description')or'').casefold():continue
  if ak[3]=='to'and any(w in(shot.get('event_description')or'').casefold()for w in ['technical','offensive','laneviolation','deadball']):continue
  drawn=[]
  if ak[3]=='foul':
   drawn=[r for r in out if r['period']==shot['period']and r.get('event_type')=='Draw Foul'and r['event_team']==rebound['event_team']and _seconds(r.get('clock'))==at and abs(r['game_play_number']-shot['game_play_number'])<=4]
   if len(drawn)!=1:continue
  middle=[r for r in out if r['period']==rebound['period'] and miss['game_play_number']<r['game_play_number']<shot['game_play_number'] and r['game_play_number']!=rebound['game_play_number'] and (r.get('event_type')in LIVE or r.get('event_type','').startswith('Jumpball ('))]
  if middle:continue
  proof={'event_ids':[miss['game_play_number'],rebound['game_play_number'],shot['game_play_number']], 'period':rebound['period'],'right_anchor_kind':ak[3],'drawn_foul_event_ids':[r['game_play_number']for r in drawn],'original_rebound_clock':rebound['clock'],'canonical_rebound_clock':shot['clock'],'interval_remaining_seconds':[at,bt],'reference_events':[{'id':r.get('id'),'sequence_number':r['sequence_number'],'clock':r.get('clock_display_value'),'text':r.get('text')}for r in [before,ref,after]]}
  rebound['_canonical_clock']=shot['clock'];rebound['_must_follow_ids']=sorted(set(rebound.get('_must_follow_ids',[])+[miss['game_play_number']]))
  shot['_must_follow_ids']=sorted(set(shot.get('_must_follow_ids',[])+[rebound['game_play_number']]))
  proofs.append(proof)
 return out,proofs


def cross_source_rebound_intervals(rows, reference_events):
    """Return immutable raw facts plus explicit interval annotations/evidence."""
    annotated, proposals = _propose(rows, reference_events)
    repairs = [{'code': 'cross_source_rebound_interval', 'event_ids': proof['event_ids'],
                'detail': {**proof, 'evidence_basis': 'exact_raw_identity_clock_and_native_sequence',
                           'scope': 'Only a named rebound outside the corroborated miss-to-next-control-event interval is aligned. All raw clocks, statistics, player identities and other live-event clocks remain unchanged; predecessor constraints retain the observed interval order.'}}
               for proof in proposals]
    return annotated, repairs
