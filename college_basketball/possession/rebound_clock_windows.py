"""Positive local rebound evidence for narrowly bounded clock corrections."""
from copy import deepcopy

LIVE = {'fg', 'ft_trip', 'and_one', 'and_one_violation', 'to', 'oreb', 'dreb',
        'held', 'jump_win', 'own_basket', 'retained_ft'}
ADMINISTRATION = {'foul', 'technical_ft', 'deadball_ft', 'retained_ft', 'deadball'}


def _repair_ft_fastbreak_dreb_windows(actions, repair):
    """A complete missed FT award can identify a delayed fastbreak rebound.

    The earlier award stays fixed. Only the ensuing FG and the named DREB
    entered after it share a clock window; every order remains in the graph.
    """
    windows=[]
    for shot in actions:
        text=shot['text'].lower()
        if shot['kind']!='fg' or 'fastbreak' not in text or '2ndchance' in text:
            continue
        earlier=[a for a in actions if a['period']==shot['period']
                 and a['kind'] in LIVE and a['time']<shot['time']]
        latest=max((a['time'] for a in earlier),default=None)
        previous=[a for a in earlier if a['time']==latest]
        if (len(previous)!=1 or previous[0]['kind']!='ft_trip'
                or previous[0]['result']!='missed' or previous[0]['team']==shot['team']
                or not 0<shot['time']-previous[0]['time']<=30):
            continue
        trip=previous[0];attempts=trip.get('attempts');fts=trip['events']
        if (attempts not in [1,2,3] or len(fts)!=attempts
                or sorted(e.get('attempt') or 0 for e in fts)!=list(range(1,attempts+1))
                or any(e['kind']!='ft' or e['time']!=trip['time']
                       or e['player']!=trip['player'] or e.get('attempts')!=attempts for e in fts)
                or max(e['id'] for e in fts)>=shot['id']):
            continue
        awards=[]
        for foul in actions:
            if (foul['kind']!='foul' or foul.get('special')
                    or (foul['period'],foul['time'])!=(trip['period'],trip['time'])
                    or foul['team']!=shot['team'] or foul.get('award')!=attempts):
                continue
            drawn=[e for e in foul.get('exact_clock_drawn_events',[])
                   if e['type']=='Draw Foul' and e['team']==trip['team']
                   and (e['period'],e['time'],e['player'])==(trip['period'],trip['time'],trip['player'])]
            if len(drawn)==1:
                awards.append((foul,drawn[0]))
        if len(awards)!=1:
            continue
        foul,drawn=awards[0]
        rebounds=[a for a in actions if a['period']==shot['period'] and a['kind']=='dreb'
                  and a['team']==shot['team'] and 0<a['time']-shot['time']<=10]
        if len(rebounds)!=1:
            continue
        rebound=rebounds[0]
        if (rebound['id']<=shot['id']
                or (rebound.get('player') or '').strip().casefold() in ['', 'team', 'coach']
                or 'team;' in rebound['text'].casefold()):
            continue
        allowed=[trip,foul,shot,rebound]
        if any(a not in allowed and a['period']==shot['period']
               and trip['time']<=a['time']<=rebound['time']
               and a['kind'] in LIVE|ADMINISTRATION|{'statistical_to'} for a in actions):
            continue
        windows.append((shot['period'],shot['time'],rebound['time'],
                        fts+foul['events']+[drawn]+shot['events']+rebound['events']))
    result=deepcopy(actions)
    for period,low,high,evidence in windows:
        for action in result:
            if action['period']==period and low<=action['time']<=high:
                action['time']=high
        unique={e['id']:e for e in evidence}
        repair('missed_ft_fastbreak_delayed_named_dreb',[unique[i] for i in sorted(unique)],
               'A unique complete ordinary numbered FT award ends missed, with an exact-clock foul and Draw Foul naming its shooter. The opponent next records an explicit fastbreak FG within30s, then its sole named DREB within10s afterward. No second-chance annotation or other live, foul, deadball, technical or statistical-turnover phase intervenes. Keep the FT/foul clock fixed; align only the FG-to-DREB window and enumerate every order. Preserve all raw clocks, events and statistics; invariant full-game counts and external score/stat checks remain required.')
    return result,bool(windows)


def _opposing_miss_intervals(actions, tolerance):
    """Two opposing misses and two named DREBs supply both control roles."""
    intervals=[]
    for shot in actions:
        if shot['kind']!='fg' or shot['result']!='missed':continue
        earlier=[a for a in actions if a['period']==shot['period'] and a['kind'] in LIVE
                 and a['time']<shot['time']]
        latest=max((a['time'] for a in earlier),default=None)
        previous=[a for a in earlier if a['time']==latest]
        if (len(previous)!=1 or previous[0]['kind']!='fg' or previous[0]['result']!='missed'
                or previous[0]['team']==shot['team']):continue
        rebounds=[a for a in actions if a['period']==shot['period'] and a['kind']=='dreb'
                  and 0<a['time']-shot['time']<=tolerance]
        if len(rebounds)!=2 or {a['team'] for a in rebounds}!={shot['team'],previous[0]['team']}:continue
        if any(a['id']<=shot['id'] or (a.get('player') or '').strip().casefold() in ['', 'team', 'coach']
               or 'team;' in a['text'].casefold() for a in rebounds):continue
        high=max(a['time'] for a in rebounds)
        if any(a not in [shot]+rebounds and a['period']==shot['period'] and
               shot['time']<=a['time']<=high and a['kind'] in LIVE for a in actions):continue
        if any(a['period']==shot['period'] and previous[0]['time']<=a['time']<=high
               and a['kind'] in ADMINISTRATION for a in actions):continue
        intervals.append((shot['period'],shot['time'],high,'opposing_misses_delayed_defensive_rebounds'))
    return intervals


