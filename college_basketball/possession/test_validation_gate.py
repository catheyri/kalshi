import unittest
from unittest.mock import patch
from copy import deepcopy

from test_reconstruct import event, game
from validate import check_game
from reconstruct import reconstruct


def fixture():
    raw = game([event("Layup", result="made", value=2)])
    for row in raw:
        row["contest_id"] = "test"
        row["home_espn_team_id"], row["away_espn_team_id"] = "1", "2"
    boxes = []
    for side, tid, score in [("home", 1, 2), ("away", 2, 0)]:
        home = side == "home"
        boxes.append({"team_home_away": side, "team_id": tid, "team_score": score,
                      "team_display_name": "A" if home else "B", "field_goals_attempted": int(home),
                      "field_goals_made": int(home), "three_point_field_goals_attempted": 0,
                      "three_point_field_goals_made": 0, "free_throws_attempted": 0, "free_throws_made": 0,
                      "offensive_rebounds": 0, "total_turnovers": int(home), "assists": 0})
    return {"ncaa_pbp": raw, "ncaa_possessions": [], "ncaa_team_box": [], "espn_pbp": [],
            "espn_team_box": boxes, "espn_schedule": [{"status_type_completed": True, "status_period": 2,
                                                       "home_id": 1, "away_id": 2,
                                                       "home_score": 2, "away_score": 0}]}


