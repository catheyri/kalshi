"""Causal control evidence for a rebound and subsequent nonshooting foul."""
from copy import deepcopy


def constrain_rebound_foul_awards(actions, events, issue, repair):
    result = deepcopy(actions)
    live = {'fg', 'ft_trip', 'and_one', 'and_one_violation', 'to', 'oreb', 'dreb', 'held', 'retained_ft', 'jump_win', 'own_basket'}
    for foul in result:
        if foul['kind'] != 'foul' or foul.get('special') or foul.get('award') is not None:
            continue
        if any(word in foul['text'].lower() for word in ['shooting', 'oneandone', 'technical', 'flagrant', 'double', 'simultaneous', 'challenge', 'offensive']):
            continue
        nearby = [e for e in events if e['period'] == foul['period'] and abs(e['time'] - foul['time']) <= 5]
        if any(e['kind'] in ['ft', 'to'] or e['type'] == 'Steal' or e.get('special') for e in nearby):
            continue
        other_fouls = [e for e in nearby if e['type'] == 'Commits Foul' and e['id'] != foul['id']]
        drawn = [e for e in nearby if e['type'] == 'Draw Foul' and e['time'] == foul['time'] and e['team'] != foul['team']]
        bucket = [a for a in result if a['period'] == foul['period'] and a['time'] == foul['time'] and a['kind'] in live]
        rebounds = [a for a in bucket if a['kind'] == 'dreb' and a['team'] == foul['team']]
        misses = [a for a in bucket if a['kind'] == 'fg' and a['result'] == 'missed' and a['team'] != foul['team']]
        if other_fouls or len(drawn) != 1 or len(bucket) != 2 or len(rebounds) != 1 or len(misses) != 1:
            continue
        rebound, miss = rebounds[0], misses[0]
        if (rebound.get('player') or '').strip().casefold() in ['', 'team'] or 'team;' in rebound['text'].casefold() or rebound['text'].split(',', 1)[0].strip().casefold() == 'team':
            continue
        # The rebound can establish control before the foul, but the foul can
        # also precede a new throw-in and the entire miss/rebound sequence at
        # this rounded clock. Preserve both phases; do not force the whistle
        # after the rebound merely because their timestamps coincide.
        rebound['must_follow_ids'] = sorted(set(rebound.get('must_follow_ids', []) + [miss['id']]))
        foul['observed_foul_award'] = True
        foul['observed_rebound_control'] = True
        foul['foul_award_beneficiary'] = drawn[0]['team']
        foul['foul_award_evidence'] = [miss['id'], rebound['id'], foul['id'], drawn[0]['id']]
        foul['uncertain_control_start'] = True
        foul['rebound_foul_requires_box_match'] = True
        repair('same_clock_rebound_before_nonshooting_award', miss['events'] + rebound['events'] + foul['events'] + drawn,
               'Unique opposing FG miss and named live DREB share the nonshooting foul clock. Explicit opponent Draw Foul identifies the award; no nearby FT, turnover, special or other foul. Permit the recorded DREB to establish fouler control, while also preserving foul-before-miss/rebound after a same-clock throw-in. Complete graph counts must agree; verify live rebound and turnover box totals externally.')
    result = _same_clock_rebound_control(result, events, repair)
    return _bonus_after_rebound(result, events, repair)


def _same_clock_rebound_control(actions, events, repair):
    """Let an actual named DREB establish the ordinary fouler's control.

    Preserve all rebound/FT phase orders, including exchanged rebound identities
    around a missed final FT. Never pair two misses/rebounds by source row ID.
    """
    live = {'fg', 'ft_trip', 'and_one', 'and_one_violation', 'to', 'oreb', 'dreb',
            'held', 'retained_ft', 'technical_ft', 'deadball_ft', 'jump_win', 'own_basket'}
    for foul in actions:
        if foul['kind'] != 'foul' or foul.get('special') or foul.get('observed_rebound_control'):
            continue
        if any(word in foul['text'].lower() for word in ['technical', 'flagrant', 'double', 'simultaneous', 'challenge', 'offensive']):
            continue
        near = [e for e in events if e['period'] == foul['period'] and abs(e['time'] - foul['time']) <= 5]
        drawn = [e for e in near if e['type'] == 'Draw Foul' and e['time'] == foul['time'] and e['team'] != foul['team']]
        if len(drawn) != 1 or any(e.get('special') or e['kind'] in ['to', 'steal']
                or (e['type'] == 'Commits Foul' and e['id'] != foul['id']) for e in near):
            continue
        period = [a for a in actions if a['period'] == foul['period']]
        misses = [a for a in period if a['kind'] == 'fg' and a['result'] == 'missed'
                  and a['team'] == drawn[0]['team'] and 0 < foul['time'] - a['time'] <= 5]
        rebounds = [a for a in period if a['kind'] == 'dreb' and a['team'] == foul['team']
                    and a['time'] == foul['time'] and (a.get('player') or '').strip().casefold() not in ['', 'team']
                    and 'team;' not in a['text'].casefold()
                    and a['text'].split(',', 1)[0].strip().casefold() != 'team']
        if len(misses) != 1 or not 1 <= len(rebounds) <= 2:
            continue
        miss = misses[0]
        if any(a['kind'] in live and miss['time'] < a['time'] < foul['time'] for a in period):
            continue
        bucket = [a for a in period if a['time'] == foul['time'] and a['kind'] in live]
        ordinary = [a for a in bucket if a['kind'] == 'ft_trip' and a['team'] == drawn[0]['team']]
        following_shots = [a for a in bucket if a['kind'] == 'fg' and a['team'] == drawn[0]['team']]
        if any('2ndchance' in e['text'].lower() for a in ordinary for e in a['events']):
            continue  # Explicit continuing offense cannot justify an intervening opponent possession.
        if len(ordinary) > 1 or len(following_shots) > 1 or (ordinary and following_shots):
            continue
        if any(a not in rebounds + ordinary + following_shots for a in bucket):
            continue
        if len(rebounds) == 2 and not any(a['result'] == 'missed' for a in ordinary + following_shots):
            continue
        foul.update(observed_foul_award=True, observed_rebound_control=True,
                    foul_award_beneficiary=drawn[0]['team'],
                    foul_award_evidence=[miss['id']] + [a['id'] for a in rebounds] + [foul['id'], drawn[0]['id']],
                    uncertain_control_start=True, rebound_foul_requires_box_match=True)
        repair('named_rebound_ordinary_foul_control', miss['events'] + [e for a in rebounds for e in a['events']] + foul['events'] + drawn,
               'Unique opposing FG miss within5s precedes a named live DREB at the ordinary foul clock. Explicit opponent Draw Foul establishes the award; no other foul, turnover, steal or special penalty competes. The actual rebound may establish fouler control before the award. Preserve all rebound/FT/shot phase orders and require unique complete counts plus external live-rebound and turnover reconciliation. No missing turnover or exact boundary time is fabricated.')
    return actions


