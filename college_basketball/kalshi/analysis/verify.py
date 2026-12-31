"""Verify source reconciliation, past-only prices, and delivered EDA artifacts."""
import ast
import base64
import hashlib
import json
from datetime import timedelta, datetime, timezone
from pathlib import Path

import duckdb

from .prepare_timing import RUN, OUT, rows

HERE = Path(__file__).resolve().parent


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    checks = {}

    def check(name, passed):
        checks[name] = bool(passed)
        if not passed:
            raise AssertionError(name)

    validation = json.loads((OUT / 'aggregation_validation.json').read_text())
    inputs = json.loads((OUT / 'aggregation_inputs.json').read_text())
    check('aggregation_passed', validation['passed'])
    check('source_fingerprint', inputs['source_manifest_sha256'] == digest(RUN / 'manifest.json'))
    check('timing_fingerprint', inputs['timing_sha256'] == digest(OUT / 'game_timing.jsonl'))
    c = duckdb.connect(str(OUT / 'eda.duckdb'), read_only=True)
    c.execute("SET TimeZone='UTC'")
    c.execute(f"ATTACH '{RUN / 'cbb.duckdb'}' AS source (READ_ONLY)")
    check('one_aggregate_per_market', c.execute('SELECT count(*)=count(DISTINCT ticker) FROM market_stats').fetchone()[0])
    check('every_market_reconciles', c.execute('''SELECT count(*)=0 FROM source.trade_downloads d
      LEFT JOIN market_stats s USING(ticker) WHERE coalesce(s.trades,0)!=d.trade_count
      OR coalesce(s.units,0)!=d.count_fp::DECIMAL(38,8)*100''').fetchone()[0])
    check('one_price_pair_per_game', c.execute('SELECT count(*)=count(DISTINCT game_id) FROM paired_price_moves').fetchone()[0])
    check('price_freshness_and_no_future_fill', c.execute('''SELECT count(*)=0 FROM paired_price_moves
      WHERE ts0>=start_ts OR ts0<start_ts-INTERVAL '5 minutes'
      OR tsm60>start_ts-INTERVAL '60 minutes' OR tsm60<start_ts-INTERVAL '75 minutes'
      OR tsp60>start_ts+INTERVAL '60 minutes' OR tsp60<start_ts+INTERVAL '55 minutes'
      OR end_ts<=start_ts+INTERVAL '60 minutes' ''').fetchone()[0])
    check('favorite_selected_by_pregame_price', c.execute('''SELECT count(*)=0 FROM paired_price_moves p
      JOIN snapshots s USING(event_ticker,game_id) WHERE s.p0>p.p0''').fetchone()[0])
    check('five_scenarios_conserve_volume', c.execute('''WITH totals AS (
      SELECT market_family,label,sum(trades) n,sum(units) u FROM timing_sensitivity GROUP BY 1,2)
      SELECT count(*)=0 FROM (SELECT market_family FROM totals GROUP BY 1
        HAVING count(*)!=5 OR min(n)!=max(n) OR min(u)!=max(u))''').fetchone()[0])
    samples = rows(c, '''SELECT ticker,start_ts,pm60,p0,pp60 FROM paired_price_moves
      ORDER BY md5(ticker) LIMIT 8''')
    for sample in samples:
        ticker = sample['ticker']
        path = RUN / 'trades' / ticker.split('-')[0] / (ticker + '.parquet')
        start = sample['start_ts']
        values = c.execute('''WITH raw AS (SELECT created_time::TIMESTAMPTZ ts,trade_id,
          yes_price_dollars::DOUBLE price FROM read_parquet(?) WHERE is_canonical)
          SELECT arg_max(price,(ts,trade_id)) FILTER(WHERE ts<=?),
                 arg_max(price,(ts,trade_id)) FILTER(WHERE ts<?),
                 arg_max(price,(ts,trade_id)) FILTER(WHERE ts<=? AND ts>=?) FROM raw''',
          [str(path), start-timedelta(hours=1), start, start+timedelta(hours=1), start]).fetchone()
        check('raw_checkpoint_' + ticker, all(abs(a-sample[b])<1e-10
              for a,b in zip(values, ('pm60','p0','pp60'))))
    notebook = json.loads((HERE / 'eda.ipynb').read_text())
    html = (OUT / 'report.html').read_text()
    figure_count = 0
    query_count = 0
    for cell in notebook['cells']:
        if cell['cell_type'] != 'code':
            continue
        tree = ast.parse(''.join(cell['source']))
        queries = [ast.literal_eval(node.value.args[0]) for node in tree.body
                   if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
                   and isinstance(node.value.func, ast.Name) and node.value.func.id == 'query']
        outputs = cell.get('outputs', [])
        check('notebook_no_errors_' + str(cell['execution_count']),
              all(o['output_type'] != 'error' for o in outputs))
        streams = [o for o in outputs if o['output_type'] == 'stream']
        for sql, output in zip(queries, streams):
            actual = json.loads(json.dumps(rows(c, sql), default=str))
            check('notebook_query_' + str(query_count), actual == json.loads(''.join(output['text'])))
            query_count += 1
        for output in outputs:
            if output['output_type'] != 'display_data':
                continue
            encoded = output['data']['image/png']
            content = base64.b64decode(encoded)
            matches = [p for p in OUT.glob('*.png') if p.read_bytes() == content]
            check('notebook_figure_' + str(figure_count), len(matches)==1)
            check('html_figure_' + str(figure_count), encoded in html)
            check('svg_figure_' + str(figure_count), matches[0].with_suffix('.svg').stat().st_size>1000)
            figure_count += 1
    check('all_notebook_queries_verified', query_count==5)
    check('all_figures_embedded', figure_count==6)
    provenance = json.loads((OUT / 'provenance.json').read_text())
    check('code_provenance_current', all(digest(HERE / name)==value
          for name,value in provenance['code_sha256'].items()))
    c.close()
    result = {'passed': all(checks.values()), 'verified_at': datetime.now(timezone.utc).isoformat(),
              'checks': checks, 'sampled_contracts': [s['ticker'] for s in samples],
              'trades': validation['trades'], 'quantity_hundredths': validation['quantity_hundredths']}
    (OUT / 'verification.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
