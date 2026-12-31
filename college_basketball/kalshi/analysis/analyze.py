"""Stream all canonical trades into exact-volume aggregates and game price metrics."""
import hashlib
import json
import time
from pathlib import Path

import duckdb

from .prepare_timing import ROOT,RUN,OUT,rows

CORE=('KXNCAAMBGAME','KXNCAAMBSPREAD','KXNCAAMBTOTAL')


def insert(c,name,query):
    exists=c.execute('SELECT COUNT(*) FROM information_schema.tables WHERE table_name=?',[name]).fetchone()[0]
    c.execute(('INSERT INTO '+name+' '+query) if exists else ('CREATE TABLE '+name+' AS '+query))


def main():
    c=duckdb.connect(str(OUT/'eda.duckdb'))
    c.execute("SET threads=4; SET memory_limit='2GB'; SET preserve_insertion_order=false; SET TimeZone='UTC'")
    c.execute('SET temp_directory=?',[str(OUT/'tmp')])
    c.execute(f"ATTACH '{RUN/'cbb.duckdb'}' AS kalshi (READ_ONLY)")
    snapshot={'source_manifest_sha256':hashlib.sha256((RUN/'manifest.json').read_bytes()).hexdigest(),
              'timing_sha256':hashlib.sha256((OUT/'game_timing.jsonl').read_bytes()).hexdigest(),
              'aggregation_contract_version':1}
    snapshot_path=OUT/'aggregation_inputs.json'
    if snapshot_path.exists() and json.loads(snapshot_path.read_text())!=snapshot:
        raise ValueError('Source/timing inputs changed; rebuild in a fresh analysis output directory')
    snapshot_path.write_text(json.dumps(snapshot,indent=2))
    c.execute("""CREATE OR REPLACE TABLE market_map AS SELECT m.ticker,m.event_ticker,m.series_ticker,m.status,m.result,
      s.market_family,m.yes_sub_title,split_part(m.event_ticker,'-',2) game_key,
      g.game_id,g.season,g.event_title,g.matched,g.timing_valid,g.halftime_valid,g.kalshi_game_date,
      g.scheduled_start,g.start_ts,g.end_ts,g.half1_end_ts,g.half2_start_ts,
      g.home_market,g.away_market,g.home_score,g.away_score
      FROM kalshi.markets m JOIN kalshi.series s ON s.ticker=m.series_ticker
      LEFT JOIN game_timing g ON substr(m.event_ticker,strpos(m.event_ticker,'-')+1)=g.game_key
        AND m.series_ticker IN ('KXNCAAMBGAME','KXNCAAMBSPREAD','KXNCAAMBTOTAL')""")
    assert c.execute('SELECT COUNT(*)=COUNT(DISTINCT ticker) FROM market_map').fetchone()[0]
    c.execute('CREATE TABLE IF NOT EXISTS processed_batches(batch_key VARCHAR PRIMARY KEY, files INTEGER, trades BIGINT, units HUGEINT)')
    done={r[0] for r in c.execute('SELECT batch_key FROM processed_batches').fetchall()}
    started=time.monotonic();batches=0
    for folder in sorted((RUN/'trades').iterdir()):
        if not folder.is_dir():continue
        paths=sorted(str(p) for p in folder.glob('*.parquet'))
        if not paths:continue
        for offset in range(0,len(paths),256):
            files=paths[offset:offset+256]
            key=hashlib.sha256('\n'.join(files).encode()).hexdigest()
            if key in done:continue
            c.execute("""CREATE OR REPLACE TEMP TABLE batch AS SELECT ticker,trade_id,
              created_time::TIMESTAMPTZ ts,(count_fp::DECIMAL(38,8)*100)::BIGINT qty,
              (yes_price_dollars::DECIMAL(16,8)*10000)::INTEGER price
              FROM read_parquet(?,union_by_name=true,hive_partitioning=false) WHERE is_canonical""",[files])
            count,units=c.execute('SELECT COUNT(*),SUM(qty) FROM batch').fetchone()
            c.execute('BEGIN')
            insert(c,'daily_parts',"""SELECT CAST(ts AS DATE) trade_date,m.market_family,
              COUNT(*) trades,SUM(qty) units FROM batch b JOIN market_map m USING(ticker) GROUP BY 1,2""")
            insert(c,'market_stats',"""SELECT ticker,COUNT(*) trades,SUM(qty) units,
              MIN(ts) first_trade,MAX(ts) last_trade,
              arg_min(price,(ts,trade_id))/10000.0 first_price,arg_max(price,(ts,trade_id))/10000.0 last_price
              FROM batch GROUP BY ticker""")
            if folder.name in CORE:
                c.execute("""CREATE OR REPLACE TEMP VIEW timed AS SELECT b.*,m.* EXCLUDE(ticker),
                  CASE WHEN NOT coalesce(m.timing_valid,false) THEN 'Unclassified timing'
                       WHEN ts<m.start_ts THEN 'Pregame'
                       WHEN ts>m.end_ts THEN 'Postgame'
                       WHEN NOT coalesce(m.halftime_valid,false) THEN 'In-game (unsplit)'
                       WHEN ts<m.half1_end_ts THEN 'First half'
                       WHEN ts<m.half2_start_ts THEN 'Halftime proxy'
                       ELSE 'Second half / OT' END phase
                  FROM batch b JOIN market_map m USING(ticker)""")
                insert(c,'phase_market',"""SELECT ticker,market_family,game_id,phase,COUNT(*) trades,SUM(qty) units
                  FROM timed GROUP BY 1,2,3,4""")
                insert(c,'sensitivity_parts',"""WITH scenarios(label,ds,de) AS (VALUES
                    ('Baseline',0,0),('Start -2m',-120,0),('Start +2m',120,0),('End -2m',0,-120),('End +2m',0,120))
                  SELECT market_family,label,
                    CASE WHEN ts<start_ts+ds*INTERVAL '1 second' THEN 'Pregame'
                         WHEN ts>end_ts+de*INTERVAL '1 second' THEN 'Postgame' ELSE 'In-game' END phase,
                    COUNT(*) trades,SUM(qty) units FROM timed CROSS JOIN scenarios WHERE timing_valid GROUP BY 1,2,3""")
                if folder.name=='KXNCAAMBGAME':
                    insert(c,'snapshots',"""SELECT ticker,game_id,event_ticker,
                      SUM(qty) FILTER(WHERE ts<start_ts) pregame_units,
                      arg_max(price,(ts,trade_id)) FILTER(WHERE ts<start_ts)/10000.0 p0,
                      MAX(ts) FILTER(WHERE ts<start_ts) ts0,
                      arg_max(price,(ts,trade_id)) FILTER(WHERE ts<=start_ts-INTERVAL '60 minutes')/10000.0 pm60,
                      MAX(ts) FILTER(WHERE ts<=start_ts-INTERVAL '60 minutes') tsm60,
                      arg_max(price,(ts,trade_id)) FILTER(WHERE ts<=start_ts+INTERVAL '60 minutes' AND ts>=start_ts)/10000.0 pp60,
                      MAX(ts) FILTER(WHERE ts<=start_ts+INTERVAL '60 minutes' AND ts>=start_ts) tsp60,
                      MIN(price) FILTER(WHERE ts BETWEEN start_ts AND end_ts)/10000.0 live_min_tick,
                      MAX(price) FILTER(WHERE ts BETWEEN start_ts AND end_ts)/10000.0 live_max_tick
                      FROM timed WHERE timing_valid GROUP BY 1,2,3""")
                    insert(c,'winner_minutes',"""SELECT ticker,game_id,
                      floor(epoch(ts-start_ts)/60)::INTEGER relative_minute,
                      COUNT(*) trades,SUM(qty) units,SUM(price::BIGINT*qty)/SUM(qty)/10000.0 vwap,
                      arg_max(price,(ts,trade_id))/10000.0 last_price,MIN(ts) first_ts,MAX(ts) last_ts
                      FROM timed WHERE timing_valid AND ts>=start_ts-INTERVAL '24 hours'
                        AND ts<=end_ts+INTERVAL '30 minutes'
                      GROUP BY 1,2,3""")
            c.execute('INSERT INTO processed_batches VALUES (?,?,?,?)',[key,len(files),count,units])
            c.execute('COMMIT');batches+=1
            if batches%20==0:print(json.dumps({'series':folder.name,'files_in_series_done':min(offset+256,len(paths)),
                'files_in_series':len(paths),'new_batches':batches,'elapsed_seconds':round(time.monotonic()-started)}),flush=True)
        print('Finished '+folder.name,flush=True)
    c.execute("""CREATE OR REPLACE TABLE daily_volume AS SELECT trade_date,market_family,SUM(trades) trades,SUM(units) units
                 FROM daily_parts GROUP BY 1,2""")
    c.execute("""CREATE OR REPLACE TABLE family_coverage AS SELECT s.market_family,COUNT(*) markets,
        COUNT(DISTINCT m.event_ticker) kalshi_events,SUM(m.status='finalized') settled_markets,
        SUM(d.trade_count>0) traded_markets,SUM(d.trade_count) trades,
        SUM(d.count_fp::DECIMAL(38,8)) contracts,MIN(d.first_trade_time) first_trade,MAX(d.last_trade_time) last_trade
        FROM kalshi.markets m JOIN kalshi.series s ON s.ticker=m.series_ticker
        JOIN kalshi.trade_downloads d ON d.ticker=m.ticker GROUP BY 1""")
    c.execute("""CREATE OR REPLACE TABLE event_volume AS SELECT m.market_family,m.event_ticker,m.game_id,
        any_value(e.title) title,SUM(d.trade_count) trades,SUM(d.count_fp::DECIMAL(38,8)) contracts
        FROM market_map m JOIN kalshi.events e USING(event_ticker)
        JOIN kalshi.trade_downloads d ON d.ticker=m.ticker GROUP BY 1,2,3""")
    c.execute("""CREATE OR REPLACE TABLE phase_volume AS SELECT market_family,phase,
                 SUM(trades) trades,SUM(units) units,COUNT(DISTINCT game_id) games FROM phase_market GROUP BY 1,2""")
    c.execute("""CREATE OR REPLACE TABLE timing_sensitivity AS SELECT market_family,label,phase,
                 SUM(trades) trades,SUM(units) units FROM sensitivity_parts GROUP BY 1,2,3""")
    # Resolve relistings by pregame activity, then choose the higher-priced team
    # using only fresh pregame observations. No eventual outcome selects a team.
    c.execute("""CREATE OR REPLACE TABLE price_candidates AS
      WITH events AS (SELECT game_id,event_ticker,SUM(pregame_units) pre_units,
        COUNT(*) FILTER(WHERE p0 IS NOT NULL AND ts0>=g.start_ts-INTERVAL '5 minutes') fresh_sides,
        SUM(p0) price_sum FROM snapshots s JOIN game_timing g USING(event_ticker,game_id)
        GROUP BY 1,2), chosen AS (SELECT * FROM events WHERE fresh_sides=2 AND price_sum BETWEEN .9 AND 1.1
        QUALIFY row_number() OVER(PARTITION BY game_id ORDER BY pre_units DESC,event_ticker)=1)
      SELECT s.*,g.start_ts,g.end_ts,g.event_title,g.home_score,g.away_score,g.home_team,g.away_team,
        g.half1_end_ts,g.half2_start_ts,g.halftime_valid,m.yes_sub_title team,m.result,
        g.season,(g.start_ts-INTERVAL '60 minutes')-s.tsm60 m60_staleness,
        (g.start_ts+INTERVAL '60 minutes')-s.tsp60 p60_staleness,
        round(abs(s.p0-s.pm60)*100,2) pre_abs_move_pp,round(abs(s.pp60-s.p0)*100,2) live_abs_move_pp
      FROM snapshots s JOIN chosen USING(game_id,event_ticker)
      JOIN game_timing g USING(game_id,event_ticker) JOIN market_map m USING(ticker)
      QUALIFY row_number() OVER(PARTITION BY s.game_id ORDER BY s.p0 DESC,s.ticker)=1""")
    c.execute("""CREATE OR REPLACE TABLE paired_price_moves AS SELECT * FROM price_candidates
       WHERE pm60 IS NOT NULL AND pp60 IS NOT NULL
         AND m60_staleness BETWEEN INTERVAL '0 seconds' AND INTERVAL '15 minutes'
         AND p60_staleness BETWEEN INTERVAL '0 seconds' AND INTERVAL '5 minutes'
         AND end_ts>start_ts+INTERVAL '60 minutes'""")
    c.execute("""CREATE OR REPLACE TABLE price_ranges AS SELECT p.game_id,p.ticker,
      MAX(vwap) FILTER(WHERE relative_minute BETWEEN -60 AND -1)-MIN(vwap) FILTER(WHERE relative_minute BETWEEN -60 AND -1) pre_range,
      MAX(vwap) FILTER(WHERE relative_minute>=0 AND last_ts<=p.end_ts)-MIN(vwap) FILTER(WHERE relative_minute>=0 AND last_ts<=p.end_ts) live_range,
      COUNT(*) FILTER(WHERE relative_minute BETWEEN -60 AND -1) pre_active_minutes,
      COUNT(*) FILTER(WHERE relative_minute>=0 AND last_ts<=p.end_ts) live_active_minutes
      FROM paired_price_moves p JOIN winner_minutes b USING(ticker,game_id) GROUP BY 1,2""")
    # Check each contract's actual trades/quantities, not only grand totals.
    bad=c.execute("""SELECT COUNT(*) FROM kalshi.trade_downloads d LEFT JOIN market_stats s USING(ticker)
      WHERE coalesce(s.trades,0)!=d.trade_count OR coalesce(s.units,0)!=d.count_fp::DECIMAL(38,8)*100""").fetchone()[0]
    assert bad==0,f'{bad} market aggregates failed reconciliation'
    exact=c.execute('SELECT SUM(trades),SUM(units) FROM market_stats').fetchone()
    assert exact==c.execute('SELECT SUM(trades),SUM(units) FROM daily_volume').fetchone()
    phase_bad=c.execute("""WITH p AS(SELECT ticker,SUM(trades) trades,SUM(units) units FROM phase_market GROUP BY 1)
       SELECT COUNT(*) FROM market_stats s JOIN market_map m USING(ticker) LEFT JOIN p USING(ticker)
       WHERE m.series_ticker IN ('KXNCAAMBGAME','KXNCAAMBSPREAD','KXNCAAMBTOTAL')
         AND (p.trades!=s.trades OR p.units!=s.units OR p.ticker IS NULL)""").fetchone()[0]
    assert phase_bad==0
    assert c.execute('SELECT COUNT(*)=COUNT(DISTINCT game_id) FROM paired_price_moves').fetchone()[0]
    assert c.execute("""SELECT COUNT(*) FROM paired_price_moves WHERE ts0>=start_ts OR tsm60>start_ts-INTERVAL '60 minutes'
        OR tsp60>start_ts+INTERVAL '60 minutes'""").fetchone()[0]==0
    sensitivity_bad=c.execute("""WITH x AS(SELECT market_family,label,SUM(units) u,SUM(trades) n FROM timing_sensitivity GROUP BY 1,2)
        SELECT COUNT(*) FROM (SELECT market_family FROM x GROUP BY 1 HAVING MIN(u)!=MAX(u) OR MIN(n)!=MAX(n))""").fetchone()[0]
    assert sensitivity_bad==0
    (OUT/'aggregation_validation.json').write_text(json.dumps({'passed':True,'market_mismatches':bad,
       'phase_mismatches':phase_bad,'trades':exact[0],'quantity_hundredths':str(exact[1]),
       'source_manifest_sha256':hashlib.sha256((RUN/'manifest.json').read_bytes()).hexdigest()},indent=2))
    for name in ['family_coverage','daily_volume','event_volume','phase_volume','timing_sensitivity','paired_price_moves','price_ranges']:
        c.execute(f'COPY {name} TO ? (HEADER,DELIMITER \',\')',[str(OUT/(name+'.csv'))])
    print('Analysis aggregates verified',exact,flush=True)
    print('Price candidates / paired',c.execute('SELECT (SELECT COUNT(*) FROM price_candidates),(SELECT COUNT(*) FROM paired_price_moves)').fetchone(),flush=True)
    c.close()


if __name__=='__main__':main()
