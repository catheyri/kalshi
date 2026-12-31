import unittest
from copy import deepcopy

from penalty_variants import reconstruct_variants, select_assignment, full_graph_required
from reconstruct import reconstruct
from test_reconstruct import event, game


def result(counts=((2, 2),), codes=(), status='count_invariant'):
    return {'ordering_status': status, 'period_count_proof': list(counts),
            'scoring': {'A': 2, 'B': 0}, 'allocated_scoring': {'A': 2, 'B': 0},
            'counts': {'A': sum(c[0] for c in counts), 'B': sum(c[1] for c in counts)},
            'issues': [{'code': code, 'event_ids': []} for code in codes],
            'repairs': [], 'boundary_eligible': not codes, 'exact_event_order': True}


def choose(offset=0):
    fouls = [{'id': offset + 1, 'period': 1}, {'id': offset + 2, 'period': 1}]
    trip = {'events': [{'id': offset + 3}, {'id': offset + 4}]}
    solutions = [([(trip, foul)], []) for foul in fouls]
    return select_assignment(fouls, solutions, lambda *args: 'technical_ft')


class PenaltyVariantTests(unittest.TestCase):
    def run_branches(self, branches, **kwargs):
        def run(rows, reference_events):
            selected = choose()
            if selected is None:
                return result(codes=('ambiguous_penalty_assignment',))
            self.assertTrue(full_graph_required())
            return deepcopy(branches[selected])
        return reconstruct_variants(run, [], **kwargs)

    def test_direct_preparation_does_not_select_an_assignment(self):
        self.assertIsNone(choose())
        self.assertFalse(full_graph_required())

    def test_all_complete_branches_agree_before_qualification(self):
        r = self.run_branches([result(), result()])
        self.assertTrue(r['boundary_eligible'])
        self.assertEqual(r['penalty_assignment_variants']['feasible_variants'], 2)
        self.assertTrue(r['diagnostic_possession_rows'])
        self.assertFalse(r['exact_event_order'])

    def test_only_exhaustive_source_infeasibility_discards_a_branch(self):
        r = self.run_branches([result(), result(codes=('no_consistent_event_order',), status='unresolved')])
        self.assertTrue(r['boundary_eligible'])
        self.assertEqual(r['penalty_assignment_variants']['feasible_variants'], 1)
        self.assertEqual(r['penalty_assignment_variants']['variants'][1]['status'], 'complete_graph')

    def test_period_counts_cannot_cancel_each_other_in_game_total(self):
        r = self.run_branches([result(((1, 2), (2, 1))), result(((2, 1), (1, 2)))])
        self.assertFalse(r['boundary_eligible'])
        self.assertIn('ambiguous_penalty_possession_count', r['issue_counts'])

    def test_search_limit_or_unresolved_preparation_vetoes_other_success(self):
        for codes in [('ordering_search_limit',), ('no_consistent_event_order', 'incomplete_ft_trip')]:
            r = self.run_branches([result(), result(codes=codes, status='unresolved')])
            self.assertFalse(r['boundary_eligible'])
            self.assertIn('penalty_assignment_variant_unresolved', r['issue_counts'])

    def test_count_certificate_cannot_select_an_assignment(self):
        candidate = result(status='count_certified')
        candidate['count_certificate'] = {'eligible': True}
        r = self.run_branches([result(), candidate])
        self.assertFalse(r['boundary_eligible'])
        self.assertNotIn('count_certificate', r)

    def test_unrelated_or_conditional_issue_survives_representative_choice(self):
        r = self.run_branches([result(), result(codes=('unadministered_ordinary_technical_marker',))])
        self.assertFalse(r['boundary_eligible'])
        self.assertIn('unadministered_ordinary_technical_marker', r['issue_counts'])
        self.assertTrue(r['penalty_assignment_variants']['eligible'])

    def test_branch_and_run_limits_fail_closed(self):
        for kwargs in [{'limit': 1}, {'run_limit': 2}]:
            r = self.run_branches([result(), result()], **kwargs)
            self.assertFalse(r['boundary_eligible'])
            self.assertIn('penalty_assignment_variant_search_limit', r['issue_counts'])

    def test_dynamic_assignment_tree_visits_all_leaves(self):
        def run(rows, reference_events):
            first = choose()
            if first is None:
                return result(codes=('ambiguous_penalty_assignment',))
            second = choose(10)
            if second is None:
                return result(codes=('ambiguous_penalty_assignment',))
            return result()
        r = reconstruct_variants(run, [])
        self.assertEqual(r['penalty_assignment_variants']['feasible_variants'], 4)
        self.assertEqual(r['penalty_assignment_variants']['runs'], 7)

    def test_real_three_technical_allocation_preserves_source_attempts(self):
        rows = game([
            event('won Jumpball', clock='20:00'),
            event('Commits Foul', 'B', text='First, foul technical classa;'),
            event('Commits Foul', 'A', text='Opposite, foul technical classa;'),
            event('Commits Foul', 'B', text='Second, foul technical classa;2freethrow;'),
            event('Free Throw', result='made', value=1, text='Shooter, freethrow 1of2 made'),
            event('Free Throw', result='made', value=1, text='Shooter, freethrow 2of2 made'),
            event('Layup', clock='18:50', result='made', value=2),
        ])
        before = deepcopy(rows)
        r = reconstruct(rows)
        self.assertTrue(r['boundary_eligible'], r['issues'])
        self.assertEqual(r['penalty_assignment_variants']['feasible_variants'], 2)
        self.assertEqual(r['scoring'], r['allocated_scoring'])
        self.assertEqual(rows, before)
        self.assertTrue(all(i in r['event_assignments'] for i in [5, 6]))


if __name__ == '__main__':
    unittest.main()