def _bonus_after_rebound(actions, events, repair):
    """A live DREB cannot belong to a bonus whose final FT was made."""
    live = {'fg', 'ft_trip', 'and_one', 'and_one_violation', 'to', 'oreb', 'dreb', 'held', 'retained_ft', 'technical_ft', 'deadball_ft', 'jump_win', 'own_basket'}
    for foul in actions:
        if foul['kind'] != 'foul' or foul.get('special') or any(word in foul['text'].lower() for word in ['shooting', 'technical', 'flagrant', 'double', 'simultaneous', 'challenge', 'offensive']):
            continue
        if foul.get('award') != 2 and 'oneandone' not in foul['text'].lower():
            continue
        nearby = [e for e in events if e['period'] == foul['period'] and abs(e['time'] - foul['time']) <= 5]
        drawn = [e for e in nearby if e['type'] == 'Draw Foul' and e['time'] == foul['time'] and e['team'] != foul['team']]
        if len(drawn) != 1 or any(e['kind'] == 'to' or e['type'] == 'Steal' or e.get('special') or (e['type'] == 'Commits Foul' and e['id'] != foul['id']) for e in nearby):
            continue
        period = [a for a in actions if a['period'] == foul['period']]
        trips = [a for a in period if a['kind'] == 'ft_trip' and a['team'] == drawn[0]['team'] and a['time'] == foul['time']
                 and a['result'] == 'made' and len(a['events']) == a.get('attempts') == 2]
        rebounds = [a for a in period if a['kind'] == 'dreb' and a['team'] == foul['team'] and abs(a['time'] - foul['time']) <= 2
                    and (a.get('player') or '').strip().casefold() not in ['', 'team'] and 'team;' not in a['text'].casefold()
                    and a['text'].split(',', 1)[0].strip().casefold() != 'team']
        misses = [a for a in period if a['kind'] == 'fg' and a['result'] == 'missed' and a['team'] == drawn[0]['team']
                  and 0 <= foul['time'] - a['time'] <= 5]
        if len(trips) != 1 or len(rebounds) != 1 or len(misses) != 1:
            continue
        trip, rebound, miss = trips[0], rebounds[0], misses[0]
        low, high = min(miss['time'], rebound['time']), max(foul['time'], rebound['time'])
        if rebound['time'] < miss['time'] or any(a['kind'] in live and a not in [trip, rebound, miss] and low <= a['time'] <= high for a in period):
            continue
        # The named live rebound must resolve the only FG miss. Neither the
        # made final FT nor a dead-ball intermediate FT permits a live DREB.
        rebound['must_follow_ids'] = sorted(set(rebound.get('must_follow_ids', []) + [miss['id']]))
        foul['must_follow_ids'] = sorted(set(foul.get('must_follow_ids', []) + [rebound['id']]))
        trip['must_follow_ids'] = sorted(set(trip.get('must_follow_ids', []) + [foul['id']]))
        foul.update(observed_foul_award=True, observed_rebound_control=True, foul_award_beneficiary=drawn[0]['team'],
                    foul_award_evidence=[miss['id'], rebound['id'], foul['id'], drawn[0]['id']],
                    uncertain_control_start=True, rebound_foul_requires_box_match=True)
        shifted = rebound['time'] != foul['time']
        for a in [rebound, foul, trip]:
            a['time'] = high
        if shifted:
            foul['rebound_foul_uncertain_clocks'] = True
        repair('made_bonus_rebound_before_foul_award', miss['events'] + rebound['events'] + foul['events'] + drawn + trip['events'],
               'Unique named live DREB, opposing FG miss within5s, and explicit nonshooting two-shot bonus with made final FT. No other live event, foul, turnover or special penalty competes. Live DREB must precede foul because the bonus has no live terminal miss. Align foul/rebound/FT control clocks by at most2s, preserve all raw events, and require external live-rebound/turnover box reconciliation.')
    return actions
