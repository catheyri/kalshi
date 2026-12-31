"""Pregame calendar and lagged player-box proxies; never realized game lineups."""
from collections import defaultdict
from datetime import datetime,timezone,date
import json
import math
from pathlib import Path

import duckdb

from build_game_dataset import ROOT,sha,rows,write_json
from pace import OBSERVATION_LAG_DAYS


def utc_day(value):
    t=datetime.fromisoformat(str(value).replace('Z','+00:00'))
    if t.tzinfo is None:raise ValueError('Explicit schedule timezone required')
    return (t.astimezone(timezone.utc).date()-date(1970,1,1)).days


def rotation_shift(history):
    """Total variation of last-three minute shares versus earlier season shares."""
    if len(history)<6 or any(x is None for x in history[-3:]):return None
    older=[x for x in history[:-3] if x is not None]
    if len(older)<3:return None
    def average(items):
        counts=defaultdict(float)
        for item in items:
            for k,v in item.items():counts[k]+=v/len(items)
        return counts
    recent=average(history[-3:]);old=average(older)
    return .5*sum(abs(recent.get(k,0)-old.get(k,0)) for k in recent.keys()|old.keys())


def validated_shares(players,game_minutes):
    ids=[p['athlete_id'] for p in players]
    if None in ids or len(ids)!=len(set(ids)):
        return None,'ambiguous_player_identity'
    # This source explicitly marks DNP rows and leaves their minutes null.
    minutes=[0. if p['did_not_play'] and p['minutes'] is None else p['minutes'] for p in players]
    if any(m is None or not math.isfinite(m) or m<0 or m>game_minutes+1
           or (p['did_not_play'] and m!=0) for p,m in zip(players,minutes)):
        return None,'invalid_minutes'
    total=sum(minutes)
    if abs(total-5*game_minutes)>len(players)+2 or total<=0:
        return None,'team_minute_sum_mismatch'
    return {str(p['athlete_id']):m/total for p,m in zip(players,minutes) if m>0},None


def load_player_shares(schedule):
    mp=ROOT/'lineups/player_box_manifest.json'
    manifest=json.loads(mp.read_text())
    for f in manifest['files']:
        if sha(ROOT/f['path'])!=f['sha256']:raise ValueError('Player input hash mismatch')
    c=duckdb.connect()
    c.read_parquet([str(ROOT/f['path']) for f in manifest['files']],union_by_name=True).create_view('p')
    records=rows(c,'''SELECT cast(game_id AS VARCHAR) game_id,team_id,athlete_id,minutes,did_not_play FROM p''')
    c.close()
    grouped=defaultdict(list)
    for p in records:grouped[(p['game_id'],p['team_id'])].append(p)
    lookup={g['game_id']:g for g in schedule};shares={};reasons=defaultdict(int)
    for key,players in grouped.items():
        game=lookup.get(key[0])
        if game is None:continue
        value,reason=validated_shares(players,40+5*max(0,int(game['status_period'])-2))
        if reason:
            reasons[reason]+=1;continue
        shares[key]=value
    return shares,{'manifest_sha256':sha(mp),'files':manifest['files'],'valid_team_games':len(shares),
                   'excluded_reasons':dict(reasons),'meaning':'Player-box share proxy only; not validated possession-aligned or live lineups.'}


def make_features(labels,shares):
    labels=sorted(labels,key=lambda g:(g['season'],utc_day(g['date']),g['game_id']))
    grouped=defaultdict(list)
    for g in labels:grouped[(g['season'],utc_day(g['date']))].append(g)
    history=defaultdict(list);margins=defaultdict(list);out=[];available=0
    days=sorted(grouped.items())
    for (season,day),today in days:
        while available<len(days) and days[available][0][1]<=day-OBSERVATION_LAG_DAYS:
            for g in days[available][1]:
                for side,other in [('home','away'),('away','home')]:
                    team=g[side+'_id'];key=(g['season'],team)
                    margins[key].append(g[side+'_score']-g[other+'_score'])
                    history[key].append(shares.get((g['game_id'],team)))
            available+=1
        for g in today:
            a,b=g['home_id'],g['away_id']
            # Conference-identified population; missing membership stays explicit.
            scope=g['home_conference_id'] is not None and g['away_conference_id'] is not None
            ka,kb=(season,a),(season,b)
            r=[rotation_shift(history[k]) for k in [ka,kb]]
            strengths=[sum(margins[k])/(len(margins[k])+5) for k in [ka,kb]]
            nov1=(date(season-1,11,1)-date(1970,1,1)).days
            out.append({**g,'day':day,'in_scope':scope,'target':g['regulation_pace'],
                        'conference':float(bool(g['conference_competition'])),
                        'season_progress':min(1.5,max(0,(day-nov1)/120)),
                        'neutral':float(bool(g['neutral_site'])),
                        'strength_mismatch':abs(strengths[0]-strengths[1])/10,
                        'rotation_change':sum(x for x in r if x is not None)/2,
                        'rotation_missing':sum(x is None for x in r)/2,
                        'home_rotation_change':r[0],'away_rotation_change':r[1],
                        'home_prior_games':len(margins[ka]),'away_prior_games':len(margins[kb])})
    return out


def build(data_dir):
    labels=json.loads((data_dir/'game_labels.json').read_text())
    shares,audit=load_player_shares(labels)
    features=make_features(labels,shares)
    write_json(data_dir/'features.json',features)
    write_json(data_dir/'player_feature_audit.json',audit)
    return features