class GateTests(unittest.TestCase):
    def test_native_rebound_interval_requires_complete_graph_and_live_rebounds(self):
        tables = fixture()
        for box in tables['espn_team_box']:
            box['defensive_rebounds'] = 0
        result = reconstruct(tables['ncaa_pbp'])
        result['repairs'].append({'code': 'cross_source_rebound_interval', 'event_ids': [], 'detail': 'Gate fixture'})
        with patch('validate.reconstruct', return_value=result):
            self.assertTrue(check_game(tables)[1]['eligible_for_pace'])
            bad = deepcopy(tables)
            bad['espn_team_box'][0]['defensive_rebounds'] = 1
            q = check_game(bad)[1]
            self.assertFalse(q['eligible_for_pace'])
            self.assertIn('native_rebound_box_mismatch', q['blockers'])
            result.update(ordering_status='count_certified', count_certificate={'eligible': True},
                          period_count_proof=[(1, 1), (1, 0)])
            q = check_game(tables)[1]
            self.assertFalse(q['eligible_for_pace'])
            self.assertIn('native_rebound_interval_requires_complete_graph', q['blockers'])
            self.assertIsNone(q['pace_per_40'])

    def test_isolated_ft_requires_full_graph_exact_issue_identity_and_all_core(self):
        tables = fixture()
        result = reconstruct(tables['ncaa_pbp'])
        result['ordering_status'] = 'count_invariant'
        result['issues'] = [{'code': 'incomplete_ft_trip', 'event_ids': [10], 'detail': None}]
        proof = {'code': 'isolated_made_ft_count_evidence', 'event_ids': [10, 11], 'detail': {
            'candidate_ft_ids': [10], 'requires_full_graph': True,
            'requires_external_all_core': True, 'numbering_status': 'unresolved'}}
        with patch('validate.reconstruct', return_value=result):
            self.assertFalse(check_game(tables)[1]['eligible_for_pace'])
            result['repairs'].append(proof)
            q = check_game(tables)[1]
            self.assertTrue(q['eligible_for_pace'])
            self.assertIn('isolated_ft_numbering_unresolved_terminal_count_qualified', q['warnings'])
            self.assertEqual(result['issues'][0]['code'], 'incomplete_ft_trip')
            for field in ['free_throws_attempted', 'free_throws_made', 'field_goals_attempted', 'total_turnovers']:
                bad = deepcopy(tables)
                bad['espn_team_box'][0][field] += 1
                self.assertFalse(check_game(bad)[1]['eligible_for_pace'], field)
            result['issues'][0]['event_ids'] = [12]
            self.assertFalse(check_game(tables)[1]['eligible_for_pace'])
            result['issues'][0]['event_ids'] = [10]
            result['ordering_status'] = 'unresolved'
            self.assertFalse(check_game(tables)[1]['eligible_for_pace'])
            result['ordering_status'] = 'count_certified'
            result['count_certificate'] = {'eligible': True}
            result['period_count_proof'] = [(1, 1), (1, 0)]
            q = check_game(tables)[1]
            self.assertFalse(q['eligible_for_pace'])
            self.assertIn('isolated_ft_requires_complete_graph', q['blockers'])

    def test_unadministered_technical_to_needs_named_full_graph_proof(self):
        tables = fixture()
        result = reconstruct(tables['ncaa_pbp'])
        result['ordering_status'] = 'count_invariant'
        result['issues'] = [{'code': 'unadministered_ordinary_technical_marker', 'event_ids': [10], 'detail': {
            'requires_external_fta_reconciliation': True, 'requires_external_ftm_reconciliation': True,
            'requires_external_score_reconciliation': True, 'requires_full_graph_control_proof': True,
            'associated_turnover_ids': [11]}}]
        with patch('validate.reconstruct', return_value=result):
            self.assertFalse(check_game(tables)[1]['eligible_for_pace'])
            result['repairs'].append({'code': 'technical_turnover_observed_control_alternative', 'event_ids': [11], 'detail': 'Missing marker identity'})
            self.assertFalse(check_game(tables)[1]['eligible_for_pace'])
            result['repairs'][-1]['event_ids'] = [10, 11]
            self.assertTrue(check_game(tables)[1]['eligible_for_pace'])
            result['ordering_status'] = 'count_certified'
            result['count_certificate'] = {'eligible': True}
            result['period_count_proof'] = [(1, 1), (1, 0)]
            q = check_game(tables)[1]
            self.assertFalse(q['eligible_for_pace'])
            self.assertIn('technical_turnover_requires_complete_graph', q['blockers'])

    def test_held_control_retention_requires_steals_and_rebounds(self):
        tables = fixture()
        for box in tables['espn_team_box']:
            box.update(defensive_rebounds=0, steals=0)
        result = reconstruct(tables['ncaa_pbp'])
        result['repairs'].append({'code': 'named_control_held_retention_requires_stat_match', 'event_ids': [], 'detail': 'Gate fixture'})
        with patch('validate.reconstruct', return_value=result):
            self.assertTrue(check_game(tables)[1]['eligible_for_pace'])
            for field in ['steals', 'offensive_rebounds', 'defensive_rebounds']:
                bad = deepcopy(tables)
                bad['espn_team_box'][0][field] = 1
                q = check_game(bad)[1]
                self.assertFalse(q['eligible_for_pace'])
                self.assertIn('held_control_box_mismatch', q['blockers'])

    def test_rebound_foul_award_requires_external_rebound_reconciliation(self):
        for code in ['same_clock_rebound_before_nonshooting_award', 'made_bonus_rebound_before_foul_award', 'named_rebound_ordinary_foul_control']:
            tables = fixture()
            for box in tables['espn_team_box']:
                box['defensive_rebounds'] = 0
            result = reconstruct(tables['ncaa_pbp'])
            result['repairs'].append({'code': code, 'event_ids': [], 'detail': 'Gate fixture'})
            with patch('validate.reconstruct', return_value=result):
                self.assertTrue(check_game(tables)[1]['eligible_for_pace'])
                tables['espn_team_box'][0]['defensive_rebounds'] = 1
                quality = check_game(tables)[1]
                self.assertFalse(quality['eligible_for_pace'])
                self.assertIn('rebound_foul_box_mismatch', quality['blockers'])

    def test_held_rebound_award_requires_external_rebound_reconciliation(self):
        tables = fixture()
        for box in tables['espn_team_box']:
            box['defensive_rebounds'] = 0
        result = reconstruct(tables['ncaa_pbp'])
        result['repairs'].append({'code': 'named_rebound_identifies_simultaneous_held_award', 'event_ids': [], 'detail': 'Gate fixture'})
        with patch('validate.reconstruct', return_value=result):
            self.assertTrue(check_game(tables)[1]['eligible_for_pace'])
            tables['espn_team_box'][0]['defensive_rebounds'] = 1
            quality = check_game(tables)[1]
            self.assertFalse(quality['eligible_for_pace'])
            self.assertIn('held_rebound_box_mismatch', quality['blockers'])

    def test_count_certificate_requires_rebounds_and_cannot_bypass_other_boxes(self):
        tables = fixture()
        for b in tables['espn_team_box']:
            b['defensive_rebounds'] = 0
        result = reconstruct(tables['ncaa_pbp'])
        result.update(count_certificate={'eligible': True, 'requires_live_rebound_box_match': True},
                      ordering_status='count_certified', diagnostic_possession_rows=True,
                      boundary_eligible=False, exact_event_order=False)
        with patch('validate.reconstruct', return_value=result):
            self.assertTrue(check_game(tables)[1]['eligible_for_pace'])
            for field, value, blocker in [('defensive_rebounds', 1, 'ledger_rebound_box_mismatch'),
                                           ('free_throws_attempted', 1, 'box_stat_mismatch'),
                                           ('team_score', 3, 'score_mismatch')]:
                bad = deepcopy(tables)
                bad['espn_team_box'][0][field] = value
                quality = check_game(bad)[1]
                self.assertFalse(quality['eligible_for_pace'])
                self.assertIn(blocker, quality['blockers'])
                self.assertIsNone(quality['pace_per_40'])

    def test_one_conflicting_provider_is_warning_with_independent_agreement(self):
        tables = fixture()
        tables['ncaa_possessions'] = [{'poss_team': team, 'pts': 2 if team=='A' and i==0 else 0, 'period': 1 + i % 2} for team in ['A', 'B'] for i in range(10)]
        tables['espn_pbp'] = [{'offense_team_id': 1, 'possession_number': 1, 'period_number': 1},
                              {'offense_team_id': 1, 'possession_number': 2, 'period_number': 2},
                              {'offense_team_id': 2, 'possession_number': 3, 'period_number': 1}, {'offense_team_id': 2, 'possession_number': 4, 'period_number': 2}]
        tables['espn_pbp'][0].update(scoring_play=True, score_value=2)
        quality = check_game(tables)[1]
        self.assertTrue(quality['eligible_for_pace'])
        self.assertIn('large_ncaa_provider_possessions_gap', quality['warnings'])
        tables['espn_pbp'] = [{'offense_team_id': t, 'possession_number': i, 'period_number': 1 + i % 2} for t in [1, 2] for i in range(10)]
        tables['espn_pbp'][0].update(scoring_play=True, score_value=2)
        self.assertIn('large_provider_count_gap', check_game(tables)[1]['blockers'])

    def test_clean_game_has_pace_and_complete_duration(self):
        _, quality = check_game(fixture())
        self.assertTrue(quality["eligible_for_pace"])
        self.assertIsNotNone(quality["pace_per_40"])
        self.assertEqual(quality["duration_coverage_seconds"], 2400)

    def test_score_mismatch_withholds_pace(self):
        tables = fixture()
        tables["espn_team_box"][0]["team_score"] = 3
        _, quality = check_game(tables)
        self.assertFalse(quality["eligible_for_pace"])
        self.assertIsNone(quality["pace_per_40"])
        self.assertIn("score_mismatch", quality["blockers"])

    def test_missing_period_metadata_and_boxes_fail_closed(self):
        tables = fixture()
        tables["espn_schedule"][0]["status_period"] = None
        self.assertIn("period_count_disagreement", check_game(tables)[1]["blockers"])
        tables["espn_team_box"] = []
        self.assertFalse(check_game(tables)[1]["eligible_for_pace"])

    def test_missing_missed_shot_not_hidden_by_correct_score(self):
        tables = fixture()
        tables["espn_team_box"][0]["field_goals_attempted"] = 2
        quality = check_game(tables)[1]
        self.assertFalse(quality["eligible_for_pace"])
        self.assertIn("box_stat_mismatch", quality["blockers"])

    def test_neutral_site_reversed_roles_match_by_team_id(self):
        tables = fixture()
        for box in tables["espn_team_box"]:
            box["team_home_away"] = "away" if box["team_id"] == 1 else "home"
        tables["espn_schedule"][0].update(home_id=2, away_id=1, home_score=0, away_score=2)
        quality = check_game(tables)[1]
        self.assertTrue(quality["eligible_for_pace"])
        self.assertTrue(quality["source_home_away_reversed"])
        self.assertTrue(quality["teams"]["home"]["score_match"])

    def test_unmapped_opponent_uses_only_unique_remaining_box(self):
        tables = fixture()
        for row in tables["ncaa_pbp"]:
            row["away_espn_team_id"] = None
        self.assertTrue(check_game(tables)[1]["eligible_for_pace"])
        for row in tables["ncaa_pbp"]:
            row["home_espn_team_id"] = None
        self.assertIn("unresolved_team_identity", check_game(tables)[1]["blockers"])


if __name__ == "__main__":
    unittest.main()
