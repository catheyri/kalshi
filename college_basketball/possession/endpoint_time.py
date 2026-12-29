"""Preserve non-rebound endpoint clocks separately from ordering buckets.

Only normalized constituent times are used; these already honor explicit clock
corrections. Ambiguous terminal timing remains alternatives, not a count choice.
"""
from collections import defaultdict
from copy import deepcopy

ENDPOINT_KINDS = {'fg', 'ft_trip', 'and_one', 'and_one_violation', 'to', 'statistical_to'}
SOURCE_CONTROL_KINDS = {'fg', 'ft', 'to'}


def _terminal_event(action):
    kind = action['kind']
    events = action.get('events', [])
    if kind not in ENDPOINT_KINDS or action.get('isolated_made_ft_requires_reference'):
        return None
    if kind in {'to', 'statistical_to', 'and_one_violation'}:
        candidates = [e for e in events if e['kind'] == 'to']
    elif kind == 'fg':
        candidates = [e for e in events if e['kind'] == 'fg']
    else:
        shots = [e for e in events if e['kind'] == 'ft']
        if not shots:
            return None
        n = shots[0].get('attempts')
        if (n not in [1, 2, 3] or len(shots) != n
                or any(e.get('attempts') != n for e in shots)
                or sorted(e.get('attempt') or 0 for e in shots) != list(range(1, n + 1))):
            return None
        candidates = [e for e in shots if e['attempt'] == n]
    return candidates[0] if len(candidates) == 1 else None


def record_horn_window(actions, end, repair):
    """Do not discard a true non-rebound horn clock in a widened interval."""
    if not actions:
        return
    length = 1200 if actions[0]['period'] <= 2 else 300
    if end != length:
        return
    for action in actions:
        if 'endpoint_time' not in action and action['kind'] in {'ft_trip', 'and_one'} and action.get('result') == 'made':
            shots = [e for e in action.get('events', []) if e['kind'] == 'ft' and e['time'] < length]
            if shots:
                action['endpoint_time'] = max(e['time'] for e in shots)
                action['endpoint_time_options'] = [action['endpoint_time'], length]
                action['endpoint_clock_evidence'] = {'clock_basis': 'incomplete_terminal_identity',
                    'constituent_times': [{'event_id': e['id'], 'time': e['time']} for e in shots]}
                repair('unresolved_ft_terminal_clock_at_horn', action['events'],
                       'Actual positive-clock free throws lack a complete terminal identity. Preserve positive-clock and horn boundary alternatives; do not infer a missing attempt or select the widened bucket time.')
        if action.get('endpoint_time', length) < length and not action.get('endpoint_window_logged'):
            action['endpoint_window_logged'] = True
            repair('non_rebound_endpoint_clock_preserved', action.get('events', []),
                   {'ordering_bucket_time': end, 'endpoint_time_options': action.get('endpoint_time_options', [action['endpoint_time']]),
                    'endpoint_clock_evidence': action.get('endpoint_clock_evidence'),
                    'scope': 'Preserve the established positive-clock entitlement convention. This is not evidence of an inbound or actual new player control.'})
    anchors = [e for a in actions for e in a.get('events', [])
               if a['kind'] in ENDPOINT_KINDS and e['kind'] in SOURCE_CONTROL_KINDS
               and e.get('time') == length]
    if not anchors:
        return
    for action in actions:
        if action.get('endpoint_time', length) >= length:
            continue
        options = set(action.get('endpoint_time_options', [action['endpoint_time']]))
        if length in options:
            continue
        options.add(length)
        action['endpoint_time_options'] = sorted(options)
        repair('endpoint_clock_uncertainty_at_horn', action.get('events', []) + anchors,
               'The rebound window also contains an actual non-rebound horn event. Retain positive-clock and horn endpoint interpretations; reject differing possession totals instead of selecting the canonical bucket time.')


def preserve_endpoint_times(actions, repair):
    """Identify the actual terminal ordinal/violation after grouping.

    Normalized constituents preserve provenance even if an earlier preparation
    helper has moved the action anchor. Repeated windows keep that provenance.
    An earlier constituent with a later clock creates a timing alternative.
    Incomplete ordinal evidence supplies no new terminal-clock assertion.
    """
    result = deepcopy(actions)
    for action in result:
        if 'endpoint_time' in action:
            continue
        terminal = _terminal_event(action)
        if terminal is None:
            continue
        sources = [e for e in action.get('events', []) if e['kind'] in SOURCE_CONTROL_KINDS]
        options = sorted({terminal['time'], max(e['time'] for e in sources)})
        action['endpoint_time'] = terminal['time']
        action['endpoint_time_options'] = options
        action['endpoint_event_id'] = terminal['id']
        action['endpoint_clock_evidence'] = {
            'terminal_event_id': terminal['id'], 'normalized_terminal_time': terminal['time'],
            'constituent_times': [{'event_id': e['id'], 'time': e['time']} for e in sources],
            'clock_basis': 'normalized_source_clock_including_canonical_corrections',
        }
        if len(options) > 1:
            repair('grouped_terminal_clock_conflict', action['events'],
                   'The terminal ordinal/violation has an earlier normalized clock than a required constituent. Retain both boundary interpretations rather than choosing a group anchor.')
    buckets = defaultdict(list)
    for action in result:
        buckets[(action['period'], action['time'])].append(action)
    for (_, time), bucket in buckets.items():
        record_horn_window(bucket, time, repair)
    return result
