"""Combine period-level graph proofs and independent event-count certificates."""
from ordering import solve
from control_repairs import control_windows
from count_ledger import certify_counts


def certify_periods(actions, events, teams, periods):
    proofs, counts = [], []
    for period in periods:
        aa = [a for a in actions if a['period'] == period]
        issues, repairs = [], []
        def issue(code, event_ids=None, detail=None):
            issues.append({'code':code,'event_ids':event_ids or [],'detail':detail})
        def repair(code, es, detail):
            repairs.append({'code':code,'event_ids':[e['id'] for e in es],'detail':detail})
        graph = solve(aa, teams, [period], issue, repair)
        if graph is None and {x['code'] for x in issues} == {'no_consistent_event_order'}:
            widened = control_windows(aa, repair)
            if widened is not None:
                issues = []
                graph = solve(widened, teams, [period], issue, repair)
        if graph is not None:
            counts.append(graph['period_counts'][0])
            proofs.append({'period':period,'method':'complete_event_graph','counts':counts[-1], 'repairs':repairs})
            continue
        ledger = certify_counts(actions, events, teams, [period], accounted_held_awards=True)
        if any(item['code'] == 'ambiguous_possession_count' for item in issues):
            return {'eligible':False, 'period':period, 'graph_issues':issues,
                    'ledger_rejection':{'eligible':False, 'reason':'complete_graph_count_ambiguity',
                                        'diagnostic_ledger':ledger}}
        if not ledger['eligible']:
            return {'eligible':False,'period':period,'graph_issues':issues,'ledger_rejection':ledger}
        counts.append(ledger['period_counts'][0])
        proofs.append({'period':period,'method':'attempt_endpoint_ledgers','counts':counts[-1],
                       'chronology_issues':issues,'ledger_evidence':ledger['evidence']})
    return {'eligible':True,'method':'hybrid_period_count_certificate','period_counts':counts,
            'counts':{team:sum(p[i] for p in counts) for i,team in enumerate(teams)},
            'proofs':proofs,'requires_live_rebound_box_match':True,
            'exact_event_order':False,'eligible_for_possession_features':False}


def independent_ledger(rows, reference_events=None):
    """Second counting method, never substitutes an already-solved graph."""
    from reconstruct import normalize
    from ordering import prepare
    from control_repairs import repair_actions
    issues = []
    def issue(code, event_ids=None, detail=None):
        if code != 'special_foul_requires_review':
            issues.append({'code':code,'event_ids':event_ids or []})
    events = normalize(rows, issue)
    actions = prepare(events, issue, lambda *args: None)
    actions, resolved = repair_actions(actions, events, issue, lambda *args: None)
    from additional_control import ordinary_award_evidence, resolved_one_shot_ambiguities
    actions = ordinary_award_evidence(actions, events, issue, lambda *args: None)
    resolved.setdefault('ambiguous_and_one', set()).update(resolved_one_shot_ambiguities(actions))
    from basket_foul_phases import model_basket_foul_phases
    actions = model_basket_foul_phases(actions, events, lambda *args: None)
    from rebound_foul_awards import constrain_rebound_foul_awards
    actions = constrain_rebound_foul_awards(actions, events, issue, lambda *args: None)
    from penalty_control_repairs import constrain_technical_turnover_alternatives
    actions = constrain_technical_turnover_alternatives(actions, events, issue, lambda *args: None)
    from deadball_awards import constrain_deadball_awards
    actions = constrain_deadball_awards(actions, events, issue, lambda *args: None)
    from held_rebound_awards import infer_held_rebound_awards
    actions = infer_held_rebound_awards(actions, events, issue, lambda *args: None)
    from held_control_evidence import infer_held_control_retention
    actions = infer_held_control_retention(actions, events, issue, lambda *args: None)
    from additional_control import refresh_ordinary_foul_awards
    actions = refresh_ordinary_foul_awards(actions, events, issue, lambda *args: None)
    from ordinary_ft_phase_order import constrain_ordinary_ft_phases
    actions = constrain_ordinary_ft_phases(actions, rows, reference_events, lambda *args: None)
    from source_control_dependencies import constrain_from_turnover_shots
    actions = constrain_from_turnover_shots(actions, events, lambda *args: None)
    from endpoint_time import preserve_endpoint_times
    actions = preserve_endpoint_times(actions, lambda *args: None)
    issues = [x for x in issues if not (x['event_ids'] and set(x['event_ids']) <= resolved.get(x['code'],set()))]
    if issues or not rows:
        return {'eligible':False,'reason':'unresolved_preparation','issues':issues}
    return certify_counts(actions, events, [rows[0]['home'],rows[0]['away']], sorted({e['period'] for e in events}), accounted_held_awards=True)
