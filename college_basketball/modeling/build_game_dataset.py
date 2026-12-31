"""Apply the unchanged frozen count validator to complete seasons, resumably.

Source payloads live in an ignored indexed DuckDB cache. Per-game label records
retain failures, strict/estimated provenance, period proofs and corrections.
No detailed possession or lineup feature is certified here.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
import multiprocessing
from pathlib import Path
import sys
import time

import duckdb

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'possession'))
import evaluate_v3_2 as frozen
import validate
from approximate.pipeline import label_game


def sha(p):
    with Path(p).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def write_json(p, value):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + '.tmp')
    tmp.write_text(json.dumps(value, indent=2, default=str, allow_nan=False) + '\n')
    tmp.replace(p)


def rows(c, query, params=None):
    q = c.execute(query, params or [])
    names = [x[0] for x in q.description]
    return [dict(zip(names, r)) for r in q.fetchall()]


def source_contract():
    state = frozen.state_hashes()
    expected = json.loads(frozen.FREEZE.read_text())
    for k, v in state.items():
        if expected[k] != v:
            raise ValueError(f'Frozen possession contract changed: {k}')
    manifest = json.loads((ROOT / 'data/bulk/manifest.json').read_text())
    files = [f for f in manifest['files'] if f['dataset'] in validate.DATASETS
             and f['season'] in [2024, 2025, 2026]]
    for f in files:
        if f['status'] != 'verified' or sha(ROOT / f['path']) != f['sha256']:
            raise ValueError('Changed source: ' + f['path'])
    return {'strict': state, 'sources': [{k: f[k] for k in ['dataset','season','path','sha256']} for f in files],
            'approximate_files': {p.name: sha(p) for p in sorted((ROOT/'possession/approximate').glob('*.py')) if not p.name.startswith('test_')},
            'builder_sha256': sha(__file__)}


def build_cache(path, files):
    if path.exists():
        return
    temp = path.with_suffix('.building.duckdb')
    if temp.exists():
        temp.unlink()
    c = duckdb.connect(str(temp), config={'threads': 2, 'memory_limit': '2GB'})
    for name in validate.DATASETS:
        paths = [str(ROOT / f['path']) for f in files if f['dataset'] == name]
        key = 'espn_game_id' if name.startswith('ncaa') else 'game_id'
        c.read_parquet(paths, union_by_name=True).create_view('incoming')
        c.execute(f'CREATE TABLE {name} AS SELECT *, cast({key} AS VARCHAR) AS _gid FROM incoming ORDER BY season, _gid')
        c.execute(f'CREATE INDEX {name}_gid ON {name}(_gid)')
        print('Indexed', name, flush=True)
    c.close()
    temp.replace(path)


DB = None
DEST = None


def init_worker(db, dest):
    global DB, DEST
    DB = duckdb.connect(db, read_only=True, config={'threads': 1, 'memory_limit': '256MB'})
    DEST = Path(dest)


def process_game(game):
    gid = game['game_id']
    path = DEST/'labels'/f'{gid}.json'
    if path.exists():
        return json.loads(path.read_text())['tier']
    tables = {name: rows(DB, f'SELECT * EXCLUDE (_gid) FROM {name} WHERE _gid=? AND season=?', [gid, game['season']])
              for name in validate.DATASETS}
    start = time.monotonic()
    result, quality = validate.check_game(tables)
    artifact = {'reconstruction': result, 'quality': quality}
    label, estimate = label_game(tables['ncaa_pbp'], tables['espn_pbp'], artifact, uncertainty_floor=1.0)
    periods = result.get('periods') or []
    pc = label.get('period_counts') or []
    if len(periods) != len(pc):
        regulation = None
    else:
        reg = [v for p,v in zip(periods,pc) if p in [1,2]]
        regulation = sum(sum(v.values() if isinstance(v,dict) else v)/2 for v in reg) if len(reg) == 2 else None
    if label['usable_for_pace'] and regulation is None:
        label.update(tier='unavailable', usable_for_pace=False, reliability_weight=0, reason='missing_regulation_proof')
    special = any('technical' in (e.get('event_description') or '').lower() or 'flagrant' in (e.get('event_description') or '').lower() for e in tables['ncaa_pbp'])
    label.update(game, regulation_pace=regulation if label['usable_for_pace'] else None,
                 special_foul_game=special, game_minutes=result.get('game_minutes'),
                 period_numbers=periods, scorer_teams=[result.get('home'),result.get('away')],
                 corrections=quality.get('box_reference_corrections',[]),
                 uncertain_event_clocks=quality.get('uncertain_event_clocks',False),
                 processing_seconds=round(time.monotonic()-start,3))
    if estimate is not None:
        label['approximate_assumptions'] = estimate.get('assumptions',[])
    write_json(path,label)
    return label['tier']


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output',type=Path,default=ROOT/'data/modeling/pace_v0')
    ap.add_argument('--workers',type=int,default=6)
    ap.add_argument('--limit',type=int,help='Smoke build only; incomplete datasets cannot be used by the experiment')
    args=ap.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    contract=source_contract()
    cp=args.output/'input_contract.json'
    if cp.exists() and json.loads(cp.read_text()) != contract:
        raise ValueError('Input/builder changed; select a new output directory')
    write_json(cp,contract)
    db=args.output/'source_cache.duckdb'
    build_cache(db,contract['sources'])
    c=duckdb.connect(str(db),read_only=True)
    games=rows(c,'''SELECT cast(game_id AS VARCHAR) game_id,season,date,home_id,away_id,
       home_display_name home_name,away_display_name away_name,home_conference_id,
       away_conference_id,conference_competition,neutral_site,status_period,
       home_score,away_score FROM espn_schedule WHERE status_type_completed
       ORDER BY season,date,game_id''')
    c.close()
    if len({g['game_id'] for g in games})!=len(games):
        raise ValueError('Duplicate schedule identity')
    total=len(games)
    write_json(args.output/'schedule.json',games)
    if args.limit:
        games=games[:args.limit]
    todo=[g for g in games if not (args.output/'labels'/f"{g['game_id']}.json").exists()]
    print(f'{len(todo)} new / {len(games)} requested / {total} scheduled games',flush=True)
    counts=Counter(); start=time.monotonic()
    with ProcessPoolExecutor(max_workers=args.workers,mp_context=multiprocessing.get_context('spawn'),
                             initializer=init_worker,initargs=(str(db),str(args.output))) as pool:
        futures={pool.submit(process_game,g):g for g in todo}
        for n,f in enumerate(as_completed(futures),1):
            counts[f.result()]+=1
            if n%100==0 or n==len(todo):
                print(f'{n}/{len(todo)} new: {dict(counts)}; {time.monotonic()-start:.1f}s',flush=True)
    if source_contract()!=contract:
        raise ValueError('Inputs changed during build')
    labels=[json.loads((args.output/'labels'/f"{g['game_id']}.json").read_text()) for g in games]
    write_json(args.output/'game_labels.json',labels)
    c=duckdb.connect()
    c.read_json(str(args.output/'game_labels.json'),format='array').write_parquet(str(args.output/'game_labels.parquet'))
    c.close()
    summary={'created_at_utc':datetime.now(timezone.utc).isoformat(),'complete':len(games)==total,
             'scheduled_games':total,'processed_games':len(games),'tiers':dict(Counter(x['tier'] for x in labels)),
             'by_season':{s:dict(Counter(x['tier'] for x in labels if x['season']==s)) for s in [2024,2025,2026]},
             'label_sha256':sha(args.output/'game_labels.json'),'contract_sha256':sha(cp)}
    write_json(args.output/'dataset_summary.json',summary)
    print(json.dumps(summary,indent=2),flush=True)


if __name__=='__main__':
    main()
