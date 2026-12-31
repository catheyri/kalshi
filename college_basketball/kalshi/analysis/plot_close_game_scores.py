"""Overlay same-team prices and score differences for five previously sampled games."""
import csv
import hashlib
import json
import math
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import duckdb
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import numpy as np

from .prepare_timing import ROOT, OUT as BASE, rows


def main():
    sample = BASE.parent/'in_game_v1/random_close_games_20261230'
    out = sample/'score_overlays'
    out.mkdir(exist_ok=True)
    selection = json.loads((sample/'selected_games.json').read_text())
    games = selection['games'][:5]
    c = duckdb.connect(str(ROOT/'data/bulk/basketball.duckdb'), read_only=True)
    c.execute("SET TimeZone='UTC'")
    prices = rows(c, 'SELECT * FROM read_csv_auto(?) ORDER BY game_id,relative_minute', [str(sample/'price_paths.csv')])
    score_rows, audits = [], []
    for g in games:
        start,end = (datetime.fromisoformat(g[k]) for k in ['start_ts','end_ts'])
        pbp = rows(c, '''SELECT game_play_number,try_cast(wallclock AS TIMESTAMPTZ) ts,
          home_score,away_score,type_text FROM espn_pbp WHERE game_id=? ORDER BY game_play_number''', [int(g['game_id'])])
        updates = [r for i,r in enumerate(pbp) if i==0 or
                   (r['home_score'],r['away_score']) != (pbp[i-1]['home_score'],pbp[i-1]['away_score'])]
        winner_home = g['winner']==g['home_team']
        assert (g['home_score']>g['away_score'])==winner_home
        last_ts=start;adjustments=[];game_scores=[]
        for r in updates:
            assert r['ts'] is not None and r['home_score'] is not None and r['away_score'] is not None
            assert start<=r['ts']<=end, (g['game_id'],'score change outside game window')
            # Preserve play order: hold a backward feed timestamp at the preceding
            # score update rather than drawing a later score before an earlier one.
            effective_ts=max(last_ts,r['ts'])
            if effective_ts!=r['ts']:
                adjustments.append({'play':r['game_play_number'],'raw_ts':str(r['ts']),
                  'plot_ts':str(effective_ts),'seconds':(effective_ts-r['ts']).total_seconds()})
            last_ts=effective_ts
            a,b=(r['home_score'],r['away_score']) if winner_home else (r['away_score'],r['home_score'])
            game_scores.append({'game_id':g['game_id'],'team_a':g['winner'],'team_b':g['loser'],
              'game_play_number':r['game_play_number'],'raw_ts':str(r['ts']),'plot_ts':str(effective_ts),
              'elapsed_minutes':(effective_ts-start).total_seconds()/60,
              'team_a_score':a,'team_b_score':b,'score_difference':a-b,'endpoint_extension':False})
        assert (game_scores[-1]['team_a_score'],game_scores[-1]['team_b_score'])==(g['winner_score'],g['loser_score'])
        assert game_scores[0]['score_difference']==0
        # Carry the last observed score to the documented end; no price filling.
        game_scores.append({**game_scores[-1],'elapsed_minutes':(end-start).total_seconds()/60,
                            'plot_ts':str(end),'endpoint_extension':True})
        score_rows.extend(game_scores)
        audits.append({'game_id':g['game_id'],'team_a':g['winner'],'team_b':g['loser'],
          'score_changes':len(updates)-1,'final_score_verified':True,'timestamp_adjustments':adjustments})
    c.close()
    margin_limit=5*math.ceil(max(abs(r['score_difference']) for r in score_rows)/5)
    max_minutes=max((datetime.fromisoformat(g['end_ts'])-datetime.fromisoformat(g['start_ts'])).total_seconds()/60 for g in games)
    fig,axs=plt.subplots(5,1,figsize=(14,16),sharex=True)
    fig.subplots_adjust(left=.085,right=.91,bottom=.085,top=.87,hspace=.48)
    for ax,g in zip(axs,games):
        start=datetime.fromisoformat(g['start_ts'])
        bars=[r for r in prices if str(r['game_id'])==g['game_id']]
        xs,ys=[],[]
        for i,b in enumerate(bars):
            if i and b['relative_minute']-bars[i-1]['relative_minute']>5:
                xs.append(np.nan);ys.append(np.nan)
            xs.append(b['elapsed_minutes']);ys.append(b['yes_price_cents'])
        ax.plot(xs,ys,color=g['color'],linewidth=2.2,zorder=4)
        ax.plot(xs[-1],ys[-1],marker='o',markersize=4,color=g['color'],zorder=5)
        ax.set_ylim(0,100);ax.set_yticks([0,25,50,75,100])
        ax.set_ylabel('YES price (¢)',color=g['color'],fontsize=11)
        ax.tick_params(axis='y',labelcolor=g['color']);ax.tick_params(axis='x',labelbottom=True)
        ax.set_xlim(0,math.ceil(max_minutes/10)*10)
        ax.grid(axis='x',alpha=.15)
        halftime=[(datetime.fromisoformat(g[k])-start).total_seconds()/60 for k in ['half1_end_ts','half2_start_ts']]
        ax.axvspan(*halftime,color='#FFF0D8',zorder=0)
        score_ax=ax.twinx()
        ss=[r for r in score_rows if r['game_id']==g['game_id']]
        score_ax.step([r['elapsed_minutes'] for r in ss],[r['score_difference'] for r in ss],
          where='post',color='#263445',linestyle='--',linewidth=1.45,alpha=.9,zorder=3)
        score_ax.axhline(0,color='#9AA6B2',linewidth=.8,alpha=.7)
        score_ax.set_ylim(-margin_limit,margin_limit);score_ax.set_yticks(np.arange(-margin_limit,margin_limit+1,5))
        score_ax.set_ylabel('A − B score (pts)',color='#263445',fontsize=11)
        score_ax.text(ss[-1]['elapsed_minutes']+1,ss[-1]['score_difference'],f"+{g['final_margin']}",
          fontsize=10,color='#263445',va='bottom')
        for a in [ax,score_ax]:a.spines['top'].set_visible(False)
        day=start.astimezone(ZoneInfo('America/New_York')).strftime('%b %d, %Y')
        ax.set_title(f"A: {g['winner']}   vs   B: {g['loser']}\n{day}  ·  Final: {g['winner_score']}–{g['loser_score']}",
          fontsize=12,loc='left',pad=10,color='#172B4D')
    axs[-1].set_xlabel('Elapsed wall-clock minutes from recorded game start',fontsize=12,labelpad=9)
    fig.suptitle('Same team, two views: YES price and score differential',x=.085,y=.975,ha='left',fontsize=21,color='#172B4D')
    fig.text(.085,.947,'First five games from the prior random sample · final margin 1–5 · no overtime · Team A is the eventual winner',fontsize=11,color='#64748B')
    fig.legend(handles=[Line2D([0],[0],color='#2457C5',linewidth=2.2,label='Team A YES price — left axis (original game colors)'),
      Line2D([0],[0],color='#263445',linestyle='--',linewidth=1.5,label='Team A score − Team B score — right axis'),
      Patch(facecolor='#FFF0D8',label='Halftime proxy')],loc='upper left',bbox_to_anchor=(.078,.937),ncol=3,frameon=False,fontsize=10)
    adjusted=sum(len(a['timestamp_adjustments']) for a in audits)
    max_shift=max([x['seconds'] for a in audits for x in a['timestamp_adjustments']]+[0])
    fig.text(.085,.036,'Prices: one-minute volume-weighted trades. Scores: step changes at ESPN feed timestamps. Both axes use the same team.',fontsize=10,color='#64748B')
    fig.text(.085,.018,f'Feed timing is approximate; {adjusted} backward score timestamp held to the preceding update (+{max_shift:.0f}s). No settlement-price filling.',fontsize=10,color='#64748B')
    for suffix in ['png','svg']:
        fig.savefig(out/('price_and_score.'+suffix),dpi=170,bbox_inches='tight',facecolor='white')
    plt.close(fig)
    with (out/'score_paths.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(score_rows[0]));writer.writeheader();writer.writerows(score_rows)
    with (out/'price_paths.csv').open('w',newline='') as f:
        selected=[r for r in prices if str(r['game_id']) in {g['game_id'] for g in games}]
        writer=csv.DictWriter(f,fieldnames=list(selected[0]));writer.writeheader();writer.writerows(selected)
    result={'selection':'First five in chronological order from the existing random sample; no resampling',
      'sample_metadata_sha256':hashlib.sha256((sample/'selected_games.json').read_bytes()).hexdigest(),
      'bulk_manifest_sha256':hashlib.sha256((ROOT/'data/bulk/manifest.json').read_bytes()).hexdigest(),
      'code_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
      'score_time_method':'Play order; cumulative maximum of score-update feed timestamps; step-post; last score carried to game end',
      'shared_score_axis':[-margin_limit,margin_limit],'games':audits}
    (out/'validation.json').write_text(json.dumps(result,indent=2))
    print(json.dumps({'chart':str(out/'price_and_score.png'),'games':audits},indent=2))


if __name__=='__main__':
    main()
