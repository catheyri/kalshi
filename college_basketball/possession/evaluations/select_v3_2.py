"""Select a new holdout from schedule metadata only, excluding all inspected games."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random

import duckdb

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parent
TARGET = HERE / 'selection_v3_2.json'


def main():
    if TARGET.exists():
        raise ValueError('Selection is immutable; refuse overwrite')
    previous = json.loads((HERE / 'selection_v3_1.json').read_text())
    excluded = set(previous['excluded_game_ids']) | {g['game_id'] for g in previous['holdout']}
    assert len(excluded) == 3671
    c = duckdb.connect(str(ROOT / 'data/bulk/basketball.duckdb'), read_only=True)
    rows = c.execute('''SELECT DISTINCT season, cast(game_id AS VARCHAR), date,
                        home_display_name, away_display_name
                        FROM espn_schedule
                        WHERE season IN (2024, 2025, 2026) AND status_type_completed = true
                        ORDER BY season, cast(game_id AS VARCHAR)''').fetchall()
    c.close()
    rng = random.Random(20270104)
    holdout, populations = [], {}
    for season, size in [(2024, 333), (2025, 333), (2026, 334)]:
        eligible = [dict(zip(['season', 'game_id', 'date', 'home', 'away'], row))
                    for row in rows if row[0] == season and row[1] not in excluded]
        assert len({g['game_id'] for g in eligible}) == len(eligible)
        populations[str(season)] = len(eligible)
        holdout.extend(rng.sample(eligible, size))
    assert len({g['game_id'] for g in holdout}) == 1000
    assert not ({g['game_id'] for g in holdout} & excluded)
    result = {'seed': 20270104, 'selected_at_utc': datetime.now(timezone.utc).isoformat(),
              'method': 'Fresh 1000-game stratified completed-schedule sample:333/333/334 from seasons ending2024/2025/2026. Candidates sorted by season/game_id; one Random(20270104) generator. Excludes all3671 previously inspected games, including the entire v3.1 holdout. No PBP, reference-availability or reconstruction-outcome filter, and no failure replacement. New holdout outcomes remain uninspected until a separate v3.2 freeze.',
              'previous_selection_sha256': hashlib.sha256((HERE / 'selection_v3_1.json').read_bytes()).hexdigest(),
              'previous_holdout_report_sha256': hashlib.sha256((HERE / 'v3_1_holdout_results.json').read_bytes()).hexdigest(),
              'populations': populations, 'excluded_game_ids': sorted(excluded),
              'development': previous['development'],
              'regression': previous['regression'] + previous['holdout'],
              'prior_holdout': previous['holdout'], 'holdout': holdout}
    with TARGET.open('x') as f:
        f.write(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'selection': str(TARGET), 'seed': result['seed'],
                      'excluded_games': len(excluded), 'fresh_games': len(holdout),
                      'populations': populations,
                      'sha256': hashlib.sha256(TARGET.read_bytes()).hexdigest()}, indent=2))


if __name__ == '__main__':
    main()
