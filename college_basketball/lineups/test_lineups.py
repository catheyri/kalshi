import unittest
from copy import deepcopy
from reconstruct import solve_team
from validate import check_game
from identity_bridge import infer_aliases


def fixtures(missing_out=False, late_evidence=False, invalid_clock=False):
    boxes = []
    for side, tid in [("H", 1), ("A", 2)]:
        for i in range(1, 7):
            minutes = (
                (30 if i == 1 else 10 if i == 6 else 40)
                if side == "H"
                else (40 if i <= 5 else 0)
            )
            boxes.append(
                {
                    "athlete_id": tid * 100 + i,
                    "athlete_display_name": f"{side} Player{i}",
                    "athlete_short_name": f"{side}. Player{i}",
                    "team_id": tid,
                    "starter": i <= 5,
                    "did_not_play": side == "A" and i == 6,
                    "minutes": float(minutes),
                }
            )
    raw = []

    def add(team, p, clock, kind, name):
        text = f"{name}, " + (
            "substitution in"
            if kind == "Enters Game"
            else "substitution out"
            if kind == "Leaves Game"
            else "2pt layup made"
        )
        raw.append(
            {
                "game_play_number": len(raw) + 1,
                "contest_id": "x",
                "period": p,
                "clock": clock,
                "event_type": kind,
                "event_team": team,
                "event_description": text,
                "home": "H",
                "away": "A",
                "home_espn_team_id": 1,
                "away_espn_team_id": 2,
                "player_1": name,
                "player_1_id": None,
                "event_result": "made",
                "shot_value": 2,
            }
        )

    for side in ["H", "A"]:
        for i in range(1, 6):
            add(side, 1, "19:59", "Layup", f"{side} Player{i}")
    if not missing_out:
        add("H", 1, "10:00", "Leaves Game", "H Player1")
    add("H", 1, "bad" if invalid_clock else "10:00", "Enters Game", "H Player6")
    add("H", 1, "09:59", "Layup", "H Player6")
    if late_evidence:
        for i in range(2, 6):
            add("H", 1, "09:50", "Layup", f"H Player{i}")
    for side in ["H", "A"]:
        for i in range(1, 6):
            add(side, 2, "19:59", "Layup", f"{side} Player{i}")
    schedule = {"game_id": "42", "status_period": 2}
    return raw, boxes, schedule


