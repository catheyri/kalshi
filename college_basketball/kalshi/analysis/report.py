"""Render reproducible CBB coverage, volume and price-movement figures/report."""
import base64
import html
import io
import json
import hashlib
from datetime import date,datetime,timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import duckdb
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import numpy as np

from .prepare_timing import ROOT,RUN,OUT,rows

HERE=Path(__file__).resolve().parent
BLUE='#2457C5';TEAL='#168578';ORANGE='#DF8D27';INK='#172B4D';MUTED='#64748B'
LABELS={'game_winner':'Game winners','full_game_spread':'Full-game spreads','full_game_total':'Full-game totals',
        'march_madness':'March Madness futures','half_game':'Half-game markets','conference_tournament':'Conference tournaments',
        'season_and_other':'Season / other','game_prop':'Game props','team_total':'Team totals'}
PHASES=['Pregame','First half','Halftime proxy','Second half / OT','In-game (unsplit)','Postgame','Unclassified timing']
PHASE_COLORS=['#94A9C8','#589CC7','#E8AA4B','#2457C5','#8A79AE','#48A799','#D7DCE3']
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'axes.titlesize':14,'axes.labelcolor':INK,
    'text.color':INK,'axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,
    'axes.edgecolor':'#CAD2DC','xtick.color':MUTED,'ytick.color':MUTED,'figure.facecolor':'white',
    'axes.facecolor':'white','savefig.facecolor':'white'})


def save(fig,name):
    fig.savefig(OUT/(name+'.png'),dpi=170,bbox_inches='tight')
    fig.savefig(OUT/(name+'.svg'),bbox_inches='tight')
    plt.close(fig)


def table(headers,records):
    return '<table><thead><tr>'+''.join('<th>'+html.escape(str(x))+'</th>' for x in headers)+'</tr></thead><tbody>'+''.join(
        '<tr>'+''.join('<td>'+html.escape(str(x))+'</td>' for x in r)+'</tr>' for r in records)+'</tbody></table>'


def image(name,caption):
    data=base64.b64encode((OUT/(name+'.png')).read_bytes()).decode()
    return '<figure><img src="data:image/png;base64,'+data+'" alt="'+html.escape(caption)+'"><figcaption>'+html.escape(caption)+'</figcaption></figure>'


