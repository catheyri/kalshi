"""Keep source-supported phases of a made basket and an ordinary foul.

These flags add alternatives, never a preferred count. A shot in flight can
score during retained offense; a separate made basket ordinarily ends the
offense. The foul alone does not establish a new opposing possession after
that basket. NCAA Statistics Manual Section4 Article2/A.R.5 exempts nearly
simultaneous contact from a statistical turnover, but that exception is not
positive live-control evidence. Every source event and statistic is retained.
"""


def model_basket_foul_phases(actions, events, repair):
    result = [dict(a) for a in actions]
    by_id = {a['id']: a for a in result}
    newly_optional = set()
    for made in result:
        if made['kind'] != 'fg' or made['result'] != 'made':
            continue
        for foul in events:
            text = foul['text'].casefold()
            if (foul['type'] != 'Commits Foul' or foul.get('special')
                    or (foul['period'], foul['time']) != (made['period'], made['time'])
                    or foul['team'] == made['team']
                    or any(word in text for word in ['offensive', 'double', 'simultaneous', 'challenge'])
                    or ('shooting' in text and 'nonshooting' not in text)):
                continue
            action = by_id.get(foul['id'])
            if action is None or action['kind'] != 'foul':
                continue
            old_evidence = set(made.get('retention_evidence_ids', []))
            drawn = [e for e in events if e['type'] == 'Draw Foul'
                     and (e['period'], e['team']) == (made['period'], made['team'])
                     and (e['time'] == foul['time'] or
                          (foul['id'] in old_evidence and e['id'] in old_evidence))]
            if not drawn:
                continue
            evidence = sorted({foul['id'], *(e['id'] for e in drawn)})
            if not made.get('retention_candidate'):
                newly_optional.add(made['id'])
            made['retention_candidate'] = True
            made['retention_evidence_ids'] = sorted(old_evidence | set(evidence))
            made['basket_foul_phase_requires_graph'] = True
            action['basket_foul_phase_requires_graph'] = True
            repair('made_basket_ordinary_foul_phase_alternatives', made['events'] + [foul] + drawn,
                   'Observed nonshooting foul and opposing Draw Foul leave retained-basket and ordinary basket-ending phases possible. The complete graph must agree across these alternatives; bare post-basket entitlement does not create an extra foul ending.')
    # Expanding an earlier basket must not silently erase a later already
    # supported ordinary-award path. Its transfer remains conditional on the
    # graph actually arriving with the fouler in control; the retained-basket
    # alternative can instead make the same observed foul defensive/neutral.
    for action in result:
        proof = action.get('foul_award_prior_control_proof', {})
        dependencies = sorted(newly_optional & set(proof.get('event_ids', [])))
        if action.get('observed_foul_award') and dependencies:
            action['foul_award_prior_control_proof'] = {
                **proof, 'conditional_on_ordinary_basket_event_ids': dependencies}
    return result
