"""Explicit non-FT deadball rebound awards, with unique missed-shot evidence."""
from copy import deepcopy


def constrain_deadball_awards(actions, events, issue, repair):
    result = deepcopy(actions)
    live = {'fg', 'ft_trip', 'and_one', 'and_one_violation', 'to', 'oreb', 'dreb', 'held', 'own_basket'}
    for award in result:
        text = award['text'].lower()
        if award['kind'] != 'deadball' or 'rebound' not in text:
            continue
        length = 1200 if award['period'] <= 2 else 300
        if award['time'] >= length or not any(x in text for x in ['offensive', 'defensive']):
            continue
        nearby = [a for a in result if a['period'] == award['period']]
        # Between ordinary FT attempts only the shooting team is entitled to
        # the ball. An explicit opponent defensive credit at a missed final
        # attempt therefore cannot be an intermediate-FT deadball statistic.
        bucket = [a for a in nearby if a['time'] == award['time']]
        trips = [a for a in bucket if a['kind'] in ['ft_trip', 'and_one'] and a['result'] == 'missed' and a['team'] != award['team']]
        if 'defensive' in text and len(trips) == 1:
            trip = trips[0]
            other_live = [a for a in bucket if a['kind'] in live | {'technical_ft', 'deadball_ft', 'retained_ft'} and a is not trip]
            recent_misses = [a for a in nearby if a['kind'] == 'fg' and a['result'] == 'missed' and 0 <= award['time'] - a['time'] <= 5]
            special = [e for e in events if e['period'] == award['period'] and abs(e['time'] - award['time']) <= 5 and e.get('special')]
            if not other_live and not recent_misses and not special:
                award['definite_deadball_award'] = True
                award['must_follow_ids'] = sorted(set(award.get('must_follow_ids', []) + [trip['id']]))
                repair('defensive_deadball_after_final_ft', trip['events'] + award['events'],
                       'Unique ordinary missed final FT and opponent defensive deadball credit at the same non-horn clock, with no competing live event, recent FG miss or special penalty. Intermediate FT entitlement belongs to the shooter; the opposing defensive credit resolves the terminal miss. Preserve every shot and raw clock.')
                continue
        misses = [a for a in nearby if a['kind'] == 'fg' and a['result'] == 'missed'
                  and 0 <= award['time'] - a['time'] <= 5
                  and ((a['team'] == award['team']) == ('offensive' in text))]
        if misses:
            latest = max(a['time'] for a in misses)
            misses = [a for a in misses if a['time'] == latest]
        if len(misses) != 1:
            continue
        miss = misses[0]
        # A lone ordinary foul awards the opponent the ball. If the only
        # dead-ball rebound at that stoppage credits the fouler instead, the
        # two records disagree about entitlement. Neither a global ledger nor
        # aggregate box totals can choose which source record is correct.
        # Do not apply this to two observable phases separated by a live
        # rebound/turnover, or to mixed FT/penalty administration.
        stoppage = [e for e in events if e['period'] == award['period']
                    and miss['time'] <= e['time'] <= award['time']]
        fouls = [e for e in stoppage if e['type'] == 'Commits Foul']
        drawn = [e for e in stoppage if e['type'] == 'Draw Foul'
                 and e['time'] == award['time'] and e['team'] != award['team']]
        nearby_fts = [e for e in events if e['period'] == award['period']
                      and abs(e['time'] - award['time']) <= 15
                      and (e['kind'] == 'ft' or e.get('special'))]
        competing = [a for a in nearby if miss['time'] <= a['time'] <= award['time']
                     and a is not miss and a is not award and a['kind'] in live | {'deadball'}]
        if (len(fouls) == len(drawn) == 1 and not nearby_fts and not competing
                and fouls[0]['team'] == award['team']
                and fouls[0]['time'] == award['time'] and not fouls[0].get('special')
                and fouls[0].get('award') is None
                and not any(word in fouls[0]['text'].lower() for word in
                            ['shooting', 'double', 'simultaneous', 'challenge', 'oneandone'])):
            award['deadball_foul_award_conflict'] = True
            issue('deadball_foul_award_conflict', [miss['id'], award['id'], fouls[0]['id'], drawn[0]['id']],
                  detail={'deadball_credited_team': award['team'], 'foul_beneficiary': drawn[0]['team'],
                          'requires_independent_source_resolution': True})
            continue
        recent_fts = [a for a in nearby if a['kind'] in ['ft_trip', 'and_one', 'technical_ft', 'deadball_ft', 'retained_ft']
                      and abs(a['time'] - award['time']) <= 15]
        unresolved_fts = []
        resolved_fts = []
        for trip in recent_fts:
            if 'defensive' in text and trip['team'] == award['team'] and trip['kind'] in ['ft_trip', 'and_one']:
                continue  # Own ordinary FT cannot explain an own defensive credit.
            resolved = [a for a in nearby if a['kind'] in ['oreb', 'dreb'] and trip['time'] < a['time'] < miss['time']
                        and ((a['kind'] == 'oreb') == (a['team'] == trip['team']))
                        and not any(b['kind'] in live and b is not a and trip['time'] < b['time'] <= a['time'] for b in nearby)]
            if trip['kind'] not in ['ft_trip', 'and_one'] or trip['result'] != 'missed' or len(resolved) != 1:
                unresolved_fts.append(trip)
            else:
                resolved_fts.append((trip, resolved[0]))
        if unresolved_fts:
            continue
        for trip, rebound in resolved_fts:
            rebound['must_follow_ids'] = sorted(set(rebound.get('must_follow_ids', []) + [trip['id']]))
            miss['must_follow_ids'] = sorted(set(miss.get('must_follow_ids', []) + [rebound['id']]))
        members = [a for a in nearby if miss['time'] <= a['time'] <= award['time'] and a is not miss and a is not award]
        lodged = [a for a in members if a['kind'] == 'held' and 'lodgedball' in a['text'].lower() and a['time'] == award['time']]
        preceding_oreb = [a for a in members if a['kind'] == 'oreb' and a['team'] == miss['team']
                          and a['time'] == miss['time'] and a['id'] < miss['id'] and '2ndchance' in miss['text'].lower()]
        own_fts = [a for a in members if 'defensive' in text and a['kind'] in ['ft_trip', 'and_one'] and a['team'] == award['team']]
        if len(preceding_oreb) > 1 or any(a['kind'] in live and a not in lodged + preceding_oreb + own_fts for a in members):
            continue
        if any(a['kind'] == 'foul' and a['time'] < award['time'] for a in members):
            continue
        if len(lodged) > 1:
            continue
        award['definite_deadball_award'] = True
        award['must_follow_ids'] = sorted(set(award.get('must_follow_ids', []) + [miss['id']]))
        if preceding_oreb:
            miss['must_follow_ids'] = sorted(set(miss.get('must_follow_ids', []) + [preceding_oreb[0]['id']]))
        for held in lodged:
            if held.get('held_awarded_team') not in [None, award['team']]:
                issue('conflicting_lodged_ball_award', [held['id'], award['id']])
                continue
            held['held_awarded_team'] = award['team']
            held['must_follow_ids'] = sorted(set(held.get('must_follow_ids', []) + [award['id']]))
        repair('explicit_non_ft_deadball_award', miss['events'] + award['events'] + [e for a in lodged for e in a['events']],
               'Unique latest compatible FG miss and explicit deadball rebound identify the awarded team. A same-clock earlier OREB requires explicit second-chance shot text. Nearby FTs must have a separate prior live rebound, or be ordinary shots by the defensive-deadball credited team and thus unable to explain its defensive credit. No other competing live action or horn annotation. All FT/FG phase alternatives remain in the graph. NCAA Statistics Manual Section 3 Article 1(c), A.R.11.')
    return result