def main():
    c=duckdb.connect(str(OUT/'eda.duckdb'))
    c.execute("SET TimeZone='UTC';SET threads=4;SET memory_limit='2GB'")
    family=rows(c,'SELECT * FROM family_coverage ORDER BY contracts DESC')
    total_volume=sum(float(r['contracts']) for r in family)
    total_trades=sum(r['trades'] for r in family)
    total_markets=sum(r['markets'] for r in family)
    manifest=json.loads((RUN/'manifest.json').read_text())
    cutoff=datetime.fromtimestamp(manifest['max_ts'],timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
    timing=json.loads((OUT/'timing_summary.json').read_text())
    c.execute("""CREATE OR REPLACE TABLE coverage_monthly AS
      WITH linked AS(SELECT DISTINCT game_id FROM game_timing WHERE matched),
           scope AS(SELECT s.*,date_trunc('month',s.date::TIMESTAMPTZ AT TIME ZONE 'America/New_York')::DATE AS month,
                    l.game_id IS NOT NULL observed FROM schedule s LEFT JOIN linked l ON s.game_id::VARCHAR=l.game_id
                    WHERE s.season>=2026 AND s.status_type_completed)
      SELECT month,COUNT(*) schedule_games,SUM(observed) covered_games FROM scope GROUP BY 1 ORDER BY 1""")
    cov=rows(c,'SELECT *,covered_games*100.0/schedule_games coverage_pct FROM coverage_monthly')
    c.execute("""CREATE OR REPLACE TABLE monthly_volume AS SELECT date_trunc('month',trade_date)::DATE AS month,
                    market_family,SUM(units)/100.0 contracts,SUM(trades) trades FROM daily_volume GROUP BY 1,2 ORDER BY 1,2""")
    monthly=rows(c,'SELECT * FROM monthly_volume')
    phase=rows(c,'SELECT * FROM phase_volume')
    phase_lookup={(r['market_family'],r['phase']):float(r['units'])/100 for r in phase}
    core=['game_winner','full_game_spread','full_game_total']
    phase_summary=[]
    for fam in core:
        total=sum(phase_lookup.get((fam,p),0) for p in PHASES)
        unknown=phase_lookup.get((fam,'Unclassified timing'),0);known=total-unknown
        pre=phase_lookup.get((fam,'Pregame'),0);post=phase_lookup.get((fam,'Postgame'),0)
        phase_summary.append({'market_family':fam,'total_contracts':total,'classified_contracts':known,
                              'classified_pct':100*known/total,'pregame_pct_classified':100*pre/known,
                              'in_game_pct_classified':100*(known-pre-post)/known,'postgame_pct_classified':100*post/known})
    price=rows(c,"""SELECT COUNT(*) games,median(pre_abs_move_pp) pre_median,quantile_cont(pre_abs_move_pp,.9) pre_p90,
      median(live_abs_move_pp) live_median,quantile_cont(live_abs_move_pp,.9) live_p90,
      avg((pre_abs_move_pp>=10-1e-8)::INTEGER)*100 pre_over10_pct,
      avg((live_abs_move_pp>=10-1e-8)::INTEGER)*100 live_over10_pct FROM paired_price_moves""")[0]
    season_price=rows(c,"""SELECT season,COUNT(*) games,median(pre_abs_move_pp) pre_median,median(live_abs_move_pp) live_median
                         FROM paired_price_moves GROUP BY 1 ORDER BY 1""")
    range_stats=rows(c,"""SELECT COUNT(*) games,median(pre_range)*100 pre_range_median,
       median(live_range)*100 live_range_median FROM price_ranges WHERE pre_active_minutes>=6 AND live_active_minutes>=20""")[0]
    sensitivity=rows(c,"""WITH x AS(SELECT market_family,label,phase,units,SUM(units) OVER(PARTITION BY market_family,label) total
      FROM timing_sensitivity) SELECT market_family,phase,MIN(100.0*units/total) min_pct,MAX(100.0*units/total) max_pct
      FROM x GROUP BY 1,2 ORDER BY 1,2""")
    concentration=rows(c,"""WITH g AS(SELECT coalesce(game_id,event_ticker) game,SUM(contracts) volume
       FROM event_volume WHERE market_family='game_winner' GROUP BY 1),r AS(SELECT *,row_number() OVER(ORDER BY volume DESC) rank,
       COUNT(*) OVER() n,SUM(volume) OVER() total FROM g)
       SELECT MAX(n) games,MAX(volume) largest_game_contracts,
       SUM(volume) FILTER(WHERE rank<=ceil(n*.1))/MAX(total)*100 top10_pct_volume FROM r""")[0]
    duplicate=rows(c,"""SELECT COUNT(*) duplicated_game_ids,SUM(n-1) extra_listings FROM
                    (SELECT game_id,COUNT(*) n FROM game_timing WHERE matched GROUP BY 1 HAVING COUNT(*)>1)""")[0]
    timings=rows(c,"""SELECT MIN(kalshi_game_date) first_game_date,MAX(kalshi_game_date) last_listed_game_date,
      MIN(start_ts) FILTER(WHERE timing_valid) first_timed_game,MAX(end_ts) FILTER(WHERE timing_valid) last_timed_game,
      median(start_delay_minutes) FILTER(WHERE timing_valid) median_start_delay_minutes,
      median(duration_minutes) FILTER(WHERE timing_valid) median_duration_minutes FROM game_timing""")[0]
    # Family coverage: contract count is not game count, and volume is not dollars.
    fig,axs=plt.subplots(1,2,figsize=(13.5,5.5),sharey=True,gridspec_kw={'wspace':.16})
    y=np.arange(len(family));labels=[LABELS[r['market_family']] for r in family]
    axs[0].barh(y,[r['markets']/1000 for r in family],color='#9EB3D8',height=.66)
    axs[1].barh(y,[float(r['contracts'])/1e9 for r in family],color=BLUE,height=.66)
    axs[0].set_yticks(y,labels);axs[0].invert_yaxis()
    for ax in axs:ax.grid(axis='x',alpha=.16);ax.set_axisbelow(True);ax.tick_params(axis='y',length=0)
    axs[0].set_title('Number of listed contracts',loc='left',pad=15);axs[0].set_xlabel('Thousands of contracts')
    axs[1].set_title('Actual trading volume',loc='left',pad=15);axs[1].set_xlabel('Billions of contracts traded')
    axs[1].set_xlim(0,max(float(r['contracts']) for r in family)/1e9*1.2)
    for i,r in enumerate(family):axs[1].text(float(r['contracts'])/1e9+.06,i,f"{100*float(r['contracts'])/total_volume:.1f}%",va='center',fontsize=10)
    fig.suptitle('Many more spread/total lines; most volume is in game winners',x=.02,ha='left',fontsize=18,y=1.02)
    fig.text(.02,-.035,'All selected series and statuses • alternative lines and team-side contracts are separate markets • volume is not cash wagered',color=MUTED,fontsize=10)
    save(fig,'market_coverage')
    # Historical game availability against the local, completed ESPN schedule.
    fig,ax=plt.subplots(figsize=(12,5))
    x=np.arange(len(cov));den=np.array([r['schedule_games'] for r in cov]);num=np.array([r['covered_games'] for r in cov])
    ax.bar(x,den,color='#E5EAF2',label='Other games in archived ESPN schedule',width=.65)
    ax.bar(x,num,color=BLUE,label='Observed Kalshi game-winner coverage',width=.65)
    ax.set_xticks(x,[r['month'].strftime('%b %Y') for r in cov]);ax.set_ylabel('Completed games');ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True)
    for i,r in enumerate(cov):ax.text(i,r['schedule_games']+30,f"{r['coverage_pct']:.1f}%",ha='center',fontsize=10)
    ax.set_ylim(0,max(den)*1.16);ax.legend(frameon=False,ncol=2,loc='upper left',bbox_to_anchor=(0,-.13))
    ax.set_title('Game coverage is broad, but does not include every scheduled game',loc='left',pad=16,fontsize=17)
    fig.text(.02,-.09,'Unique ESPN game IDs • completed schedule only • December 2026 denominator ends Dec 27 • not an official Division I census',fontsize=10,color=MUTED)
    save(fig,'game_schedule_coverage')
    # Actual trade timestamps, not allocation of lifetime volume to closing month.
    observed_months=sorted({r['month'] for r in monthly});months=[];cursor=observed_months[0]
    while cursor<=observed_months[-1]:
        months.append(cursor);cursor=date(cursor.year+int(cursor.month==12),1 if cursor.month==12 else cursor.month+1,1)
    lookup={(r['month'],r['market_family']):float(r['contracts']) for r in monthly}
    fig,ax=plt.subplots(figsize=(13.5,5.3));base=np.zeros(len(months))
    groups=[('game_winner','Game winners',BLUE),('full_game_spread','Spreads',TEAL),('full_game_total','Totals','#58A9BE'),('march_madness','March Madness futures',ORANGE),('other','Other','#9DA6B6')]
    for fam,label,color in groups:
        values=np.array([sum(lookup.get((m,f),0) for f in LABELS if f not in [x[0] for x in groups[:-1]]) if fam=='other' else lookup.get((m,fam),0) for m in months])/1e9
        ax.bar(np.arange(len(months)),values,bottom=base,color=color,width=.8,label=label);base+=values
    ax.set_xticks(np.arange(len(months)),[m.strftime('%b\n%Y') for m in months],fontsize=9);ax.set_ylabel('Billions of contracts traded')
    ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True);ax.legend(frameon=False,ncol=5,loc='upper left',bbox_to_anchor=(0,-.13))
    ax.set_title('When the trading actually happened',loc='left',pad=16,fontsize=18)
    fig.text(.02,-.07,'Grouped by UTC trade timestamp • January 2025 onward includes futures • final month is partial at '+cutoff,fontsize=10,color=MUTED)
    save(fig,'trading_calendar')
    # Every full-game execution is represented, including uncertain timing.
    fig,ax=plt.subplots(figsize=(13.5,4.8));left=np.zeros(3)
    for ph,color in zip(PHASES,PHASE_COLORS):
        values=np.array([100*phase_lookup.get((f,ph),0)/phase_summary[i]['total_contracts'] for i,f in enumerate(core)])
        ax.barh(np.arange(3),values,left=left,color=color,label=ph,height=.55)
        for i,v in enumerate(values):
            if v>=4:ax.text(left[i]+v/2,i,f'{v:.1f}%',ha='center',va='center',fontsize=10,color='white' if ph=='Second half / OT' else INK)
        left+=values
    ax.set_yticks(np.arange(3),[LABELS[f] for f in core]);ax.invert_yaxis();ax.set_xlim(0,100)
    ax.set_xlabel('Share of all contracts traded in each market family');ax.xaxis.set_major_formatter(mtick.PercentFormatter())
    ax.tick_params(axis='y',length=0);ax.legend(frameon=False,ncol=4,loc='upper left',bbox_to_anchor=(0,-.19),fontsize=10)
    ax.set_title('Trading is concentrated during play, especially the second half',loc='left',pad=18,fontsize=17)
    fig.text(.02,-.17,'ESPN feed wall-clock proxies; halftime ends at the first second-half record • unclassified volume remains visible',fontsize=10,color=MUTED)
    save(fig,'game_phase_volume')
    # Same-game paired observations, with explicit staleness limits.
    values=c.execute('SELECT pre_abs_move_pp,live_abs_move_pp FROM paired_price_moves').fetchnumpy()
    pre=values['pre_abs_move_pp'];live=values['live_abs_move_pp']
    fig,axs=plt.subplots(1,2,figsize=(13.5,5.3),gridspec_kw={'wspace':.25})
    b=axs[0].boxplot([pre,live],orientation='horizontal',tick_labels=['Final pregame hour','First hour after start'],patch_artist=True,
          showfliers=False,whis=(10,90),widths=.55,medianprops={'color':INK,'linewidth':2})
    for artist,color in zip(b['boxes'],[TEAL,BLUE]):artist.set_facecolor(color);artist.set_alpha(.65)
    axs[0].invert_yaxis();axs[0].set_xlabel('Absolute YES-price change (cents)');axs[0].grid(axis='x',alpha=.15)
    for i,arr in enumerate([pre,live],1):axs[0].text(np.median(arr)+.5,i-.34,f'Median {np.median(arr):.0f}¢',fontsize=11)
    for arr,color,label in [(pre,TEAL,'Pregame'),(live,BLUE,'In-game')]:
        xx=np.sort(arr);yy=100*(1-np.arange(1,len(xx)+1)/len(xx))
        axs[1].step(xx,yy,where='post',color=color,label=label,linewidth=2)
    axs[1].set_xlim(0,70);axs[1].set_ylim(0,100);axs[1].axvline(10,color='#B5BEC8',linestyle=':',linewidth=1)
    axs[1].set_xlabel('Absolute change (cents)');axs[1].set_ylabel('Games exceeding that change (%)');axs[1].legend(frameon=False);axs[1].grid(alpha=.15)
    fig.suptitle(f"Prices move much more after the game starts  |  {price['games']:,} paired games",x=.02,ha='left',fontsize=18,y=1.01)
    fig.text(.02,-.045,'One pregame-priced favorite per game • last-trade snapshots at −60, 0 and +60 min • boxes: 25–75%; whiskers: 10–90%',fontsize=10,color=MUTED)
    fig.text(.02,-.09,'Maximum staleness: 15 min at −60; 5 min at start and +60 • feed-start proxy, not a guaranteed exchange/game synchronization',fontsize=10,color=MUTED)
    save(fig,'price_movement')
    # Four highest-volume game events with valid timing and a fresh pregame side.
    examples=rows(c,"""SELECT p.*,e.contracts FROM price_candidates p JOIN event_volume e USING(event_ticker)
                       WHERE e.market_family='game_winner' ORDER BY e.contracts DESC LIMIT 4""")
    fig=plt.figure(figsize=(14,11.2));outer=fig.add_gridspec(2,2,hspace=.49,wspace=.20,top=.88,bottom=.10)
    for i,e in enumerate(examples):
        grid=outer[i//2,i%2].subgridspec(2,1,height_ratios=[3,1],hspace=.08)
        ax=fig.add_subplot(grid[0]);vol=fig.add_subplot(grid[1],sharex=ax)
        bars=rows(c,"""SELECT relative_minute,vwap,units FROM winner_minutes WHERE ticker=? AND relative_minute>=-60
                       AND first_ts<=?::TIMESTAMPTZ+INTERVAL '5 minutes' ORDER BY relative_minute""",[e['ticker'],str(e['end_ts'])])
        xs=[];ys=[]
        for j,b0 in enumerate(bars):
            if j and b0['relative_minute']-bars[j-1]['relative_minute']>5:xs.append(np.nan);ys.append(np.nan)
            xs.append(b0['relative_minute']+.5);ys.append(b0['vwap']*100)
        ax.plot(xs,ys,color=BLUE,linewidth=1.7)
        end=(e['end_ts']-e['start_ts']).total_seconds()/60
        for a in [ax,vol]:
            a.axvspan(-60,0,color='#EEF1F6',zorder=0);a.axvline(0,color=MUTED,linestyle='--',linewidth=.9)
            a.axvline(end,color=MUTED,linestyle=':',linewidth=.9)
            if e['halftime_valid']:
                h1=(e['half1_end_ts']-e['start_ts']).total_seconds()/60;h2=(e['half2_start_ts']-e['start_ts']).total_seconds()/60
                a.axvspan(h1,h2,color='#FFF0D8',zorder=0)
            a.set_xlim(-60,max(end+5,130))
        ax.set_ylim(0,100);ax.set_ylabel(f"{e['team']} YES price (¢)")
        ax.set_title(e['event_title']+'\n'+e['start_ts'].astimezone(ZoneInfo('America/New_York')).strftime('%d %b %Y')+f" (ET)  ·  {float(e['contracts'])/1e6:.1f}m contracts",loc='left',fontsize=12,pad=12)
        ax.grid(axis='y',alpha=.12);ax.text(.02,.06,f"Pregame {e['p0']*100:.0f}¢ · team {'won' if e['result']=='yes' else 'lost'}",transform=ax.transAxes,fontsize=10)
        ax.tick_params(labelbottom=False)
        vol.bar([b['relative_minute']+.5 for b in bars],[float(b['units'])/100/1000 for b in bars],width=1,color=TEAL)
        vol.set_ylabel('Vol. (k)',fontsize=9);vol.set_xlabel('Wall-clock minutes from recorded start',fontsize=10);vol.tick_params(labelsize=9)
    fig.suptitle('Four high-volume games: trade-price paths and minute volume',x=.03,ha='left',fontsize=18,y=.985)
    fig.text(.03,.012,'One-minute, size-weighted YES trade prices for the pregame-priced favorite • gray: pregame; amber: halftime proxy; dotted line: end',fontsize=10,color=MUTED)
    save(fig,'example_price_paths')
    summary={'cutoff_utc':cutoff,'total_markets':total_markets,'total_trades':total_trades,'total_contracts':total_volume,
      'families':family,'schedule_coverage':cov,'timing':timing,'timing_ranges':timings,'phase_summary':phase_summary,
      'price_moves':price,'price_by_season':season_price,'ranges':range_stats,'sensitivity':sensitivity,
      'concentration':concentration,'duplicate_game_listings':duplicate,'examples':examples}
    (OUT/'summary.json').write_text(json.dumps(summary,indent=2,default=str))
    provenance={'generated_at':datetime.now(timezone.utc).isoformat(),
       'trade_snapshot_manifest':str(RUN/'manifest.json'),'trade_snapshot_sha256':hashlib.sha256((RUN/'manifest.json').read_bytes()).hexdigest(),
       'bulk_manifest':str(ROOT/'data/bulk/manifest.json'),'bulk_manifest_sha256':hashlib.sha256((ROOT/'data/bulk/manifest.json').read_bytes()).hexdigest(),
       'timing_sha256':hashlib.sha256((OUT/'game_timing.parquet').read_bytes()).hexdigest(),
       'code_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in HERE.glob('*.py')}}
    (OUT/'provenance.json').write_text(json.dumps(provenance,indent=2))
    for name in ['coverage_monthly','monthly_volume']:
        c.execute(f"COPY {name} TO ? (HEADER,DELIMITER ',')",[str(OUT/(name+'.csv'))])
    # Standalone report: charts are embedded so it remains readable when shared.
    winner=phase_summary[0];game_share=float(family[0]['contracts'])/total_volume*100
    family_table=table(['Family','Contracts listed','Kalshi events','Traded markets','Contracts traded','Volume share'],[
        [LABELS[r['market_family']],f"{r['markets']:,}",f"{r['kalshi_events']:,}",f"{r['traded_markets']:,}",f"{float(r['contracts'])/1e6:,.2f}m",f"{float(r['contracts'])/total_volume*100:.2f}%"] for r in family])
    phase_table=table(['Family','Volume with accepted timing','Pregame¹','During game¹','Postgame¹'],[
        [LABELS[r['market_family']],f"{r['classified_pct']:.2f}%",f"{r['pregame_pct_classified']:.2f}%",f"{r['in_game_pct_classified']:.2f}%",f"{r['postgame_pct_classified']:.2f}%"] for r in phase_summary])
    price_table=table(['Window','Median absolute change','90th percentile','Games moving ≥10¢'],[
        ['Final pregame hour',f"{price['pre_median']:.1f}¢",f"{price['pre_p90']:.1f}¢",f"{price['pre_over10_pct']:.2f}%"],
        ['First hour after recorded start',f"{price['live_median']:.1f}¢",f"{price['live_p90']:.1f}¢",f"{price['live_over10_pct']:.2f}%"]])
    sensitivity_table=table(['Family','Boundary category','Share under ±2-minute scenarios'],[
        [LABELS[r['market_family']],r['phase'],f"{r['min_pct']:.2f}% – {r['max_pct']:.2f}%"] for r in sensitivity])
    style='''body{font-family:system-ui,-apple-system,sans-serif;color:#172b4d;background:#f5f7fb;margin:0;line-height:1.6}main{max-width:1180px;margin:0 auto;background:white;padding:44px 56px}h1{font-size:38px;line-height:1.15;margin:0 0 14px}h2{font-size:25px;margin-top:48px;border-top:1px solid #dde4ed;padding-top:28px}h3{font-size:18px}p,li{max-width:1000px}small,.muted,figcaption{color:#64748b}.kpis{display:flex;gap:16px;margin:30px 0;flex-wrap:wrap}.kpi{background:#edf3fb;padding:18px 24px;flex:1;border-radius:8px}.kpi strong{display:block;font-size:30px;color:#2457c5}table{border-collapse:collapse;width:100%;font-size:14px;margin:22px 0}th{text-align:left;background:#edf3fb}th,td{padding:11px;border-bottom:1px solid #e4e9f1}td:not(:first-child){font-variant-numeric:tabular-nums}figure{margin:32px 0}img{width:100%;height:auto}figcaption{font-size:13px}a{color:#2457c5}.note{border-left:4px solid #df8d27;padding:12px 20px;background:#fff8e8}code{font-size:13px;background:#edf1f5;padding:3px 5px}nav a{margin-right:22px}@media(max-width:700px){main{padding:24px 18px}h1{font-size:30px}table{font-size:11px;display:block;overflow:auto}.kpi{min-width:140px}}'''
    body=f'''<header><p class="muted">KALSHI · MEN'S COLLEGE BASKETBALL · FIRST EDA</p><h1>Coverage, volume and prices around games</h1><p>Frozen trade snapshot through {cutoff}. Public executions across 136 selected series; source data remains unchanged.</p></header>
      <nav><a href="#coverage">Coverage</a><a href="#volume">Volume</a><a href="#prices">Prices</a><a href="#methods">Methods</a></nav>
      <div class="kpis"><div class="kpi"><strong>{total_trades/1e6:.2f}m</strong>individual executions</div><div class="kpi"><strong>{total_volume/1e9:.3f}bn</strong>contracts traded</div><div class="kpi"><strong>{total_markets:,}</strong>listed contracts</div></div>
      <p><strong>The main pattern:</strong> game winners account for {game_share:.1f}% of volume. Within game-winner volume with accepted timing, {winner['in_game_pct_classified']:.1f}% trades during the game, including halftime. In the same {price['games']:,} games with fresh price checkpoints, the median absolute price change rises from {price['pre_median']:.0f}¢ in the pregame hour to {price['live_median']:.0f}¢ in the first hour after the recorded start.</p>
      <p class="note">Volume means contracts traded, not dollars wagered, unique capital, or order-book depth. A market is a team-side or line contract; a Kalshi event is not necessarily a unique basketball game.</p>
      <h2 id="coverage">1. Market coverage</h2>{family_table}
      {image('market_coverage','All listed contract families; volume is summed from actual downloaded executions, not the catalog snapshot.')}
      <p>Market records begin in January 2025, but game-winner listings begin on <strong>{timings['first_game_date']}</strong>. Earlier records are futures and tournament-related markets. The catalog also contains future game listings through {timings['last_listed_game_date']}; those are not treated as completed games.</p>
      <p>{timing['matched']:,} of {timing['events']:,} game-winner events match the archived ESPN schedule; {timing['events']-timing['matched']:,} remain unmatched. There are {duplicate['duplicated_game_ids']} ESPN game IDs with multiple Kalshi listings, usually reschedules or ticker variants. Schedule coverage below counts each ESPN game once.</p>
      {image('game_schedule_coverage','Denominator: completed games in the local ESPN schedule. The archive includes mixed division/coverage cases and is not an official Division I census.')}
      <h2 id="volume">2. Trading volume</h2>
      {image('trading_calendar','Monthly activity uses each trade’s execution timestamp. It does not assign a market’s lifetime volume to its settlement month.')}
      <p>The top 10% of game-winner game groups account for <strong>{concentration['top10_pct_volume']:.1f}%</strong> of game-winner volume. This concentration makes volume-weighted averages and typical-game averages materially different summaries.</p>
      {image('game_phase_volume','All volume in the three full-game families is reconciled into one phase; records with unaccepted timing remain unclassified.')}
      {phase_table}<p class="muted">¹ Shares of classified volume only; the chart above includes unclassified volume in its denominator. During-game includes halftime and overtime. Postgame is after the feed’s End Game timestamp, not after settlement.</p>
      <h3>Boundary sensitivity</h3><p>Move the start or end boundary independently by two minutes. These are sensitivity scenarios, not uncertainty intervals or a claim about feed latency.</p>{sensitivity_table}
      <h2 id="prices">3. How prices move</h2>{price_table}
      {image('price_movement','Each pair uses the same game and the same pregame-priced favorite. These are executed YES prices, not midquotes or an independently estimated win probability.')}
      <p>The paired cohort contains {price['games']:,} distinct ESPN games. It requires fresh trades on both team contracts before the start, then fresh observations for the selected favorite at −60 minutes, the start, and +60 minutes. It therefore emphasizes games with sufficient trading activity; it is not the entire market population.</p>
      <p>For a separate {range_stats['games']:,}-game subset with at least six active pregame minutes and twenty active in-game minutes, the median one-minute VWAP range is {range_stats['pre_range_median']:.1f}¢ in the final pregame hour and {range_stats['live_range_median']:.1f}¢ across the full game. The latter window is longer, so this is a descriptive range comparison rather than equal-duration volatility.</p>
      {image('example_price_paths','The four highest-volume eligible game events, selected by volume rather than dramatic price moves. Minute-volume bars refer only to the displayed team contract; title volumes include both sides.')}
      <h2 id="methods">4. Timing, validation and limits</h2>
      <ul><li><strong>Matching:</strong> exact normalized team aliases on the event date, then independently corroborated Kalshi team UUIDs. Adjacent-day matches additionally require the same team pair and a compatible market close. No fuzzy-name matching. Full matches, exceptions and UUID support are saved.</li>
      <li><strong>Timing:</strong> {timing['timing_valid']:,} winner events pass the timing/outcome gates. Start is an explicit first-period <em>Start game</em> at 20:00; end is the explicit <em>End Game</em> record. These are ESPN feed wall-clock proxies, not independently observed tipoff/buzzer timestamps. The accepted subset rejects conflicting boundaries, implausible duration, schedule/outcome/final-score discrepancies and excessive backward wall-clock jumps.</li>
      <li><strong>Halftime:</strong> the end-of-first-half record to the earliest second-half record, often a substitution. It is a proxy for the break; {timing['halftime_valid']:,} accepted events have plausible halftime boundaries. Other accepted games retain an unsplit in-game bucket.</li>
      <li><strong>Schedule freshness:</strong> the local completed schedule and PBP end on December 27, 2026; later games in the December 30 trade snapshot may have unclassified timing. Failed timing gates do not remove trades from coverage or total volume.</li>
      <li><strong>Prices:</strong> last observed trades as of each checkpoint. No future filling. Maximum observation age: 15 minutes at −60, five minutes at the start and +60. Both pregame team prices must be fresh and sum to 0.90–1.10. Relistings are resolved by pregame volume; the favorite is the higher pregame price, not the eventual winner. The game must still be underway at +60.</li>
      <li><strong>Reconciliation:</strong> all {total_trades:,} canonical trades and exact hundredths-of-contract quantities reconcile per market to the download checkpoints. Daily totals and phase totals reconcile. Three finalized contracts have small public-trade/catalog-volume discrepancies, retained as source flags; all analysis uses the actual executions.</li>
      <li><strong>Interpretation:</strong> prices include bid/ask bounce and execution selection. This is retrospective market behavior, not a tested trading strategy or an as-of feature set.</li></ul>
      <h3>Outputs and reproduction</h3><p>Analytical database: <code>eda.duckdb</code>. Input: <code>../../full_history_2026-12-30/cbb.duckdb</code> and its Parquet trade partitions. The source databases are opened read-only. PNG/SVG figures, CSV summaries, <code>game_timing.parquet</code>, matching exceptions, snapshot hashes and exact aggregation checks are saved beside this report.</p>
      <p><a href="family_coverage.csv">Family coverage</a> · <a href="monthly_volume.csv">Monthly volume</a> · <a href="phase_volume.csv">Phase volume</a> · <a href="paired_price_moves.csv">Paired prices</a> · <a href="summary.json">Summary JSON</a></p>
      <p class="muted">Sources: public Kalshi Trade API and the existing SportsDataverse/hoopR ESPN archive (CC BY 4.0). <a href="https://docs.kalshi.com/getting_started/historical_data">Kalshi historical-data documentation</a> · <a href="https://github.com/sportsdataverse/hoopR-mbb-data">SportsDataverse source</a>. No golf data, environments or collectors are used.</p>'''
    (OUT/'report.html').write_text('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CBB market EDA</title><style>'+style+'</style><main>'+body+'</main></html>')
    report_md=f'''# College basketball market EDA

Trade snapshot: {cutoff}. [Open the illustrated report]({OUT/'report.html'}).

- **Coverage:** {total_markets:,} contracts across 136 selected series; {total_trades:,} executions. Game-winner listings start {timings['first_game_date']}. This is not complete coverage of all NCAA seasons.
- **Volume:** {total_volume:,.2f} contracts traded; game winners account for {game_share:.1f}%. Volume is not dollars wagered.
- **Timing:** {timing['matched']:,}/{timing['events']:,} winner events matched to ESPN; {timing['timing_valid']:,} passed timing checks. {winner['classified_pct']:.1f}% of game-winner volume has accepted timing.
- **During games:** {winner['in_game_pct_classified']:.1f}% of classified game-winner volume, including halftime; {winner['pregame_pct_classified']:.1f}% pregame and {winner['postgame_pct_classified']:.1f}% postgame.
- **Prices:** in {price['games']:,} paired games, median absolute change is {price['pre_median']:.0f}¢ over the final pregame hour versus {price['live_median']:.0f}¢ over the first hour after the recorded start. The 90th percentiles are {price['pre_p90']:.0f}¢ and {price['live_p90']:.0f}¢. Fresh trade requirements make this a liquidity-selected cohort.

All source trades/quantities reconcile per market and across daily and phase aggregates. Timing uses ESPN feed wall-clock proxies with explicit exclusions and ±2-minute sensitivity scenarios. Three finalized-market catalog-volume discrepancies remain source flags. The completed schedule/PBP snapshot ends December 27, 2026.

See [methods and reproduction](README.md), [notebook](eda.ipynb), and the report's exact tables and downloadable figures. Source data remains unchanged.
'''
    (HERE/'findings.md').write_text(report_md)
    # Executed compact notebook: query the cached aggregates and show the figures.
    cells=[{'cell_type':'markdown','metadata':{},'source':['# College basketball market EDA\n','See findings.md and the standalone HTML report for methods and coverage limitations.\n']}]
    code=f'''from pathlib import Path
import duckdb, json
root = next(p for p in [Path.cwd(), *Path.cwd().parents] if (p / "college_basketball/kalshi/series.json").exists())
out = root / "college_basketball/data/kalshi/analysis/eda_v1"
db = duckdb.connect(str(out / "eda.duckdb"), read_only=True)
def query(sql):
    cur = db.execute(sql)
    names = [c[0] for c in cur.description]
    print(json.dumps([dict(zip(names,r)) for r in cur.fetchall()],indent=2,default=str))
'''
    cells.append({'cell_type':'code','metadata':{},'execution_count':1,'source':code.splitlines(True),'outputs':[]})
    for i,(name,sql) in enumerate([
        ('market_coverage','SELECT * FROM family_coverage ORDER BY contracts DESC'),
        ('game_schedule_coverage','SELECT * FROM coverage_monthly ORDER BY month'),
        ('trading_calendar','SELECT month,SUM(contracts) contracts FROM monthly_volume GROUP BY month ORDER BY month'),
        ('game_phase_volume','SELECT market_family,phase,units/100.0 contracts FROM phase_volume ORDER BY 1,2'),
        ('price_movement','SELECT COUNT(*) games,median(pre_abs_move_pp) pregame_median_cents,median(live_abs_move_pp) in_game_median_cents FROM paired_price_moves'),
        ('example_price_paths',None)],2):
        src=(f'query({sql!r})\n' if sql else '')+f'from IPython.display import Image, display\ndisplay(Image(filename=str(out / "{name}.png")))\n'
        outputs=[]
        if sql:outputs.append({'output_type':'stream','name':'stdout','text':[json.dumps(rows(c,sql),indent=2,default=str)+'\n']})
        outputs.append({'output_type':'display_data','metadata':{},'data':{'image/png':base64.b64encode((OUT/(name+'.png')).read_bytes()).decode(),'text/plain':['<EDA figure>']}})
        cells.append({'cell_type':'code','metadata':{},'execution_count':i,'source':src.splitlines(True),'outputs':outputs})
    cells.append({'cell_type':'code','metadata':{},'execution_count':8,'source':['db.close()\n'],'outputs':[]})
    (HERE/'eda.ipynb').write_text(json.dumps({'cells':cells,'metadata':{'kernelspec':{'display_name':'Python 3','language':'python','name':'python3'}},'nbformat':4,'nbformat_minor':4},indent=1))
    c.close()
    print(json.dumps({'report':str(OUT/'report.html'),'phase_summary':phase_summary,'price_moves':price,'concentration':concentration},indent=2,default=str))


if __name__=='__main__':main()
