import unittest
from copy import deepcopy
import random

from reconstruct import reconstruct


def event(kind, team="A", clock="19:00", period=1, result=None, value=None, text=None):
    return {"home": "A", "away": "B", "period": period, "clock": clock,
            "event_type": kind, "event_team": team, "event_result": result,
            "shot_value": value, "event_description": text or f"Player, {kind}", "player_1": "Player"}


def game(events):
    data = deepcopy(events)
    if not any(e["period"] == 2 for e in data):
        data.append(event("Turnover", clock="00:00", period=2))
    for i, e in enumerate(data, 1):
        e["game_play_number"] = i
    return data


class ReconstructionTests(unittest.TestCase):
    def test_technical_turnover_requires_positive_control_evidence(self):
        from ordering import transitions
        action = {'kind': 'statistical_to', 'team': 'A', 'time': 60, 'technical_to_control_candidate': True}
        self.assertEqual(transitions((0, -1), action, ['A', 'B'], 1200), [((0, -1), -1, -1)])
        action['technical_to_control_uncertain'] = True
        self.assertEqual(len(transitions((0, -1), action, ['A', 'B'], 1200)), 2)
        self.assertEqual(transitions((-1, -1), action, ['A', 'B'], 1200), [((-1, -1), -1, -1)])
        self.assertEqual(transitions((0, 0), action, ['A', 'B'], 1200), [((0, 0), -1, -1)])

    def test_retained_award_resolves_loose_ball_before_neutral_fts(self):
        from ordering import transitions
        foul = {'kind': 'foul', 'team': 'B', 'time': 60, 'retained_ball_award': True, 'foul_award_beneficiary': 'A'}
        shot = {'kind': 'retained_ft', 'team': 'A', 'time': 60}
        self.assertFalse(transitions((0, 0), shot, ['A', 'B'], 1200))
        self.assertEqual(transitions((0, 0), foul, ['A', 'B'], 1200), [((0, -1), -1, -1)])
        self.assertEqual(transitions((0, -1), shot, ['A', 'B'], 1200), [((0, -1), -1, -1)])

    def test_retained_penalty_awards_control_without_statistical_turnover(self):
        r = reconstruct(game([event("won Jumpball", "B", clock="20:00"),
            event("Commits Foul", "B", text="Defender, foul personal flagrant1;2freethrow;"),
            event("Free Throw", result="made", value=1, text="Player, freethrow 1of2 made"),
            event("Free Throw", result="made", value=1, text="Player, freethrow 2of2 made"),
            event("Layup", clock="18:50", result="made", value=2)]))
        self.assertTrue(r["boundary_eligible"], r["issues"])
        self.assertEqual(r["counts"], {"A": 2, "B": 2})
        self.assertEqual(r["scoring"], r["allocated_scoring"])
        self.assertEqual(r["possessions"][1]["points"]["A"], 4)
        self.assertIn("retained_penalty_control_award", [x["code"] for x in r["repairs"]])
        self.assertFalse(r["exact_event_order"])

    def test_contact_deadball_foul_is_consumed_once(self):
        r = reconstruct(game([event("won Jumpball", "B", clock="20:00"),
            event("Commits Foul", "B", text="Defender, foul technical contactdeadball;2freethrow;"),
            event("Free Throw", result="made", value=1, text="Player, freethrow 1of2 made"),
            event("Free Throw", result="made", value=1, text="Player, freethrow 2of2 made"),
            event("Layup", clock="18:50", result="made", value=2)]))
        self.assertTrue(r["boundary_eligible"], r["issues"])
        self.assertEqual(r["counts"], {"A": 2, "B": 2})
        self.assertEqual(sum(2 in p["event_ids"] for p in r["possessions"]), 1)

    def test_retained_award_does_not_double_count_recorded_turnover(self):
        r = reconstruct(game([event("won Jumpball", "B", clock="20:00"),
            event("Turnover", "B", text="Defender, turnover offensive"),
            event("Commits Foul", "B", text="Defender, foul personal flagrant1;2freethrow;"),
            event("Free Throw", result="made", value=1, text="Player, freethrow 1of2 made"),
            event("Free Throw", result="made", value=1, text="Player, freethrow 2of2 made"),
            event("Layup", clock="18:50", result="made", value=2)]))
        self.assertTrue(r["boundary_eligible"], r["issues"])
        self.assertEqual(r["counts"], {"A": 2, "B": 2})

    def test_ambiguous_steal_pairings_do_not_change_counts(self):
        r = reconstruct(game([event('won Jumpball', clock='20:00'), event('Turnover'),
                              event('Steal', 'B'), event('Layup', 'B', result='made', value=2),
                              event('Turnover'), event('Steal', 'B'),
                              event('Layup', 'B', result='made', value=2)]))
        self.assertTrue(r['boundary_eligible'])
        self.assertIn('steal_turnover_count_invariant_pairing', [x['code'] for x in r['repairs']])

    def test_two_steals_cannot_share_one_turnover(self):
        r = reconstruct(game([event('Turnover'), event('Steal', 'B'), event('Steal', 'B')]))
        self.assertFalse(r['boundary_eligible'])
        self.assertIn('steal_without_unique_turnover', r['issue_counts'])

    def test_offensive_rebound_does_not_add_possession(self):
        r = reconstruct(game([event("Layup", result="missed", value=2),
                              event("Offensive Rebound", clock="18:59"),
                              event("Layup", clock="18:50", result="made", value=2)]))
        p = [p for p in r["possessions"] if p["period"] == 1]
        self.assertEqual(len(p), 2)  # A's score, B's period-ending possession.
        self.assertEqual(p[0]["event_ids"], [1, 2, 3])
        self.assertFalse(r["issues"])

    def test_free_throw_clock_drift_is_one_trip(self):
        r = reconstruct(game([event("Free Throw", clock="03:49", result="made", value=1,
                                    text="Porter, freethrow 1of2 made"),
                              event("Enters Game", clock="03:49"),
                              event("Free Throw", clock="03:44", result="missed", value=1,
                                    text="Porter, freethrow 2of2 missed"),
                              event("Defensive Rebound", "B", clock="03:42")]))
        self.assertEqual(r["event_assignments"][1], r["event_assignments"][3])
        self.assertEqual(r["repairs"][0]["code"], "ft_clock_drift_grouped")
        self.assertTrue(r["boundary_eligible"])

    def test_reversed_and_one_requires_shooter_and_foul_evidence(self):
        data = game([event("Free Throw", clock="08:39", result="made", value=1,
                           text="Adedire, freethrow 1of1 made"),
                     event("Layup", clock="08:38", result="made", value=2,
                           text="Adedire, 2pt layup made"),
                     event("Commits Foul", "B", clock="08:38", text="Jones, foul personal shooting;1freethrow;")])
        r = reconstruct(data)
        self.assertEqual(r["event_assignments"][1], r["event_assignments"][2])
        self.assertEqual(r["scoring"]["A"], 3)
        self.assertTrue(r["boundary_eligible"])
        data[1]["event_description"] = "Other, 2pt layup made"
        replacement = reconstruct(data)
        self.assertTrue(replacement["boundary_eligible"])
        self.assertFalse(replacement["exact_event_order"])
        self.assertIn("one_shot_award_shooter_identity_uncertain", {r["code"] for r in replacement["repairs"]})

    def test_normal_and_one_miss_continues_to_rebound(self):
        r = reconstruct(game([event("Layup", result="made", value=2),
                              event("Commits Foul", "B", text="Defender, foul personal shooting;1freethrow;"),
                              event("Free Throw", result="missed", value=1, text="Player, freethrow 1of1 missed"),
                              event("Offensive Rebound", clock="18:59"),
                              event("Layup", clock="18:55", result="made", value=2)]))
        self.assertEqual(r["possessions"][0]["points"]["A"], 4)
        self.assertTrue(r["boundary_eligible"])

    def test_one_and_one_first_miss_is_live(self):
        r = reconstruct(game([event("Free Throw", result="missed", value=1, text="Player, freethrow 1of2 missed"),
                              event("Defensive Rebound", "B", clock="18:59")]))
        self.assertTrue(r["boundary_eligible"])
        self.assertEqual(r["possessions"][0]["end_reason"], "dreb")

    def test_deadball_rebound_does_not_switch_control(self):
        r = reconstruct(game([event("Free Throw", result="missed", value=1, text="Player, freethrow 1of2 missed"),
                              event("Offensive Rebound", text="Team, rebound offensivedeadball"),
                              event("Free Throw", result="made", value=1, text="Player, freethrow 2of2 made")]))
        self.assertEqual(len([p for p in r["possessions"] if p["period"] == 1]), 2)
        self.assertTrue(r["boundary_eligible"])

    def test_turnover_and_steal_are_one_change(self):
        r = reconstruct(game([event("Turnover"), event("Steal", "B"),
                              event("Layup", "B", clock="18:55", result="made", value=2)]))
        self.assertEqual(len([p for p in r["possessions"] if p["period"] == 1]), 3)
        self.assertTrue(r["boundary_eligible"])

    def test_same_clock_rebound_before_free_throw_is_reordered(self):
        r = reconstruct(game([event("Defensive Rebound", "B"),
                              event("Free Throw", result="missed", value=1, text="Player, freethrow 1of1 missed")]))
        self.assertTrue(r["boundary_eligible"])
        self.assertEqual(r["repairs"][0]["code"], "same_clock_constraint_order")

    def test_prior_offensive_rebound_not_moved_past_free_throws(self):
        r = reconstruct(game([event("Layup", clock="19:05", result="missed", value=2),
                              event("Offensive Rebound"),
                              event("Free Throw", result="made", value=1, text="Player, freethrow 1of2 made"),
                              event("Defensive Rebound", "B"),
                              event("Free Throw", result="missed", value=1, text="Player, freethrow 2of2 missed")]))
        self.assertTrue(r["boundary_eligible"])
        self.assertEqual(r["possessions"][0]["event_ids"], [1, 2, 3, 5, 4])

    def test_unique_same_clock_free_throws_sorted_by_attempt(self):
        r = reconstruct(game([event("Free Throw", result="missed", value=1, text="Player, freethrow 2of3 missed"),
                              event("Free Throw", result="made", value=1, text="Player, freethrow 1of3 made"),
                              event("Free Throw", result="made", value=1, text="Player, freethrow 3of3 made")]))
        self.assertTrue(r["boundary_eligible"])
        self.assertEqual(r["possessions"][0]["event_ids"], [2, 1, 3])

    def test_defensive_deadball_award_resolves_control(self):
        r = reconstruct(game([event("Layup", result="missed", value=2),
                              event("Deadball Rebound", "B", clock="18:59", text="Team, rebound defensivedeadball"),
                              event("Turnover", "B", clock="18:50")]))
        self.assertTrue(r["boundary_eligible"])
        self.assertEqual(r["possessions"][0]["end_reason"], "deadball")

    def test_held_ball_retention_resolves_miss(self):
        r = reconstruct(game([event("Layup", result="missed", value=2),
                              event("Jumpball (lodged ball)"),
                              event("Layup", clock="18:50", result="made", value=2)]))
        self.assertTrue(r["boundary_eligible"])
        self.assertEqual(r["possessions"][0]["points"]["A"], 2)

    def test_unexplained_consecutive_scores_block_pace(self):
        r = reconstruct(game([event("Layup", result="made", value=2),
                              event("Three Point Jumper", clock="18:30", result="made", value=3)]))
        self.assertEqual(r["scoring"]["A"], 5)
        self.assertIn("no_consistent_event_order", r["issue_counts"])
        self.assertFalse(r["boundary_eligible"])

    def test_technical_points_credit_scorer_without_changing_owner(self):
        r = reconstruct(game([event("won Jumpball", clock="20:00"),
                              event("Commits Foul", clock="19:00", text="Player, foul technical classa;2freethrow;"),
                              event("Free Throw", "B", result="made", value=1, text="Other, freethrow 1of2 made"),
                              event("Free Throw", "B", result="made", value=1, text="Other, freethrow 2of2 made"),
                              event("Layup", clock="18:50", result="made", value=2)]))
        self.assertEqual(r["possessions"][0]["points"], {"A": 2, "B": 2})
        self.assertEqual(r["scoring"], r["allocated_scoring"])
        self.assertTrue(r["boundary_eligible"])
        self.assertEqual(len([p for p in r["possessions"] if p["period"] == 1]), 2)

    def test_own_basket_mislabeled_as_turnover_credits_opponent(self):
        r = reconstruct(game([event("won Jumpball", "B", clock="20:00"),
                              event("Turnover", "A", text="Team, 2pt wrongbasket pointsinthepaint; made")]))
        self.assertEqual(r["scoring"], {"A": 0, "B": 2})
        self.assertEqual(r["scoring"], r["allocated_scoring"])
        self.assertTrue(r["boundary_eligible"])
        self.assertIn("own_basket_observed_control", [x["code"] for x in r["repairs"]])

    def test_overtime_and_horn_do_not_create_phantom_possessions(self):
        r = reconstruct(game([event("Layup", clock="00:00", result="made", value=2),
                              event("Turnover", clock="00:00", period=2),
                              event("Layup", "B", clock="00:00", period=3, result="made", value=2)]))
        self.assertEqual(r["game_minutes"], 45)
        self.assertEqual(len(r["possessions"]), 3)
        self.assertEqual(sum(p["duration_seconds"] for p in r["possessions"]), 2700)

    def test_upstream_possession_labels_are_ignored_and_inputs_unchanged(self):
        data = game([event("Layup", result="made", value=2)])
        expected = reconstruct(data)
        for row in data:
            row.update(poss_num=-99, poss_team="WRONG", ft_trip_id=999, is_and_one=True,
                       poss_length=-10, home_running_score=999)
        before = deepcopy(data)
        self.assertEqual(expected, reconstruct(data))
        self.assertEqual(data, before)

    def test_invalid_clock_and_missing_events_do_not_pass(self):
        self.assertFalse(reconstruct([])["boundary_eligible"])
        self.assertFalse(reconstruct(game([event("Turnover", clock="99:99")]))["boundary_eligible"])

    def test_generated_coherent_games_have_known_counts_and_score_conservation(self):
        rng = random.Random(14)
        for _ in range(20):
            events = []
            for period in [1, 2]:
                for possession in range(20):
                    team = "A" if possession % 2 == 0 else "B"
                    remaining = 1200 - 10 * (possession + 1)
                    clock = f"{remaining // 60}:{remaining % 60:02}"
                    if rng.random() < .4:
                        events.append(event("Turnover", team, clock, period))
                    else:
                        events.append(event("Layup", team, clock, period, "made", 2))
                    events.append(event("Timeout", team, clock, period))
            r = reconstruct(game(events))
            self.assertTrue(r["boundary_eligible"])
            self.assertEqual(r["counts"], {"A": 22, "B": 20})
            self.assertEqual(r["scoring"], r["allocated_scoring"])
            self.assertEqual(sum(p["duration_seconds"] for p in r["possessions"]), 2400)

    def test_all_same_clock_permutations_preserve_known_count(self):
        # Three shots and two rebounds, not just an adjacent reversal.
        actions = [event("Layup", result="missed", value=2), event("Offensive Rebound"),
                   event("Layup", result="missed", value=2), event("Defensive Rebound", "B"),
                   event("Layup", "B", result="made", value=2)]
        import itertools
        for order in itertools.permutations(actions):
            r = reconstruct(game([event("won Jumpball", clock="20:00")] + list(order)))
            self.assertTrue(r["boundary_eligible"])
            self.assertEqual(r["counts"], {"A": 3, "B": 1})

    def test_extra_live_rebound_cannot_be_discarded(self):
        r = reconstruct(game([event("Layup", result="missed", value=2),
                              event("Defensive Rebound", "B"), event("Defensive Rebound", "B")]))
        self.assertFalse(r["boundary_eligible"])

    def test_search_limit_fails_closed(self):
        r = reconstruct(game([event("Turnover", "A" if i % 2 == 0 else "B") for i in range(13)]))
        self.assertIn("ordering_search_limit", r["issue_counts"])
        self.assertFalse(r["boundary_eligible"])

    def test_multiple_feasible_counts_fail_closed(self):
        r = reconstruct(game([event("won Jumpball", clock="20:00"),
                              event("Jumpball (held ball)", clock="19:00"),
                              event("Jumpball (held ball)", clock="18:00"),
                              event("Layup", clock="17:00", result="made", value=2)]))
        self.assertIn("ambiguous_possession_count", r["issue_counts"])

    def test_technical_statistical_turnover_does_not_transfer_control(self):
        r = reconstruct(game([event("won Jumpball", clock="20:00"),
                              event("Turnover", text="Player, turnover offensive"),
                              event("Commits Foul", text="Player, foul technical classa;2freethrow;"),
                              event("Free Throw", "B", result="made", value=1, text="Other, freethrow 1of2 made"),
                              event("Free Throw", "B", result="made", value=1, text="Other, freethrow 2of2 made"),
                              event("Layup", clock="18:50", result="made", value=2)]))
        self.assertTrue(r["boundary_eligible"])
        self.assertEqual(r["counts"], {"A": 2, "B": 1})
        self.assertEqual(r["possessions"][0]["points"], {"A": 2, "B": 2})
        self.assertIsNotNone(r["event_assignments"][2])

    def test_offsetting_technicals_do_not_require_fictitious_free_throws(self):
        r = reconstruct(game([event("won Jumpball", clock="20:00"),
                              event("Commits Foul", text="Player, foul technical classa;2freethrow;"),
                              event("Commits Foul", "B", text="Other, foul technical classa;2freethrow;"),
                              event("Turnover", clock="18:50")]))
        self.assertTrue(r["boundary_eligible"])

    def test_ambiguous_mixed_penalties_stay_excluded(self):
        r = reconstruct(game([event("Commits Foul", "B", text="Other, foul technical classa;2freethrow;"),
                              event("Commits Foul", "B", text="Other, foul personal shooting;2freethrow;"),
                              event("Free Throw", result="made", value=1, text="Player, freethrow 1of2 made"),
                              event("Free Throw", result="made", value=1, text="Player, freethrow 2of2 made")]))
        self.assertIn("unresolved_penalty_assignment", r["issue_counts"])

    def test_defensive_flagrant_retains_possession_after_final_ft_miss(self):
        r = reconstruct(game([event("won Jumpball", clock="20:00"),
                              event("Commits Foul", "B", text="Other, foul personal flagrant1;2freethrow;"),
                              event("Free Throw", result="made", value=1, text="Player, freethrow 1of2 made"),
                              event("Free Throw", result="missed", value=1, text="Player, freethrow 2of2 missed"),
                              event("Layup", clock="18:40", result="made", value=2)]))
        self.assertTrue(r["boundary_eligible"])
        self.assertEqual(r["possessions"][0]["points"]["A"], 3)

    def test_nullified_and_one_has_no_invented_fta_or_extra_possession(self):
        r = reconstruct(game([event("Layup", result="made", value=2),
                              event("Commits Foul", "B", clock="18:56", text="Other, foul personal shooting;1freethrow;"),
                              event("Turnover", clock="18:56", text="Teammate, turnover laneviolation"),
                              event("Layup", "B", clock="18:40", result="made", value=2)]))
        self.assertTrue(r["boundary_eligible"])
        self.assertEqual(r["event_assignments"][1], r["event_assignments"][3])
        self.assertEqual(r["scoring"], {"A": 2, "B": 2})

    def test_ft_stoppage_late_offensive_rebound_recovers_counts_only(self):
        data = game([event("Layup", clock="19:01", result="missed", value=2),
                     event("Commits Foul", "B", text="Other, foul personal shooting;2freethrow;"),
                     event("Free Throw", result="made", value=1, text="Player, freethrow 1of2 made"),
                     event("Free Throw", result="made", value=1, text="Player, freethrow 2of2 made"),
                     event("Offensive Rebound", clock="18:59"),
                     event("Layup", "B", clock="18:40", result="made", value=2)])
        before = deepcopy(data)
        r = reconstruct(data)
        self.assertEqual(data, before)
        self.assertTrue(r["boundary_eligible"])
        self.assertTrue(r["uncertain_event_clocks"])
        self.assertFalse(r["exact_event_order"])
        self.assertEqual(r["counts"], {"A": 3, "B": 1})
        data[4]["clock"] = "18:50"  # Outside the five-second FT window.
        self.assertFalse(reconstruct(data)["boundary_eligible"])

    def test_later_foul_clock_still_links_explicit_and_one(self):
        r = reconstruct(game([event("Layup", result="made", value=2),
                              event("Commits Foul", "B", clock="18:55", text="Other, foul personal shooting;1freethrow;"),
                              event("Free Throw", clock="18:55", result="made", value=1, text="Player, freethrow 1of1 made")]))
        self.assertTrue(r["boundary_eligible"])
        self.assertEqual(r["possessions"][0]["points"]["A"], 3)

    def test_horn_deadball_does_not_allow_a_second_initial_possession(self):
        r = reconstruct(game([event("Layup", clock="00:00", result="missed", value=2),
                              event("Deadball Rebound", "B", clock="00:00", text="Team, rebound defensivedeadball"),
                              event("Free Throw", clock="00:00", result="missed", value=1, text="Player, freethrow 1of1 missed"),
                              event("Offensive Rebound", clock="00:00")]))
        self.assertTrue(r["boundary_eligible"])
        self.assertEqual(r["counts"], {"A": 2, "B": 0})

    def test_loose_ball_foul_after_miss_can_award_opponent_bonus(self):
        r = reconstruct(game([event("Layup", result="missed", value=2),
                              event("Commits Foul", clock="18:58", text="Player, foul personal oneandone;"),
                              event("Free Throw", "B", clock="18:58", result="made", value=1, text="Other, freethrow 1of2 made"),
                              event("Free Throw", "B", clock="18:58", result="made", value=1, text="Other, freethrow 2of2 made")]))
        self.assertTrue(r["boundary_eligible"])
        self.assertEqual(r["counts"], {"A": 3, "B": 1})

    def test_missing_second_of_explicit_two_shot_award_is_not_one_and_one(self):
        r = reconstruct(game([event("Commits Foul", "B", text="Other, foul personal shooting;2freethrow;"),
                              event("Free Throw", result="missed", value=1, text="Player, freethrow 1of2 missed"),
                              event("Defensive Rebound", "B", clock="18:59")]))
        self.assertIn("incomplete_ft_trip", r["issue_counts"])
        self.assertFalse(r["boundary_eligible"])

    def test_rounded_horn_allows_observed_steal_and_shot_but_no_phantom_inbound(self):
        r = reconstruct(game([event("won Jumpball", clock="20:00"),
                              event("Turnover", clock="00:00"), event("Steal", "B", clock="00:00"),
                              event("Layup", "B", clock="00:00", result="made", value=2)]))
        self.assertTrue(r["boundary_eligible"])
        self.assertEqual(r["counts"], {"A": 2, "B": 1})


if __name__ == "__main__":
    unittest.main()
