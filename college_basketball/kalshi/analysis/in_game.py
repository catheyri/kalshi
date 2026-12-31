"""Retrospective phase-level activity, by final score margin. Source data is read-only."""
import base64
import hashlib
import html
import json
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from .prepare_timing import RUN, OUT as BASE, rows

OUT = BASE.parent / 'in_game_v1'
HERE = Path(__file__).resolve().parent
PHASES = ['First half', 'Halftime', 'Second half / OT']
GROUPS = ['Close (1–5)', 'Middle (6–19)', 'Blowout (20+)']
COLORS = ['#2457C5', '#94A9C8', '#DF8D27']


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    c = duckdb.connect(str(OUT / 'in_game.duckdb'))
    c.execute("SET TimeZone='UTC'; SET threads=4; SET memory_limit='2GB'")
    c.execute(f"ATTACH '{BASE / 'eda.duckdb'}' AS src (READ_ONLY)")
    c.execute('''CREATE OR REPLACE TABLE games AS SELECT *,abs(home_score-away_score) final_margin,
      CASE WHEN abs(home_score-away_score)<=5 THEN 'Close (1–5)'
           WHEN abs(home_score-away_score)>=20 THEN 'Blowout (20+)' ELSE 'Middle (6–19)' END margin_group
      FROM src.game_timing WHERE timing_valid AND halftime_valid
      QUALIFY row_number() OVER(PARTITION BY game_id ORDER BY event_ticker)=1''')
    c.execute('''CREATE OR REPLACE TABLE windows AS
      SELECT game_id,1 phase_order,'First half' phase,start_ts begin_ts,half1_end_ts finish_ts FROM games
      UNION ALL SELECT game_id,2,'Halftime',half1_end_ts,half2_start_ts FROM games
      UNION ALL SELECT game_id,3,'Second half / OT',half2_start_ts,end_ts FROM games''')
    c.execute('''CREATE OR REPLACE TABLE game_phase_volume AS
      WITH eligible AS (SELECT m.ticker,m.game_id,m.market_family FROM src.market_map m
        WHERE m.series_ticker IN ('KXNCAAMBGAME','KXNCAAMBSPREAD','KXNCAAMBTOTAL')
        AND m.timing_valid AND m.halftime_valid), families AS (
        SELECT DISTINCT game_id,market_family FROM eligible), totals AS (
        SELECT e.game_id,e.market_family,CASE WHEN p.phase='Halftime proxy' THEN 'Halftime' ELSE p.phase END phase,
        sum(p.trades) trades,sum(p.units) units FROM eligible e JOIN src.phase_market p USING(ticker)
        WHERE p.phase IN ('First half','Halftime proxy','Second half / OT') GROUP BY 1,2,3)
      SELECT f.*,w.phase,w.phase_order,g.season,g.final_margin,g.margin_group,g.max_period,
        epoch(w.finish_ts-w.begin_ts)/60 duration_minutes,
        coalesce(t.trades,0) trades,coalesce(t.units,0) units,
        coalesce(t.units,0)/100.0 contracts,coalesce(t.units,0)/100.0/(epoch(w.finish_ts-w.begin_ts)/60) contracts_per_minute
      FROM families f JOIN games g USING(game_id) JOIN windows w USING(game_id)
      LEFT JOIN totals t USING(game_id,market_family,phase)''')
    c.execute('''ALTER TABLE game_phase_volume ADD COLUMN IF NOT EXISTS game_share DOUBLE''')
    c.execute('''UPDATE game_phase_volume v SET game_share=100.0*v.units/s.total FROM
      (SELECT game_id,market_family,sum(units) total FROM game_phase_volume GROUP BY 1,2) s
      WHERE v.game_id=s.game_id AND v.market_family=s.market_family''')
    c.execute('''CREATE OR REPLACE TABLE volume_summary AS
      SELECT market_family,margin_group,phase,phase_order,count(*) games,sum(trades) trades,sum(units)/100.0 contracts,
        median(contracts) median_contracts,median(duration_minutes) median_duration_minutes,
        median(contracts_per_minute) median_contracts_per_minute,median(game_share) median_game_share,
        sum(units)/100.0/sum(duration_minutes) pooled_contracts_per_minute
      FROM game_phase_volume GROUP BY 1,2,3,4''')
    c.execute('''CREATE OR REPLACE TABLE overall_volume AS
      SELECT market_family,phase,phase_order,count(*) games,sum(units)/100.0 contracts,
        median(contracts) median_contracts,median(contracts_per_minute) median_contracts_per_minute,
        median(duration_minutes) median_duration_minutes
      FROM game_phase_volume GROUP BY 1,2,3''')
    # Recompute exact as-of checkpoint prices from original trade partitions.
    candidates = rows(c, '''SELECT p.ticker,p.game_id FROM src.price_candidates p
      JOIN games g USING(game_id) WHERE p.halftime_valid ORDER BY ticker''')
    c.execute('''CREATE OR REPLACE TABLE checkpoints AS SELECT p.ticker,p.game_id,p.p0,p.ts0,
      g.start_ts,g.half1_end_ts,g.half2_start_ts,g.end_ts
      FROM src.price_candidates p JOIN games g USING(game_id) WHERE p.halftime_valid''')
    c.execute('''CREATE OR REPLACE TABLE raw_checkpoints(ticker VARCHAR,ph1 DOUBLE,th1 TIMESTAMPTZ,
      ph2 DOUBLE,th2 TIMESTAMPTZ,pend DOUBLE,tend TIMESTAMPTZ)''')
    for offset in range(0,len(candidates),256):
        group = candidates[offset:offset+256]
        paths = [str(RUN/'trades'/x['ticker'].split('-')[0]/(x['ticker']+'.parquet')) for x in group]
        c.execute('''INSERT INTO raw_checkpoints WITH trades AS (
          SELECT ticker,trade_id,created_time::TIMESTAMPTZ ts,yes_price_dollars::DOUBLE price
          FROM read_parquet(?,hive_partitioning=false,union_by_name=true) WHERE is_canonical)
          SELECT t.ticker,arg_max(price,(ts,trade_id)) FILTER(WHERE ts<half1_end_ts),max(ts) FILTER(WHERE ts<half1_end_ts),
          arg_max(price,(ts,trade_id)) FILTER(WHERE ts<half2_start_ts),max(ts) FILTER(WHERE ts<half2_start_ts),
          arg_max(price,(ts,trade_id)) FILTER(WHERE ts<=end_ts),max(ts) FILTER(WHERE ts<=end_ts)
          FROM trades t JOIN checkpoints p USING(ticker) GROUP BY 1''',[paths])
        print(f'Checkpoint prices: {min(offset+256,len(candidates))}/{len(candidates)} contracts',flush=True)
    c.execute('''CREATE OR REPLACE TABLE price_games AS SELECT p.*,r.* EXCLUDE(ticker),g.margin_group,g.final_margin,g.season,g.max_period
      FROM checkpoints p JOIN raw_checkpoints r USING(ticker) JOIN games g USING(game_id)
      WHERE th1>=p.half1_end_ts-INTERVAL '5 minutes' AND th2>=p.half2_start_ts-INTERVAL '5 minutes'
      AND tend>=p.end_ts-INTERVAL '5 minutes' ''')
    c.execute('''CREATE OR REPLACE TABLE price_phases AS
      SELECT p.ticker,p.game_id,p.margin_group,p.final_margin,p.season,p.max_period,w.* EXCLUDE(game_id),
      CASE w.phase_order WHEN 1 THEN p.p0 WHEN 2 THEN p.ph1 ELSE p.ph2 END begin_price,
      CASE w.phase_order WHEN 1 THEN p.ph1 WHEN 2 THEN p.ph2 ELSE p.pend END end_price
      FROM price_games p JOIN windows w USING(game_id)''')
    c.execute('''ALTER TABLE price_phases ADD COLUMN abs_net_cents DOUBLE''')
    c.execute('''UPDATE price_phases SET abs_net_cents=round(abs(end_price-begin_price)*100,4)''')
    c.execute('''CREATE OR REPLACE TABLE minute_moves AS WITH bars AS (
      SELECT p.game_id,p.ticker,p.phase,p.phase_order,m.relative_minute,m.vwap,
        lag(m.relative_minute) OVER win prev_minute,lag(m.vwap) OVER win prev_vwap
      FROM price_phases p JOIN src.winner_minutes m USING(ticker,game_id)
      WHERE m.first_ts>=p.begin_ts AND m.last_ts<p.finish_ts
      WINDOW win AS(PARTITION BY p.game_id,p.phase ORDER BY m.relative_minute))
      SELECT *,CASE WHEN relative_minute-prev_minute=1 THEN abs(vwap-prev_vwap)*100 END minute_abs_cents FROM bars''')
    c.execute('''CREATE OR REPLACE TABLE price_ranges AS SELECT game_id,ticker,phase,phase_order,
      count(*) active_minutes,count(minute_abs_cents) adjacent_pairs,(max(vwap)-min(vwap))*100 range_cents,
      median(minute_abs_cents) median_minute_abs_cents
      FROM minute_moves GROUP BY 1,2,3,4''')
    c.execute('''CREATE OR REPLACE TABLE range_games AS SELECT game_id FROM price_ranges GROUP BY 1
      HAVING count(*)=3 AND bool_and(active_minutes>=CASE WHEN phase_order=2 THEN 3 ELSE 10 END)
      AND bool_and(adjacent_pairs>=CASE WHEN phase_order=2 THEN 2 ELSE 8 END)''')
    c.execute('''CREATE OR REPLACE TABLE price_summary AS SELECT margin_group,phase,phase_order,count(*) games,
      median(abs_net_cents) median_abs_net_cents,quantile_cont(abs_net_cents,.9) p90_abs_net_cents,
      avg((abs_net_cents>=10)::INTEGER)*100 pct_move_10c
      FROM price_phases GROUP BY 1,2,3''')
    c.execute('''CREATE OR REPLACE TABLE range_summary AS SELECT p.margin_group,r.phase,r.phase_order,count(*) games,
      median(range_cents) median_range_cents,median(median_minute_abs_cents) median_minute_abs_cents
      FROM price_ranges r JOIN price_games p USING(game_id,ticker) JOIN range_games USING(game_id) GROUP BY 1,2,3''')
    c.execute('''CREATE OR REPLACE TABLE robustness AS
      SELECT 'All' subset,margin_group,phase,median(abs_net_cents) median_abs_net_cents,count(*) games
      FROM price_phases GROUP BY 2,3
      UNION ALL SELECT 'Regulation only',margin_group,phase,median(abs_net_cents),count(*) FROM price_phases
      WHERE max_period=2 GROUP BY 2,3
      UNION ALL SELECT 'Season '||season::VARCHAR,margin_group,phase,median(abs_net_cents),count(*) FROM price_phases GROUP BY 1,2,3''')
    c.execute('''CREATE OR REPLACE TABLE volume_robustness AS
      SELECT 'Regulation only' subset,market_family,margin_group,phase,count(*) games,median(contracts_per_minute) median_contracts_per_minute
      FROM game_phase_volume WHERE max_period=2 GROUP BY 2,3,4
      UNION ALL SELECT 'Season '||season::VARCHAR,market_family,margin_group,phase,count(*),median(contracts_per_minute)
      FROM game_phase_volume GROUP BY 1,2,3,4''')
    c.execute('''CREATE OR REPLACE TABLE half_ratios AS WITH x AS(
      SELECT game_id,market_family,margin_group,max(contracts_per_minute) FILTER(WHERE phase_order=1) first_rate,
      max(contracts_per_minute) FILTER(WHERE phase_order=3) second_rate FROM game_phase_volume GROUP BY 1,2,3)
      SELECT market_family,margin_group,count(*) FILTER(WHERE first_rate>0) games,
      median(second_rate/first_rate) FILTER(WHERE first_rate>0) median_second_to_first_rate FROM x GROUP BY 1,2''')
    checks = {}
    def check(name, value):
        checks[name] = bool(value)
        assert value, name
    check('unique_games',c.execute('SELECT count(*)=count(DISTINCT game_id) FROM games').fetchone()[0])
    check('three_positive_windows',c.execute('SELECT count(*)=3*(SELECT count(*) FROM games) AND min(epoch(finish_ts-begin_ts))>0 FROM windows').fetchone()[0])
    check('exact_phase_units_and_trades',c.execute('''WITH expected AS (
      SELECT market_family,CASE WHEN phase='Halftime proxy' THEN 'Halftime' ELSE phase END phase,
        sum(units) units,sum(trades) trades FROM src.phase_market
      WHERE phase IN ('First half','Halftime proxy','Second half / OT') GROUP BY 1,2), actual AS (
      SELECT market_family,phase,sum(units) units,sum(trades) trades FROM game_phase_volume GROUP BY 1,2)
      SELECT count(*)=0 FROM expected e FULL OUTER JOIN actual a USING(market_family,phase)
      WHERE e.units IS DISTINCT FROM a.units OR e.trades IS DISTINCT FROM a.trades''').fetchone()[0])
    check('unique_price_games',c.execute('SELECT count(*)=count(DISTINCT game_id) FROM price_games').fetchone()[0])
    check('balanced_price_phases',c.execute('SELECT count(*)=3*(SELECT count(*) FROM price_games) FROM price_phases').fetchone()[0])
    check('past_only_fresh_prices',c.execute('''SELECT count(*)=0 FROM price_games WHERE ts0>=start_ts
      OR ts0<start_ts-INTERVAL '5 minutes' OR th1>=half1_end_ts OR th2>=half2_start_ts OR tend>end_ts
      OR ph1 IS NULL OR ph2 IS NULL OR pend IS NULL''').fetchone()[0])
    check('phase_net_changes_telescope',c.execute('''SELECT count(*)=0 FROM (
      SELECT game_id,sum(end_price-begin_price) change FROM price_phases GROUP BY 1) x JOIN price_games p USING(game_id)
      WHERE abs(x.change-(p.pend-p.p0))>1e-10''').fetchone()[0])
    check('source_volume_validation',json.loads((BASE/'aggregation_validation.json').read_text())['passed'])
    cohort = rows(c,'''SELECT margin_group,count(*) volume_games,sum((max_period>2)::INTEGER) overtime_games,
      count(*) FILTER(WHERE game_id IN(SELECT game_id FROM price_games)) price_games,
      count(*) FILTER(WHERE game_id IN(SELECT game_id FROM range_games)) range_games
      FROM games GROUP BY 1 ORDER BY 1''')
    result = {'generated_at':datetime.now(timezone.utc).isoformat(),'definitions':{
      'close':'Final margin 1–5 points','middle':'Final margin 6–19 points','blowout':'Final margin 20+ points',
      'second_half':'Includes overtime','price_side':'Higher fresh pregame YES price; same side all phases',
      'volume_unit':'Contracts traded, not cash','boundary':'ESPN feed wall-clock proxy'},
      'cohort':cohort,'volume':rows(c,'SELECT * FROM volume_summary ORDER BY market_family,margin_group,phase_order'),
      'overall_volume':rows(c,'SELECT * FROM overall_volume ORDER BY market_family,phase_order'),
      'prices':rows(c,'SELECT * FROM price_summary ORDER BY margin_group,phase_order'),
      'ranges':rows(c,'SELECT * FROM range_summary ORDER BY margin_group,phase_order'),
      'half_ratios':rows(c,'SELECT * FROM half_ratios ORDER BY market_family,margin_group'),
      'robustness':rows(c,'SELECT * FROM robustness ORDER BY subset,margin_group,phase'),
      'checks':checks,'source_manifest_sha256':hashlib.sha256((RUN/'manifest.json').read_bytes()).hexdigest(),
      'base_timing_sha256':hashlib.sha256((BASE/'game_timing.parquet').read_bytes()).hexdigest(),
      'code_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    (OUT/'summary.json').write_text(json.dumps(result,indent=2,default=str))
    for name in ['games','game_phase_volume','overall_volume','volume_summary','price_games','price_phases',
                 'price_summary','range_summary','half_ratios','robustness','volume_robustness']:
        c.execute(f"COPY {name} TO ? (HEADER,DELIMITER ',')",[str(OUT/(name+'.csv'))])
    render(c,result)
    c.close()
    print(json.dumps({'cohort':cohort,'prices':result['prices'],'half_ratios':result['half_ratios'],
                      'checks':checks,'report':str(OUT/'report.html')},indent=2,default=str))


def render(c,result):
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'axes.spines.top':False,
      'axes.spines.right':False,'axes.spines.left':False,'text.color':'#172B4D','axes.labelcolor':'#172B4D'})
    def save(fig,name):
        fig.savefig(OUT/(name+'.png'),dpi=160,bbox_inches='tight')
        fig.savefig(OUT/(name+'.svg'),bbox_inches='tight')
        plt.close(fig)
    def grouped(ax,data,key,scale=1):
        for i,group in enumerate(GROUPS):
            values=[next(r[key] for r in data if r['margin_group']==group and r['phase']==phase)/scale for phase in PHASES]
            bars=ax.bar(np.arange(3)+(i-1)*.24,values,width=.23,color=COLORS[i],label=group)
            ax.bar_label(bars,fmt='%.1f',padding=4,fontsize=10)
        ax.set_xticks(range(3),['First half','Halftime','Second half / OT'])
        ax.set_ylim(0,ax.get_ylim()[1]*1.15);ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True)
    winner=[r for r in result['volume'] if r['market_family']=='game_winner']
    fig,axs=plt.subplots(1,2,figsize=(14,5.1),gridspec_kw={'wspace':.24})
    grouped(axs[0],winner,'median_contracts_per_minute',1000)
    axs[0].set_ylabel('Median contracts traded per wall-clock minute (k)')
    axs[0].set_title('Typical-game trading rate',loc='left')
    grouped(axs[1],winner,'median_game_share')
    axs[1].set_ylabel('Median share of a game’s in-game volume (%)')
    axs[1].set_title('Where each game’s volume occurs',loc='left')
    axs[0].legend(frameon=False,loc='upper left')
    fig.suptitle('Game-winner trading by phase and final score margin',x=.07,ha='left',fontsize=18,y=1.04)
    fig.text(.07,-.06,'Both team contracts • close: final margin 1–5; middle: 6–19; blowout: 20+ • second half includes OT',fontsize=10,color='#64748B')
    fig.text(.07,-.105,'Games have equal weight in medians. Median phase shares need not add to 100%. Classifications are retrospective.',fontsize=10,color='#64748B')
    save(fig,'phase_volume')
    fig,axs=plt.subplots(1,2,figsize=(14,5.1),gridspec_kw={'wspace':.25})
    grouped(axs[0],result['prices'],'median_abs_net_cents')
    axs[0].set_ylabel('Median absolute start-to-end price change (¢)');axs[0].set_title('Net change across each phase',loc='left')
    grouped(axs[1],result['ranges'],'median_range_cents')
    axs[1].set_ylabel('Median within-phase one-minute VWAP range (¢)');axs[1].set_title('Price range within each phase',loc='left')
    axs[0].legend(frameon=False,loc='upper left')
    fig.suptitle('How prices move: the same pregame favorite throughout',x=.07,ha='left',fontsize=18,y=1.04)
    fig.text(.07,-.06,'Net changes: all four checkpoints fresh within 5 min, past-only trades. Ranges: balanced subset with enough active minutes.',fontsize=10,color='#64748B')
    fig.text(.07,-.105,'Final score margin is known after the game; second-half prices also converge toward the result. Phase lengths differ.',fontsize=10,color='#64748B')
    save(fig,'phase_prices')
    fig,axs=plt.subplots(1,2,figsize=(14,5.1),gridspec_kw={'wspace':.25})
    grouped(axs[0],result['ranges'],'median_minute_abs_cents')
    axs[0].set_ylabel('Median game-level median |1-minute VWAP change| (¢)')
    axs[0].set_title('Price activity at a common one-minute interval',loc='left')
    overall=[r for r in result['overall_volume'] if r['market_family']=='game_winner']
    total=sum(float(r['contracts']) for r in overall)
    axs[1].bar(range(3),[float(r['contracts'])/total*100 for r in overall],color=['#589CC7','#E8AA4B','#2457C5'])
    for i,r in enumerate(overall):
        axs[1].text(i,float(r['contracts'])/total*100+1,f"{float(r['contracts'])/total*100:.1f}%",ha='center')
    axs[1].set_xticks(range(3),PHASES);axs[1].set_ylabel('Share of eligible in-game contracts traded (%)')
    axs[1].set_title('Pooled volume across all final margins',loc='left');axs[1].set_ylim(0,80)
    axs[0].legend(frameon=False,loc='upper left')
    fig.suptitle('Minute-scale price activity and overall trading mix',x=.07,ha='left',fontsize=18,y=1.04)
    fig.text(.07,-.06,'Only adjacent active minute bars entirely inside each phase; no interpolation across gaps. Right panel is volume-weighted.',fontsize=10,color='#64748B')
    save(fig,'minute_activity')
    def table(headers,data):
        return '<table><tr>'+''.join('<th>'+html.escape(str(x))+'</th>' for x in headers)+'</tr>'+''.join('<tr>'+''.join('<td>'+html.escape(str(x))+'</td>' for x in row)+'</tr>' for row in data)+'</table>'
    def image(name):
        return '<img alt="'+name.replace('_',' ')+'" src="data:image/png;base64,'+base64.b64encode((OUT/(name+'.png')).read_bytes()).decode()+'">'
    cohorts=table(['Final margin','Volume games','OT games','Paired price games','Minute/range games'],
      [[x['margin_group'],x['volume_games'],x['overtime_games'],x['price_games'],x['range_games']] for x in result['cohort']])
    volume=table(['Market','Final margin','Phase','Games','Contracts traded (m)','Median contracts/min'],
      [[r['market_family'],r['margin_group'],r['phase'],r['games'],f"{float(r['contracts'])/1e6:,.2f}",f"{r['median_contracts_per_minute']:,.0f}"] for r in result['volume']])
    prices=table(['Final margin','Phase','Games','Median net change','90th percentile','Moves ≥10¢'],
      [[r['margin_group'],r['phase'],r['games'],f"{r['median_abs_net_cents']:.1f}¢",f"{r['p90_abs_net_cents']:.1f}¢",f"{r['pct_move_10c']:.1f}%"] for r in result['prices']])
    robustness=table(['Subset','Final margin','Phase','Games','Median net change'],
      [[r['subset'],r['margin_group'],r['phase'],r['games'],f"{r['median_abs_net_cents']:.1f}¢"] for r in result['robustness']])
    style='body{font:16px/1.6 system-ui;color:#172b4d;background:#f5f7fb;margin:0}main{max-width:1200px;margin:auto;padding:40px;background:white}h1{font-size:36px}h2{margin-top:40px}img{width:100%;margin:25px 0}table{border-collapse:collapse;width:100%;font-size:13px}th,td{padding:9px;border-bottom:1px solid #dde4ed;text-align:left}th{background:#edf3fb}.note{background:#fff8e8;padding:18px;border-left:4px solid #df8d27}a{color:#2457c5}'
    methods='''<p class="note">Close = final margin 1–5 points; middle = 6–19; blowout = 20+. These are retrospective labels, not the score gap at the time of a trade. A close finish can follow a large earlier lead. Second half includes overtime; regulation-only results are below.</p>
      <p>Timing: inherited accepted ESPN feed start/end and halftime proxies. Only games with a plausible, complete three-phase split are eligible. The halftime restart uses the earliest second-period record, often a substitution. Trade snapshot ends December 30, 2026; completed game timing ends December 27. Contracts are quantities traded, not dollars or unique capital.</p>
      <p>Volume includes both team sides for winners and all listed lines for spreads/totals. All eligible relistings contribute their actual executions; game IDs are counted once. Zero-volume phases are retained. Median per-game trading rates divide exact quantities by wall-clock phase duration, including stoppages. This differs from total pooled volume and is still influenced by baseline popularity and pregame expectations.</p>
      <p>Prices use the same pregame-priced favorite in every phase, chosen before the result. All four boundaries require past-only observations no older than five minutes; all three phases use exactly the same eligible games within a margin group. The final checkpoint is at/before the feed end, not settlement. Absolute net change is an endpoint measure and misses reversals. Second-half convergence toward 0/100 is part of the measure.</p>
      <p><strong>Uneven price coverage:</strong> the fresh-checkpoint price sample contains about 74% of close games but only 20% of blowouts. Many one-sided games lack fresh trades near every boundary. Price results therefore describe selected liquid games; the volume sample is much broader. No missing end price is replaced with the settlement value.</p>
      <p>Range and minute-change statistics use size-weighted one-minute prices. Bars crossing phase boundaries are excluded; adjacent-minute moves require both consecutive minutes to have trades. All three phases must have at least 10/3/10 active minutes and 8/2/8 adjacent pairs. We take each game’s median absolute minute move, then the median across games. No filling through inactive minutes. These are executed prices, affected by bid/ask bounce, and the freshness/coverage gates select more liquid games.</p>
      <p>Validation: exact phase quantities reconcile to the original EDA aggregates; unique games, positive windows, balanced phase cohorts, past-only fresh checkpoints and telescoping signed changes all pass. Original market totals had already been reconciled to all source trade partitions. This extension reads the source and prior EDA databases without modifying them.</p>'''
    body=f'''<h1>In-game trading: halves, halftime and final margin</h1><p>Kalshi men's college basketball · Frozen historical snapshot · {len(result['cohort'])} margin groups</p>
      <p><strong>Main findings:</strong> game-winner trading shifts strongly into the second half in close games, but fades in blowouts. Halftime carries trading volume with little price movement. Spreads and totals retain second-half activity even when the winner is largely decided. The tables and figures below distinguish total volume, typical-game rates, endpoint price changes and within-phase ranges.</p>{methods}
      <h2>Eligible games</h2>{cohorts}<h2>Trading volume</h2>{image('phase_volume')}{image('minute_activity')}{volume}
      <h2>Price movement</h2>{image('phase_prices')}{prices}<h2>Season and overtime checks</h2>{robustness}
      <p>Volume equivalents for season and regulation-only checks are in <a href="volume_robustness.csv">volume_robustness.csv</a>.</p>
      <h2>Data and reproduction</h2><p><a href="volume_summary.csv">Volume summary</a> · <a href="price_summary.csv">Price summary</a> · <a href="range_summary.csv">Ranges and minute moves</a> · <a href="summary.json">Full results and checks</a></p>
      <p>Run <code>college_basketball/.venv/bin/python -m college_basketball.kalshi.analysis.in_game</code> from the project root. Derived database: <code>in_game.duckdb</code>. Individual game-phase rows and cohorts are exported alongside this report. Source/code hashes are in summary.json.</p>
      <p>Sources: Kalshi public executions; existing SportsDataverse/hoopR ESPN archive (CC BY 4.0). See the original EDA for matching and timing gates.</p>'''
    (OUT/'report.html').write_text('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CBB in-game trading</title><style>'+style+'</style><main>'+body+'</main></html>')


if __name__ == '__main__':
    main()
