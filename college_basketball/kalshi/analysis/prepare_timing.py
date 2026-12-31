"""Match Kalshi winner events to ESPN schedules and audit PBP wall-clock boundaries."""
import json
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import duckdb

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / 'data/kalshi/full_history_2026-12-30'
OUT = ROOT / 'data/kalshi/analysis/eda_v1'


def rows(c, sql, params=None):
    cur = c.execute(sql, params or [])
    names = [x[0] for x in cur.description]
    return [dict(zip(names,r)) for r in cur.fetchall()]


def norm(s):
    s = unicodedata.normalize('NFKD',s or '').encode('ascii','ignore').decode().lower().strip()
    s = re.sub(r'^st\.?\s+', 'saint ', s)
    s = re.sub(r'\bst\.?$', 'state', s)
    key=re.sub(r'[^a-z0-9]', '', s)
    return {'universityatalbany':'ualbany','uscupstate':'southcarolinaupstate'}.get(key,key)


def event_date(ticker):
    return datetime.strptime(ticker.split('-')[1][:7],'%y%b%d').date()


def aliases(s, side):
    return {norm(s.get(side+'_'+k)) for k in ['location','name','abbreviation','display_name','short_display_name']} - {''}


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    c=duckdb.connect(str(OUT/'eda.duckdb'))
    c.execute("SET threads=4; SET memory_limit='2GB'; SET TimeZone='UTC'")
    c.execute(f"ATTACH '{RUN/'cbb.duckdb'}' AS kalshi (READ_ONLY)")
    c.execute(f"ATTACH '{ROOT/'data/bulk/basketball.duckdb'}' AS bulk (READ_ONLY)")
    c.execute("CREATE OR REPLACE TABLE schedule AS SELECT * FROM bulk.espn_schedule WHERE season>=2025")
    schedule=rows(c,'SELECT * FROM schedule')
    by_date=defaultdict(list)
    for s in schedule:
        dt=datetime.fromisoformat(s['date'].replace('Z','+00:00'))
        s['_et_date']=dt.astimezone(ZoneInfo('America/New_York')).date()
        s['_utc_date']=dt.date()
        s['_home']=aliases(s,'home');s['_away']=aliases(s,'away')
        by_date[s['_et_date']].append(s)
    events=rows(c,"""SELECT e.event_ticker,e.title,e.sub_title,
        list(struct_pack(ticker:=m.ticker,name:=m.yes_sub_title,result:=m.result,status:=m.status,
             team_uuid:=json_extract_string(m.payload_json,'$.custom_strike.basketball_team'),
             close_time:=m.close_time)) markets
        FROM kalshi.events e JOIN kalshi.markets m USING(event_ticker)
        WHERE e.series_ticker='KXNCAAMBGAME' GROUP BY 1,2,3 ORDER BY 1""")
    uuid_links=defaultdict(set);uuid_support=Counter();matched={};ambiguous=[]
    def candidates(e, use_uuid=False, adjacent=False):
        if len(e['markets'])!=2:return []
        date=event_date(e['event_ticker']); found=[]
        pool = by_date[date] if not adjacent else by_date[date-timedelta(days=1)]+by_date[date+timedelta(days=1)]
        for s in pool:
            if adjacent:
                scheduled=datetime.fromisoformat(s['date'].replace('Z','+00:00'))
                closes=[datetime.fromisoformat(m['close_time'].replace('Z','+00:00')) for m in e['markets'] if m['close_time']]
                if len(closes)!=2 or not all(60<=(t-scheduled).total_seconds()/60<=360 for t in closes):continue
            maps=[]
            for m in e['markets']:
                names={norm(m['name']),norm(m['ticker'].rsplit('-',1)[-1])}
                sides=[side for side in ['home','away'] if names & s['_'+side]]
                if use_uuid:
                    ids=uuid_links.get(m['team_uuid'],set())
                    if len(ids)==1 and uuid_support[m['team_uuid']]>=2:
                        sides=[side for side in ['home','away'] if s[side+'_id'] in ids]
                maps.append(sides)
            if all(len(x)==1 for x in maps) and maps[0]!=maps[1]:
                found.append((s,{m['ticker']:side[0] for m,side in zip(e['markets'],maps)}))
        return found
    for e in events:
        found=candidates(e)
        if len(found)==1:
            s,mapping=found[0];matched[e['event_ticker']]=(s,mapping,'exact_team_aliases_and_et_date')
            for m in e['markets']:
                if m['team_uuid']:
                    uuid_links[m['team_uuid']].add(s[mapping[m['ticker']]+'_id'])
                    uuid_support[m['team_uuid']]+=1
        elif len(found)>1:ambiguous.append(e['event_ticker'])
    for e in events:
        if e['event_ticker'] not in matched:
            found=candidates(e,True)
            if len(found)==1:matched[e['event_ticker']]=(*found[0],'corroborated_team_uuid_and_et_date')
    for e in events:
        if e['event_ticker'] not in matched:
            found=candidates(e,True,True)
            if len(found)==1:matched[e['event_ticker']]=(*found[0],'adjacent_date_pair_and_close_confirmed')
    # No fuzzy name matching or contract-close time used as the game boundary.
    c.execute("""CREATE OR REPLACE TABLE pbp_timing AS
      WITH p AS (
        SELECT game_id,season,game_play_number,period_number,clock_display_value,type_text,text,
          home_score,away_score,try_cast(wallclock AS TIMESTAMPTZ) ts,
          lag(try_cast(wallclock AS TIMESTAMPTZ)) OVER(PARTITION BY game_id ORDER BY game_play_number) previous_ts
        FROM bulk.espn_pbp WHERE season>=2025
      ) SELECT game_id,COUNT(*) pbp_rows,COUNT(ts) wallclock_rows,
        COUNT(*) FILTER(WHERE ts < previous_ts-INTERVAL '2 minutes') major_backsteps,
        MIN(ts) FILTER(WHERE lower(text)='start game' AND period_number=1 AND clock_display_value='20:00') start_ts,
        MAX(ts) FILTER(WHERE lower(text)='start game' AND period_number=1 AND clock_display_value='20:00') last_start_marker,
        MIN(ts) FILTER(WHERE type_text='End Game') end_ts,
        MAX(ts) FILTER(WHERE type_text='End Game') last_end_marker,
        MIN(ts) FILTER(WHERE type_text='End Period' AND period_number=1 AND clock_display_value='0:00') half1_end_ts,
        MIN(ts) FILTER(WHERE period_number=2) half2_start_ts,
        MAX(period_number) max_period,
        arg_max(home_score,game_play_number) pbp_home_final,
        arg_max(away_score,game_play_number) pbp_away_final
      FROM p GROUP BY game_id""")
    pbp={r['game_id']:r for r in rows(c,'SELECT * FROM pbp_timing')}
    output=[];unmatched=[]
    for e in events:
        row={'event_ticker':e['event_ticker'],'game_key':e['event_ticker'].split('-',1)[1],
             'event_title':e['title'],'kalshi_game_date':str(event_date(e['event_ticker'])),
             'matched':False,'timing_valid':False,'halftime_valid':False,'match_method':None,
             'timing_issues':[]}
        if e['event_ticker'] not in matched:
            row['timing_issues']=['unmatched_schedule'];unmatched.append(e)
        else:
            s,mapping,method=matched[e['event_ticker']]
            row.update(matched=True,game_id=str(s['game_id']),season=s['season'],match_method=method,
                       scheduled_start=s['date'],completed=s['status_type_completed'],
                       home_team=s['home_display_name'],away_team=s['away_display_name'],
                       home_score=s['home_score'],away_score=s['away_score'],
                       home_id=s['home_id'],away_id=s['away_id'],
                       home_market=next(k for k,v in mapping.items() if v=='home'),
                       away_market=next(k for k,v in mapping.items() if v=='away'))
            p=pbp.get(s['game_id'])
            issues=[]
            if not s['status_type_completed']:issues.append('schedule_not_completed')
            outcomes_valid=all(m['status']=='finalized' and m['result'] in ['yes','no'] and
                ((m['result']=='yes') == (s[mapping[m['ticker']]+'_score'] > s[('away' if mapping[m['ticker']]=='home' else 'home')+'_score']))
                for m in e['markets'])
            if not outcomes_valid:issues.append('unsettled_or_outcome_disagrees')
            if not p:issues.append('no_pbp')
            else:
                row.update({k:v for k,v in p.items() if k!='game_id'})
                start,end=p['start_ts'],p['end_ts']
                if not start or not end:issues.append('missing_explicit_start_or_end_marker')
                else:
                    duration=(end-start).total_seconds()/60
                    delay=(start-datetime.fromisoformat(s['date'].replace('Z','+00:00'))).total_seconds()/60
                    row.update(duration_minutes=duration,start_delay_minutes=delay)
                    if not 40<=duration<=300:issues.append('implausible_wallclock_duration')
                    if not -15<=delay<=120:issues.append('start_far_from_schedule')
                    if (p['last_start_marker']-start).total_seconds()>120 or (p['last_end_marker']-end).total_seconds()>120:
                        issues.append('conflicting_boundary_markers')
                    if p['half1_end_ts'] and p['half2_start_ts']:
                        h1,h2=p['half1_end_ts'],p['half2_start_ts']
                        row['halftime_valid']=(start<h1<h2<end and 5<=(h2-h1).total_seconds()/60<=40)
                if p['major_backsteps']>max(2,p['pbp_rows']*.01):issues.append('nonmonotone_wallclock')
                if p['pbp_home_final']!=s['home_score'] or p['pbp_away_final']!=s['away_score']:issues.append('pbp_final_score_mismatch')
            row['timing_issues']=issues;row['timing_valid']=not issues
        output.append(row)
    path=OUT/'game_timing.jsonl'
    path.write_text(''.join(json.dumps(r,default=str)+'\n' for r in output))
    c.execute("CREATE OR REPLACE TABLE game_timing AS SELECT * FROM read_json_auto(?,sample_size=-1)",[str(path)])
    c.execute("COPY game_timing TO ? (FORMAT PARQUET,COMPRESSION ZSTD)",[str(OUT/'game_timing.parquet')])
    (OUT/'unmatched_events.json').write_text(json.dumps(unmatched,indent=2))
    (OUT/'team_uuid_crosswalk.json').write_text(json.dumps({k:{'espn_ids':sorted(v),'support':uuid_support[k]}
        for k,v in uuid_links.items()},indent=2))
    issues=Counter(x for r in output for x in r['timing_issues'])
    summary={'events':len(events),'matched':len(matched),'timing_valid':sum(r['timing_valid'] for r in output),
             'halftime_valid':sum(r['timing_valid'] and r['halftime_valid'] for r in output),
             'issues':dict(issues),'conflicting_team_uuids':sum(len(x)>1 for x in uuid_links.values())}
    (OUT/'timing_summary.json').write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary,indent=2));print('unmatched sample',[(e['event_ticker'],e['title']) for e in unmatched[:30]])
    c.close()


if __name__=='__main__':main()
