"""Plot eventual-winner prices for a reproducible random sample of close regulation games."""
import argparse
import hashlib
import json
import random
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import duckdb
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from .prepare_timing import RUN, OUT as BASE, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int, default=20261230)
    args = parser.parse_args()
    out = BASE.parent/'in_game_v1'/f'random_close_games_{args.seed}'
    out.mkdir(parents=True, exist_ok=True)
    c = duckdb.connect(':memory:')
    c.execute("SET TimeZone='UTC'; SET threads=4")
    c.execute(f"ATTACH '{BASE.parent/'in_game_v1/in_game.duckdb'}' AS analysis (READ_ONLY)")
    c.execute(f"ATTACH '{BASE/'eda.duckdb'}' AS src (READ_ONLY)")
    eligible = rows(c, '''SELECT g.*,
      CASE WHEN g.home_score>g.away_score THEN g.home_team ELSE g.away_team END winner,
      CASE WHEN g.home_score>g.away_score THEN g.away_team ELSE g.home_team END loser,
      greatest(g.home_score,g.away_score) winner_score,least(g.home_score,g.away_score) loser_score,
      list(DISTINCT m.ticker ORDER BY m.ticker) winner_tickers
      FROM analysis.games g JOIN src.market_map m USING(game_id)
      WHERE g.final_margin BETWEEN 1 AND 5 AND g.max_period=2
        AND m.series_ticker='KXNCAAMBGAME' AND m.result='yes' AND m.timing_valid
      GROUP BY ALL ORDER BY g.game_id''')
    chosen = random.Random(args.seed).sample(eligible, 10)
    chosen.sort(key=lambda g: g['start_ts'])
    c.execute('''CREATE TABLE paths(game_id VARCHAR,relative_minute INTEGER,
      elapsed_minutes DOUBLE,yes_price_cents DOUBLE,contracts DOUBLE,trades BIGINT)''')
    fig, ax = plt.subplots(figsize=(15,9))
    palette = plt.get_cmap('tab10').colors
    for i,g in enumerate(chosen):
        paths = [str(RUN/'trades'/ticker.split('-')[0]/(ticker+'.parquet')) for ticker in g['winner_tickers']]
        c.execute('''INSERT INTO paths WITH raw AS (
          SELECT created_time::TIMESTAMPTZ ts,count_fp::DECIMAL(38,8) qty,
            yes_price_dollars::DOUBLE price FROM read_parquet(?,union_by_name=true,hive_partitioning=false)
          WHERE is_canonical AND created_time::TIMESTAMPTZ BETWEEN ? AND ?), bars AS (
          SELECT floor(epoch(ts-?::TIMESTAMPTZ)/60)::INTEGER minute_idx,
            sum(qty*price)/sum(qty)*100 price,sum(qty) contracts,count(*) trades FROM raw GROUP BY 1)
          SELECT ?,minute_idx,least(minute_idx+.5,epoch(?::TIMESTAMPTZ-?::TIMESTAMPTZ)/60),price,contracts,trades
          FROM bars''',[paths,g['start_ts'],g['end_ts'],g['start_ts'],g['game_id'],g['end_ts'],g['start_ts']])
        bars = rows(c,'SELECT * FROM paths WHERE game_id=? ORDER BY relative_minute',[g['game_id']])
        assert len(bars)>=2, f"Too few observations for sampled game {g['game_id']}; do not silently resample"
        xs,ys=[],[]
        for j,b in enumerate(bars):
            if j and b['relative_minute']-bars[j-1]['relative_minute']>5:
                xs.append(np.nan);ys.append(np.nan)
            xs.append(b['elapsed_minutes']);ys.append(b['yes_price_cents'])
        day=g['start_ts'].astimezone(ZoneInfo('America/New_York')).strftime('%b %d, %Y')
        label=f"{g['winner']} over {g['loser']}  {g['winner_score']}–{g['loser_score']}  ·  {day}"
        ax.plot(xs,ys,color=palette[i],linewidth=1.8,alpha=.9,label=label)
        ax.plot(xs[-1],ys[-1],marker='o',markersize=4,color=palette[i])
        g.update({'color':matplotlib.colors.to_hex(palette[i]),'active_minutes':len(bars),
          'in_game_trades':sum(b['trades'] for b in bars),'legend_label':label})
    ax.set_ylim(0,102);ax.set_xlim(left=0)
    ax.set_yticks(np.arange(0,101,10))
    ax.set_xlabel('Elapsed wall-clock minutes from recorded game start',fontsize=12,labelpad=10)
    ax.set_ylabel('Eventual winner’s YES price (¢)',fontsize=12,labelpad=10)
    ax.grid(alpha=.18);ax.spines[['top','right']].set_visible(False)
    ax.set_title('Ten random close games — eventual winner’s price',loc='left',fontsize=21,pad=30,color='#172B4D')
    ax.text(0,1.035,'Final margin 1–5 points · regulation only · one-minute volume-weighted trade prices',
      transform=ax.transAxes,fontsize=12,color='#64748B')
    ax.legend(loc='upper left',bbox_to_anchor=(0,-.17),ncol=2,frameon=False,
      fontsize=10,columnspacing=2,handlelength=3)
    fig.subplots_adjust(left=.08,right=.98,top=.88,bottom=.30)
    fig.text(.08,.025,f'Random seed {args.seed} · sampled from {len(eligible):,} eligible games · gaps >5 minutes are left unconnected',
      fontsize=10,color='#64748B')
    fig.text(.08,.002,'Winning team selected retrospectively; lines stop at each game’s feed-end timestamp. No settlement-price filling. Game timing is a feed proxy.',
      fontsize=10,color='#64748B')
    for suffix in ['png','svg']:
        fig.savefig(out/('winner_prices.'+suffix),dpi=180,bbox_inches='tight',facecolor='white')
    plt.close(fig)
    c.execute("COPY (SELECT * FROM paths ORDER BY game_id,relative_minute) TO ? (HEADER,DELIMITER ',')",[str(out/'price_paths.csv')])
    checks = {'ten_distinct_games':len({g['game_id'] for g in chosen})==10,
      'all_close_regulation':all(1<=g['final_margin']<=5 and g['max_period']==2 for g in chosen),
      'ten_distinct_colors':len({g['color'] for g in chosen})==10,
      'valid_prices':c.execute('SELECT bool_and(yes_price_cents BETWEEN 0 AND 100 AND elapsed_minutes>=0) FROM paths').fetchone()[0]}
    assert all(checks.values())
    result={'created_at':datetime.now(timezone.utc).isoformat(),'seed':args.seed,'eligible_games':len(eligible),
      'selection':'Uniform random sample without replacement, then chronological legend order. No price-pattern or freshness selection.',
      'price':'Eventual winning team YES, one-minute quantity-weighted actual executions, only start through end; no endpoint filling.',
      'source_manifest_sha256':hashlib.sha256((RUN/'manifest.json').read_bytes()).hexdigest(),
      'code_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'checks':checks,'games':chosen}
    (out/'selected_games.json').write_text(json.dumps(result,indent=2,default=str))
    print(json.dumps({'chart':str(out/'winner_prices.png'),'eligible_games':len(eligible),'checks':checks,
      'games':[g['legend_label'] for g in chosen]},indent=2))
    c.close()


if __name__=='__main__':
    main()