class LineupTests(unittest.TestCase):
    def test_exact_minutes_and_second_half_reset(self):
        raw, boxes, schedule = fixtures()
        r = check_game(raw, boxes, schedule)
        self.assertEqual(r["joint_reliable_seconds"], 2400)
        home = r["teams"][0]
        p = {p["player_id"]: p for p in home["players"]}
        self.assertEqual(p["101"]["lower_seconds"], 1800)
        self.assertEqual(p["106"]["lower_seconds"], 600)
        self.assertTrue(all(p["minutes_compatible"] for p in home["players"]))
        self.assertEqual(sum(s["duration_seconds"] for s in r["joint_stints"]), 2400)
        self.assertTrue(
            all(
                len(s["player_ids"]) == len(set(s["player_ids"])) == 5
                for s in r["stints"]
            )
        )

    def test_partial_game_survives_missing_out(self):
        raw, boxes, schedule = fixtures(missing_out=True)
        r = check_game(raw, boxes, schedule)
        self.assertEqual(r["joint_reliable_seconds"], 1800)
        ambiguous = [
            s for s in r["stints"] if s["team"] == "H" and not s["lineup_unique"]
        ]
        self.assertEqual(sum(s["duration_seconds"] for s in ambiguous), 600)
        self.assertTrue(
            any(
                s["period"] == 2 and s["eligible_for_lineup_features"]
                for s in r["stints"]
                if s["team"] == "H"
            )
        )
        h = next(t for t in r["teams"] if t["team"] == "H")
        self.assertTrue(
            any(p["upper_seconds"] > p["lower_seconds"] for p in h["players"])
        )

    def test_later_actors_resolve_incomplete_pair(self):
        raw, boxes, schedule = fixtures(missing_out=True, late_evidence=True)
        r = check_game(raw, boxes, schedule)
        self.assertEqual(r["joint_reliable_seconds"], 2400)
        self.assertTrue(
            any(
                i["code"] == "incomplete_substitution_pair"
                for t in r["teams"]
                for i in t.get("issues", [])
            )
        )

    def test_minutes_cannot_choose_ambiguous_lineup(self):
        raw, boxes, schedule = fixtures(missing_out=True)
        a = check_game(raw, boxes, schedule)
        changed = deepcopy(boxes)
        for b in changed:
            b["minutes"] = 1.0
        b = check_game(raw, changed, schedule)
        fields = [
            "period",
            "start_seconds",
            "end_seconds",
            "player_ids",
            "candidate_count",
            "certain_player_ids",
            "possible_player_ids",
        ]
        # Stint merging may differ only due minute flags, so compare reconstruction.
        ar = solve_team(raw, [x for x in boxes if x["team_id"] == 1], "H", [1, 2])
        br = solve_team(raw, [x for x in changed if x["team_id"] == 1], "H", [1, 2])
        self.assertEqual(
            [[s[k] for k in fields] for s in ar["intervals"]],
            [[s[k] for k in fields] for s in br["intervals"]],
        )
        self.assertEqual(a["joint_identified_seconds"], b["joint_identified_seconds"])
        self.assertEqual(b["joint_reliable_seconds"], 0)

    def test_provider_lineups_do_not_select_states(self):
        raw, boxes, schedule = fixtures(missing_out=True)
        a = check_game(raw, boxes, schedule)
        for row in raw:
            for side in ["home", "away"]:
                for i in range(1, 6):
                    row[f"{side}_{i}"] = "Fake Name"
        b = check_game(raw, boxes, schedule)
        self.assertEqual(a["joint_stints"], b["joint_stints"])
        self.assertFalse(b["provider_lineups_used_as_constraints"])

    def test_same_clock_substitution_order_irrelevant(self):
        raw, boxes, schedule = fixtures()
        a = check_game(raw, boxes, schedule)
        raw.reverse()
        b = check_game(raw, boxes, schedule)
        self.assertEqual(a["joint_stints"], b["joint_stints"])

    def test_invalid_sub_clock_quarantines_only_affected_half(self):
        raw, boxes, schedule = fixtures(invalid_clock=True)
        r = check_game(raw, boxes, schedule)
        h = next(t for t in r["teams"] if t["team"] == "H")
        self.assertTrue(any(i["code"] == "invalid_event_clock" for i in h["issues"]))
        self.assertEqual(r["joint_reliable_seconds"], 1200)
        self.assertTrue(
            all(
                not s["eligible_for_lineup_features"]
                for s in r["stints"]
                if s["team"] == "H" and s["period"] == 1
            )
        )

    def test_overtime_is_not_carried_from_previous_lineup(self):
        raw, boxes, schedule = fixtures()
        schedule["status_period"] = 3
        for b in boxes:
            if b["starter"]:
                b["minutes"] += 5
        for side in ["H", "A"]:
            for i in range(1, 6):
                row = deepcopy(raw[0])
                row.update(
                    game_play_number=len(raw) + 1,
                    period=3,
                    clock="04:59",
                    event_team=side,
                    event_description=f"{side} Player{i}, 2pt layup made",
                )
                raw.append(row)
        r = check_game(raw, boxes, schedule)
        self.assertEqual(r["game_seconds"], 2700)
        self.assertEqual(r["joint_reliable_seconds"], 2700)

    def test_missing_boxes_preserve_game_denominator(self):
        raw, boxes, schedule = fixtures()
        r = check_game(raw, [], schedule)
        self.assertEqual(r["game_seconds"], 2400)
        self.assertEqual(r["stints"], [])
        self.assertIn("missing_or_ambiguous_player_boxes", r["issues"])

    def test_duplicate_box_identity_rejected(self):
        raw, boxes, schedule = fixtures()
        r = check_game(raw, boxes + [boxes[0]], schedule)
        self.assertIn("duplicate_box_player_identity", r["issues"])

    def test_state_budget_never_silently_selects_lineup(self):
        raw, boxes, schedule = fixtures()
        r = solve_team(
            raw, [x for x in boxes if x["team_id"] == 1], "H", [1, 2], max_states=1
        )
        self.assertFalse(r["available"])
        self.assertIn("limit", r["reason"])


class IdentityBridgeTests(unittest.TestCase):
    def pair(self):
        raw, boxes, _ = fixtures()
        boxes = [b for b in boxes if b["team_id"] == 1]
        boxes[0]["athlete_display_name"] = "Ticket Gaines"
        boxes[0]["athlete_short_name"] = "T. Gaines"
        raw = [
            dict(
                raw[0],
                game_play_number=1,
                clock="19:00",
                event_description="Davonte Gaines, 2pt layup made",
                player_1_id="NCAA123",
            ),
            dict(
                raw[0],
                game_play_number=2,
                clock="18:00",
                event_description="Davonte Gaines, 2pt layup made",
                player_1_id="NCAA123",
            ),
        ]
        refs = [
            {
                "id": i,
                "period_number": 1,
                "clock_display_value": clock,
                "team_id": 1,
                "type_text": "LayUpShot",
                "text": "Ticket Gaines made Layup.",
                "athlete_id_1": 101,
            }
            for i, clock in [(1, "19:00"), (2, "18:00")]
        ]
        return raw, refs, boxes

    def test_two_unique_events_bridge_nickname(self):
        raw, refs, boxes = self.pair()
        b = infer_aliases(raw, refs, boxes, "H", "1")
        self.assertEqual(len(b), 1)
        self.assertEqual(b[0]["player_id"], "101")
        self.assertEqual(len(b[0]["evidence"]), 2)

    def test_one_event_is_insufficient(self):
        raw, refs, boxes = self.pair()
        self.assertEqual(infer_aliases(raw[:1], refs, boxes, "H", "1"), [])

    def test_wrong_roster_name_cannot_be_bridged_by_id_alone(self):
        raw, refs, boxes = self.pair()
        boxes[0]["athlete_display_name"] = "Different Player"
        boxes[0]["athlete_short_name"] = "D. Player"
        self.assertEqual(infer_aliases(raw, refs, boxes, "H", "1"), [])

    def test_duplicate_signature_does_not_prove_identity(self):
        raw, refs, boxes = self.pair()
        refs.append(deepcopy(refs[0]))
        self.assertEqual(infer_aliases(raw, refs, boxes, "H", "1"), [])


if __name__ == "__main__":
    unittest.main()
