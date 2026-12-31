"""Cache independent reference inputs before outcome inspection or engine freeze.

Selection requires a raw NCAA turnover, live rebound or steal count that
disagrees with the archived ESPN box. This command never runs reconstruction. The
same source-only policy applies to known and fresh selected games; no game-level
details or outcome rates are printed. Existing verified cache objects are kept.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import urllib.error
import urllib.request

import duckdb


ROOT=Path(__file__).resolve().parents[1]
HERE=Path(__file__).parent
POLICY='raw_ncaa_box_stat_disagreement_v2'


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(connection,query,args):
    cursor=connection.execute(query,args);keys=[c[0] for c in cursor.description]
    return [dict(zip(keys,row)) for row in cursor.fetchall()]


def normalized_id(value):
    try:return str(int(value)) if value is not None else None
    except (TypeError,ValueError):return None


def select_conflicts(connection,game_ids):
    """Select by raw source counts only, with unique two-team identity matching."""
    marks=','.join('?' for _ in game_ids)
    raw=rows(connection,f'''select cast(espn_game_id as varchar) gid, home, away,
        home_espn_team_id,away_espn_team_id,event_team,
        sum(case when event_type='Turnover' and lower(coalesce(event_description,'')) not like '%wrongbasket%'
            then 1 else 0 end) turnover_count,
        sum(case when event_type='Offensive Rebound' and lower(coalesce(event_description,'')) not like '%deadball%'
            then 1 else 0 end) offensive_rebounds,
        sum(case when event_type='Defensive Rebound' and lower(coalesce(event_description,'')) not like '%deadball%'
            then 1 else 0 end) defensive_rebounds,
        sum(case when event_type='Steal' then 1 else 0 end) steals
        from ncaa_pbp where cast(espn_game_id as varchar) in ({marks})
        group by all''',game_ids)
    boxes=rows(connection,f'''select cast(game_id as varchar) gid,team_id,total_turnovers,
        offensive_rebounds,defensive_rebounds,steals
        from espn_team_box where cast(game_id as varchar) in ({marks})''',game_ids)
    by_game={}
    for b in boxes:by_game.setdefault(b['gid'],[]).append(b)
    selected=set()
    for row in raw:
        box=by_game.get(row['gid'],[])
        if len(box)!=2:continue
        ids={normalized_id(b['team_id']) for b in box}
        mapping={row[s]:normalized_id(row[s+'_espn_team_id']) for s in ['home','away']}
        known={name:tid for name,tid in mapping.items() if tid in ids}
        if len(known)==1:
            other_name=set(mapping)-set(known);other_id=ids-set(known.values())
            if len(other_name)==len(other_id)==1:known[other_name.pop()]=other_id.pop()
        if len(known)!=2 or row['event_team'] not in known:continue
        matching=[b for b in box if normalized_id(b['team_id'])==known[row['event_team']]]
        fields={'turnover_count':'total_turnovers','offensive_rebounds':'offensive_rebounds',
                'defensive_rebounds':'defensive_rebounds','steals':'steals'}
        if len(matching)==1 and any(row[a]!=matching[0][b] for a,b in fields.items()):
            selected.add(row['gid'])
    return sorted(selected)


def fetch(gid,cache_dir,cohort):
    url=f'https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/summary?event={gid}'
    path=cache_dir/f'{gid}.json';meta_path=cache_dir/f'{gid}.meta.json'
    if path.exists() or meta_path.exists():
        if not path.exists() or not meta_path.exists():raise ValueError('Incomplete existing cache object')
        meta=json.loads(meta_path.read_text())
        if meta.get('url')!=url or meta.get('sha256')!=digest(path) or str(meta.get('game_id'))!=gid:
            raise ValueError('Existing cache provenance mismatch; immutable source must not be overwritten')
        return {'game_id':gid,'status':'verified','cohort':cohort,'request_url':url}
    try:
        with urllib.request.urlopen(url,timeout=30) as response:blob=response.read()
        value=json.loads(blob)
        if str(value.get('header',{}).get('id'))!=gid:raise ValueError('Returned summary game identity mismatch')
        meta={'url':url,'game_id':gid,'fetched_at_utc':datetime.now(timezone.utc).isoformat(),
              'sha256':hashlib.sha256(blob).hexdigest(),'selection_policy':POLICY,'cohort':cohort,
              'fetched_before_outcome_inspection':True}
        path.write_bytes(blob);meta_path.write_text(json.dumps(meta,indent=2)+'\n')
        return {'game_id':gid,'status':'verified','cohort':cohort,'request_url':url}
    except (OSError,ValueError) as exc:
        error={'game_id':gid,'status':'unavailable','cohort':cohort,'request_url':url,
               'reason':type(exc).__name__,'fetched_at_utc':datetime.now(timezone.utc).isoformat()}
        (cache_dir/f'{gid}.error.json').write_text(json.dumps(error,indent=2)+'\n')
        return error


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--selection',type=Path,default=HERE/'selection_v3.json')
    parser.add_argument('--catalog',type=Path,default=ROOT/'data/bulk/basketball.duckdb')
    parser.add_argument('--cache-dir',type=Path,default=ROOT/'data/penalty_review/espn_summaries')
    parser.add_argument('--manifest',type=Path,default=HERE/'reference_inputs_v3.json')
    parser.add_argument('--freeze',type=Path,default=HERE/'freeze_v3.json',
                        help='Freeze record for this evaluation; old frozen cache remains protected independently.')
    parser.add_argument('--include-holdout',action='store_true')
    args=parser.parse_args()
    if args.freeze.exists():raise ValueError('Cannot change reference inputs after engine freeze')
    if ((HERE/'freeze_v3.json').exists() and
        args.cache_dir.resolve()==(ROOT/'data/penalty_review/espn_summaries').resolve()):
        raise ValueError('Cannot modify the frozen v3 reference cache')
    if args.manifest.exists():raise ValueError('Reference input manifest is immutable; refuse overwrite')
    selection=json.loads(args.selection.read_text())
    known={str(g['game_id']) for key in ['development','regression'] for g in selection[key]}
    known.update(str(g['game_id']) for g in json.loads((ROOT/'research/sample_validation.json').read_text())['games'])
    known.add('401708421')
    fresh={str(g['game_id']) for g in selection['holdout']} if args.include_holdout else set()
    if known & fresh:raise ValueError('Known and fresh source cohorts overlap')
    connection=duckdb.connect(str(args.catalog),read_only=True)
    selected=select_conflicts(connection,sorted(known|fresh));connection.close()
    args.cache_dir.mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        requests=list(pool.map(lambda gid:fetch(gid,args.cache_dir,'holdout' if gid in fresh else 'known'),selected))
    files=[]
    for path in sorted(args.cache_dir.glob('*.json')):
        files.append({'path':str(path.resolve().relative_to(ROOT.resolve())),
                      'sha256':digest(path),'bytes':path.stat().st_size})
    source_manifest=json.loads((ROOT/'data/bulk/manifest.json').read_text())
    sources=[{'path':f['path'],'sha256':f['sha256'],'dataset':f['dataset'],'season':f['season']}
             for f in source_manifest['files'] if f['dataset'] in ['ncaa_pbp','espn_team_box']
             and f['season'] in [2024,2025,2026]]
    manifest={'version':1,'policy':POLICY,'created_at_utc':datetime.now(timezone.utc).isoformat(),
        'selection_path':str(args.selection.resolve().relative_to(ROOT.resolve())),
        'selection_sha256':digest(args.selection),'fetcher_sha256':digest(Path(__file__)),
        'include_holdout':args.include_holdout,'selection_uses_reconstruction':False,
        'fetched_before_holdout_outcome_inspection':True,'source_inputs':sources,'requests':requests,
        'files':files,'cache_directory':str(args.cache_dir.resolve().relative_to(ROOT.resolve())),
        'note':'All selected games remain in evaluation. Missing/invalid sources never waive reference checks. This is an immutable source-input inventory, not a validation outcome.'}
    args.manifest.parent.mkdir(parents=True,exist_ok=True)
    with args.manifest.open('x') as f:f.write(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({'manifest':str(args.manifest),'sha256':digest(args.manifest),
                      'policy':POLICY,'fetched_before_outcome_inspection':True}))


if __name__=='__main__':main()
