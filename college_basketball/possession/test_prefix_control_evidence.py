import unittest
from copy import deepcopy
from prefix_control_evidence import causal_prefix_ownership


def action(eid, kind, team="A", time=10, **kwargs):
    event = {"id": eid, "period": 1, "time": time, "kind": kind, "team": team,
             "text": "", "result": "made", **kwargs}
    return {**event, "events": [event]}


class PrefixControlEvidenceTests(unittest.TestCase):
    def proof(self, actions, **kwargs):
        return causal_prefix_ownership(actions, action(99, "foul", time=100), ["A", "B"], **kwargs)

    def test_defensive_deadball_in_prefix_proves_entitlement(self):
        aa = [action(1, "fg", "B", result="missed"),
              action(2, "deadball", time=11, text="Team, rebound defensivedeadball", definite_deadball_award=True)]
        before = deepcopy(aa)
        proof = self.proof(aa)
        self.assertEqual(proof["states"], [[0, -1]])
        self.assertEqual(proof["count_vectors"], [[0, 1]])
        self.assertEqual(proof["event_ids"], [1, 2])
        self.assertEqual(aa, before)

    def test_preserves_previously_proven_ordinary_and_retained_awards(self):
        for flags in ({"observed_foul_award": True},
                      {"retained_ball_award": True, "foul_award_beneficiary": "A"}):
            with self.subTest(flags=flags):
                aa = [action(1, "jump_win", "B", time=0), action(2, "foul", "B", time=10, **flags)]
                self.assertEqual(self.proof(aa)["count_vectors"], [[0, 1]])

    def test_earlier_control_resolves_two_same_clock_miss_rebound_cycles(self):
        aa = [action(1, "fg", "B", time=1), action(2, "fg", result="missed"),
              action(3, "dreb", "B"), action(4, "fg", "B", result="missed"), action(5, "dreb")]
        self.assertEqual(self.proof(aa)["states"], [[0, -1]])
        self.assertEqual(self.proof(aa)["count_vectors"], [[1, 2]])

    def test_count_ambiguity_is_preserved_even_when_owner_is_proven(self):
        aa = [action(1, "jump_win", "B", time=0), action(2, "held", "B", time=10),
              action(3, "held", "B", time=11), action(4, "fg", "B", time=20)]
        proof = self.proof(aa)
        self.assertEqual(proof["states"], [[0, -1]])
        self.assertEqual(proof["count_vectors"], [[0, 1], [1, 2]])
        self.assertEqual(self.proof(aa, state_limit=1)["reason"], "prefix_state_limit")

    def test_current_or_future_offense_cannot_resolve_pending_miss(self):
        aa = [action(1, "fg", result="missed"), action(2, "dreb", "B", time=100),
              action(3, "fg", "B", time=101)]
        self.assertFalse(self.proof(aa)["owners"])

    def test_hidden_future_second_chance_ft_cannot_prove_incoming_foul_control(self):
        from additional_control import _held_second_chance_continuation
        aa = [action(1, "fg", time=8, result="missed"), action(2, "oreb", time=10),
              action(3, "held", time=10, text="Team, jumpball heldball"),
              action(4, "ft_trip", time=12, text="Shooter, freethrow 1of1 2ndchance made")]
        aa[3]["events"][0]["kind"] = "ft"
        _held_second_chance_continuation(aa, [e for a in aa for e in a["events"]], lambda *a: None)
        self.assertTrue(aa[2]["held_retention_proven"])
        self.assertIn({"event_id": 4, "period": 1, "time": 12}, aa[2]["held_retention_evidence"])
        target = action(99, "foul", time=12)
        self.assertEqual(causal_prefix_ownership(aa, target, ["A", "B"])["reason"],
                         "prefix_forward_source_evidence")
        # Once the actual FT lies strictly in the past, its observed terminal
        # outcome may establish B's incoming control without circular evidence.
        target["time"] = 13
        self.assertEqual(causal_prefix_ownership(aa, target, ["B", "A"])["states"], [[0, -1]])

    def test_earlier_action_with_later_raw_event_cannot_supply_prefix_proof(self):
        aa = [action(1, "fg", "B", time=10)]
        aa[0]["events"][0]["time"] = 100
        self.assertEqual(self.proof(aa)["reason"], "prefix_forward_source_evidence")

    def test_uncertain_held_owner_remains_unproven(self):
        self.assertFalse(self.proof([action(1, "jump_win", time=0), action(2, "held")])["owners"])

    def test_forward_missing_and_self_dependencies_fail_closed(self):
        for dependency in (2, 99, 1):
            aa = [action(1, "fg", "B", must_follow_ids=[dependency]), action(2, "deadball", time=11)]
            self.assertEqual(self.proof(aa)["reason"], "prefix_forward_or_missing_prerequisite")

    def test_grouped_event_predecessor_is_enforced_at_same_clock(self):
        rebound = action(2, "dreb")
        rebound["events"].append({**rebound["events"][0], "id": 22})
        aa = [action(1, "fg", "B", time=1, result="missed"), rebound,
              action(3, "foul", observed_foul_award=True, observed_rebound_control=True,
                     must_follow_ids=[22])]
        self.assertFalse(self.proof(aa)["owners"])

    def test_search_limits_do_not_supply_partial_evidence(self):
        aa = [action(1, "jump_win", "B", time=0), action(2, "held", time=10)]
        self.assertEqual(self.proof(aa, bucket_limit=1)["reason"], "prefix_bucket_limit")

    def test_unknown_or_inconsistent_prefix_cannot_prove_owner(self):
        self.assertFalse(self.proof([action(1, "foul")])["owners"])
        self.assertFalse(self.proof([action(1, "fg"), action(2, "fg", time=11)])["owners"])


if __name__ == "__main__":
    unittest.main()
