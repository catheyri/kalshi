"""Bounded, complete penalty-assignment enumeration for scalar counts.

Every variant uses existing source attempts, foul charges and turnover credits.
No provider count or box statistic selects an assignment. A complete graph is
required in every surviving branch; unresolved/search-limited branches veto
approval, and all surviving per-period count vectors must agree.
"""
from collections import Counter
from contextvars import ContextVar
from copy import deepcopy
import json

_CONTEXT = ContextVar('penalty_assignment_context', default=None)


def full_graph_required():
    context = _CONTEXT.get()
    return context is not None and bool(context['choices'])


def select_assignment(fouls, solutions, effective_kind):
    """Register every complete matching; select only an explicit audit branch.

    Outside the reconstruction wrapper no matching is selected. Preparation
    therefore still exposes its ambiguity to direct callers and ledgers.
    """
    context = _CONTEXT.get()
    if context is None:
        return None
    key = str(fouls[0]['period']) + ':' + ','.join(map(str, sorted(f['id'] for f in fouls)))
    options = []
    for assignment, pairs in solutions:
        description = {
            'assignments': sorted((tuple(e['id'] for e in trip['events']), foul['id'],
                                   effective_kind(trip, foul, assignment))
                                  for trip, foul in assignment),
            'offset_pairs': sorted(tuple(sorted((f['id'], g['id']))) for f, g in pairs),
        }
        options.append(json.dumps(description, sort_keys=True, separators=(',', ':')))
    options = list(dict.fromkeys(options))
    previous = context['candidates'].get(key)
    if previous is not None and previous != options:
        context['errors'].append('assignment_inventory_changed_within_branch')
        return None
    context['candidates'][key] = options
    chosen = context['choices'].get(key)
    if chosen is None:
        return None
    if chosen not in options:
        context['errors'].append('selected_assignment_no_longer_available')
        return None
    # Duplicated representations of the same source assignment have identical
    # action/charge facts; choose that representation, not a possession count.
    for index, (assignment, pairs) in enumerate(solutions):
        description = {
            'assignments': sorted((tuple(e['id'] for e in trip['events']), foul['id'],
                                   effective_kind(trip, foul, assignment))
                                  for trip, foul in assignment),
            'offset_pairs': sorted(tuple(sorted((f['id'], g['id']))) for f, g in pairs),
        }
        if json.dumps(description, sort_keys=True, separators=(',', ':')) == chosen:
            return index
    return None


def reconstruct_variants(run, rows, reference_events=None, *, limit=16, run_limit=64):
    """Explore the whole assignment tree and return one count-safe witness."""
    def execute(choices):
        context = {'choices': choices, 'candidates': {}, 'errors': []}
        token = _CONTEXT.set(context)
        try:
            result = run(rows, reference_events)
        finally:
            _CONTEXT.reset(token)
        return result, context

    baseline, initial = execute({})
    if not initial['candidates']:
        return baseline
    queue = [(baseline, initial)]
    leaves, runs, failed = [], 1, None
    while queue:
        result, context = queue.pop()
        if context['errors']:
            failed = 'penalty_assignment_inventory_conflict'
            break
        pending = sorted(set(context['candidates']) - set(context['choices']))
        if pending:
            key = pending[0]
            for option in context['candidates'][key]:
                if runs >= run_limit:
                    failed = 'penalty_assignment_variant_search_limit'
                    break
                queue.append(execute({**context['choices'], key: option}))
                runs += 1
            if failed:
                break
            continue
        if len(leaves) >= limit:
            failed = 'penalty_assignment_variant_search_limit'
            break
        leaves.append((result, context))

    diagnostics, feasible, unresolved = [], [], False
    for result, context in leaves:
        codes = {issue['code'] for issue in result.get('issues', [])}
        complete = result.get('ordering_status') in {'unique', 'count_invariant'}
        vector = result.get('period_count_proof') if complete else None
        if complete and vector is not None and result.get('scoring') == result.get('allocated_scoring'):
            feasible.append(result)
            status = 'complete_graph'
        elif codes == {'no_consistent_event_order'}:
            status = 'source_constraints_infeasible'
        else:
            unresolved = True
            status = 'unresolved_or_limited'
        diagnostics.append({
            'choices': {key: json.loads(value) for key, value in context['choices'].items()},
            'status': status, 'period_counts': vector,
            'issues': deepcopy(result.get('issues', [])),
        })
    vectors = {tuple(tuple(counts) for counts in result['period_count_proof']) for result in feasible}
    if failed is None:
        if unresolved:
            failed = 'penalty_assignment_variant_unresolved'
        elif len(vectors) > 1:
            failed = 'ambiguous_penalty_possession_count'
        elif not feasible:
            failed = 'penalty_assignment_no_consistent_variant'

    proof = {'method': 'all_complete_penalty_assignments', 'full_graph_required': True,
             'runs': runs, 'variants': diagnostics, 'feasible_variants': len(feasible),
             'period_count_vectors': [list(map(list, vector)) for vector in sorted(vectors)],
             'eligible': failed is None, 'identity_and_administration_uncertain': True}
    if failed:
        result = deepcopy(baseline)
        result['issues'].append({'code': failed, 'event_ids': [],
                                 'detail': {'variants': len(leaves), 'runs': runs}})
        result['boundary_eligible'] = False
        result['ordering_status'] = 'unresolved'
        result['exact_event_order'] = False
        result.pop('count_certificate', None)
    else:
        result = deepcopy(feasible[0])
        # Conditional warnings or unrelated preparation problems cannot vanish
        # merely because the representative assignment happens not to have one.
        unique = {}
        for branch in feasible:
            for item in branch.get('issues', []):
                unique[json.dumps(item, sort_keys=True)] = item
        result['issues'] = list(unique.values())
        result['boundary_eligible'] = not result['issues']
        result['ordering_status'] = 'count_invariant'
        result['exact_event_order'] = False
        result['diagnostic_possession_rows'] = True
        result['repairs'].append({
            'code': 'penalty_assignment_complete_graph_invariance', 'event_ids': [],
            'detail': 'Every source-supported complete penalty assignment was evaluated. '
                      'All feasible complete graphs have identical per-team period counts; '
                      'no-path branches contradict source control facts. Penalty/shooter '
                      'identity remains uncertain; this witness is not exact chronology.'})
    result['penalty_assignment_variants'] = proof
    result['issue_counts'] = dict(Counter(item['code'] for item in result['issues']))
    return result