def repair_delayed_rebound_windows(actions, repair, tolerance=5):
    """Preserve all permutations of a supported pair or shot-clock sequence.

    Called only after strict chronology fails. Strong local windows are applied
    before generic windows: a broad, rejected merged window must not discard an
    independently supported smaller repair. Raw event clocks remain unchanged.
    """
    actions,positive_changed = _repair_ft_fastbreak_dreb_windows(actions, repair)
    intervals = _opposing_miss_intervals(actions, tolerance)
    for shot in actions:
        if shot['kind'] != 'fg' or shot['result'] != 'missed' or '2ndchance' not in shot['text'].lower():
            continue
        earlier = [a for a in actions if a['period'] == shot['period'] and a['kind'] in LIVE
                   and 0 < shot['time'] - a['time'] <= tolerance]
        latest = max((a['time'] for a in earlier), default=None)
        previous = [a for a in earlier if a['time'] == latest]
        if (len(previous) != 1 or previous[0]['kind'] != 'fg'
                or previous[0]['result'] != 'missed' or previous[0]['team'] != shot['team']):
            continue
        rebounds = [a for a in actions if a['period'] == shot['period'] and a['kind'] in ['oreb', 'dreb']
                    and 0 < a['time'] - shot['time'] <= tolerance]
        if len(rebounds) != 2 or not any(a['kind'] == 'oreb' for a in rebounds):
            continue
        if any((a['team'] == shot['team']) != (a['kind'] == 'oreb') for a in rebounds):
            continue
        high = max(a['time'] for a in rebounds)
        others = [a for a in actions if a is not shot and a not in rebounds and a['period'] == shot['period']
                  and shot['time'] <= a['time'] <= high and a['kind'] in LIVE]
        if (len(others) > 1 or any(a['kind'] != 'to' or 'shotclock' not in a['text'].lower()
                or a['team'] != shot['team'] or a['time'] != high for a in others)):
            continue
        if any(a['period'] == shot['period'] and previous[0]['time'] <= a['time'] <= high
               and a['kind'] in ADMINISTRATION for a in actions):
            continue
        intervals.append((shot['period'], shot['time'], high, 'delayed_rebound_pair_clock_window'))

    for turnover in actions:
        if turnover['kind'] != 'to' or 'shotclock' not in turnover['text'].lower():
            continue
        previous = [a for a in actions if a['period'] == turnover['period'] and a['kind'] in LIVE
                    and 0 < turnover['time'] - a['time'] <= tolerance]
        if (len(previous) != 1 or previous[0]['kind'] != 'fg'
                or previous[0]['result'] != 'missed' or previous[0]['team'] != turnover['team']):
            continue
        rebounds = [a for a in actions if a['period'] == turnover['period'] and a['kind'] == 'oreb'
                    and a['team'] == turnover['team'] and 0 < a['time'] - turnover['time'] <= 2 * tolerance]
        if len(rebounds) != 1:
            continue
        high = rebounds[0]['time']
        if any(a not in [turnover, rebounds[0]] and a['period'] == turnover['period']
               and turnover['time'] <= a['time'] <= high and a['kind'] in LIVE | ADMINISTRATION for a in actions):
            continue
        intervals.append((turnover['period'], turnover['time'], high, 'late_rebound_before_shotclock_turnover'))

    merged = []
    for period, low, high, code in sorted(intervals):
        if merged and merged[-1][0] == period and low <= merged[-1][2]:
            merged[-1][2] = max(high, merged[-1][2])
            merged[-1][3].add(code)
        else:
            merged.append([period, low, high, {code}])
    result, changed = deepcopy(actions), positive_changed
    for period, low, high, codes in merged:
        members = [a for a in result if a['period'] == period and low <= a['time'] <= high]
        if high - low > 2 * tolerance or len(members) > 12:
            continue
        for a in members:
            a['time'] = high
        changed = True
        for code in sorted(codes):
            if code=='opposing_misses_delayed_defensive_rebounds':
                repair(code,[e for a in members for e in a['events']],
                       'Unique immediately preceding opponent FG miss, then an ensuing missed FG and one named actual DREB for each team entered within5s afterward. No intervening live action or foul/FT/deadball administration. Each rebound has a compatible opposing miss. Keep the earlier miss clock fixed, preserve all raw clocks and all actions, and enumerate every local order; no rebound or transfer is invented and counts must remain invariant.')
                continue
            repair(code, [e for a in members for e in a['events']],
                   'Two consecutive same-team FG misses, the second explicitly second-chance, and two compatible actual rebounds entered within5s afterward; or one unique miss followed by an explicit shot-clock turnover and delayed same-team OREB within10s. No competing live phase or foul/FT/deadball administration. Align only this bounded control window, preserve every raw event, and enumerate all orders; acceptance still requires invariant full-game counts and external score/stat gates.')
    return result, changed
