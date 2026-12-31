import unittest
from rules import *
from replay import Prefix, normalized, foul_info
from simulator import market_probabilities, run_paths


def state(**kw):
    d = dict(
        period=2,
        remaining=45.0,
        score=[70, 68],
        possession=0,
        shot_clock=13.0,
        team_fouls=[4, 6],
        arrow=1,
    )
    d.update(kw)
    return LiveState(**d).array()


def event(eid, kind, side=0, text="", result=None, value=None, r=45, p=2):
    d = dict(
        game_play_number=eid,
        event_type=kind,
        event_team=["H", "A"][side],
        home="H",
        away="A",
        event_description=text,
        event_result=result,
        shot_value=value,
        period=p,
        clock=f"{int(r)//60:02}:{r%60:04.1f}",
        player_1_id="7",
    )
    return normalized(d)


class RulesTests(unittest.TestCase):
    def test_seventh_is_one_and_one(self):
        s = state()
        foul(s, 1)
        self.assertEqual(s[FA], 7)
        self.assertEqual(s[FTN], 2)
        self.assertEqual(s[FTONE], 1)
        before = s[R]
        free_throw(s, False)
        self.assertEqual(s[PH], REBOUND)
        self.assertEqual(s[FTN], 0)
        self.assertEqual(s[R], before)

    def test_front_end_make_earns_second(self):
        s = state()
        foul(s, 1)
        free_throw(s, True)
        self.assertEqual(s[FTN], 1)
        self.assertEqual(s[H], 71)
        free_throw(s, True)
        self.assertEqual(s[H], 72)
        self.assertEqual(s[O], 1)

    def test_tenth_two_shots_even_after_miss(self):
        s = state(team_fouls=[4, 9])
        foul(s, 1)
        free_throw(s, False)
        self.assertEqual(s[FTN], 1)
        self.assertEqual(s[PH], FREE_THROW)

    def test_shooting_three_before_bonus(self):
        s = state(team_fouls=[0, 0])
        foul(s, 1, SHOOT3, 3)
        self.assertEqual(s[FTN], 3)
        self.assertEqual(s[FTONE], 0)

    def test_offensive_foul_has_no_bonus_shots(self):
        s = state(team_fouls=[10, 10])
        foul(s, 0, OFFENSIVE, 2, False)
        self.assertEqual(s[PH], INBOUND)
        self.assertEqual(s[O], 1)
        self.assertEqual(s[SC], 30)

    def test_below_bonus_frontcourt_reset(self):
        s = state(team_fouls=[0, 0])
        foul(s, 1)
        self.assertEqual(s[SC], 20)
        self.assertEqual(s[O], 0)
        s = state(team_fouls=[0, 0], shot_clock=25)
        foul(s, 1)
        self.assertEqual(s[SC], 25)

    def test_backcourt_foul_full_reset(self):
        s = state(team_fouls=[0, 0])
        foul(s, 1, COMMON, 2, False)
        self.assertEqual(s[SC], 30)

    def test_rim_rebound_reset(self):
        s = state()
        shot(s, 2, False, True)
        rebound(s, 0)
        self.assertEqual(s[SC], 20)
        shot(s, 2, False, True)
        rebound(s, 1)
        self.assertEqual(s[SC], 30)

    def test_airball_offensive_rebound_preserves_clock(self):
        s = state()
        shot(s, 3, False, False)
        rebound(s, 0)
        self.assertEqual(s[SC], 13)

    def test_and_one_single_trip(self):
        s = state()
        shot(s, 2, True, True, True)
        self.assertEqual(s[H], 72)
        self.assertEqual(s[FTN], 1)
        self.assertEqual(s[FA], 7)
        free_throw(s, False)
        self.assertEqual(s[PH], REBOUND)

    def test_technical_resumes_previous_owner(self):
        s = state()
        special_foul(s, 0, 2, True, False)
        free_throw(s, True)
        free_throw(s, True)
        self.assertEqual(s[A], 70)
        self.assertEqual(s[O], 0)
        self.assertEqual(s[SC], 13)

    def test_class_b_does_not_count_in_bonus(self):
        s = state()
        special_foul(s, 1, 1, False, False)
        self.assertEqual(s[FA], 6)

    def test_flagrant_retained_ball_after_missed_ft(self):
        s = state()
        special_foul(s, 1, 2, True, True)
        free_throw(s, False)
        free_throw(s, False)
        self.assertEqual(s[O], 0)
        self.assertEqual(s[PH], INBOUND)
        self.assertEqual(s[SC], 20)

    def test_ft_at_horn_before_overtime(self):
        s = state(remaining=0, score=[68, 70])
        award_ft(s, 0, 2)
        end_period(s)
        self.assertEqual(s[P], 2)
        free_throw(s, True)
        free_throw(s, True)
        end_period(s, 1)
        self.assertEqual(s[P], 3)
        self.assertEqual(s[R], 300)

    def test_ot_keeps_bonus_and_uses_jump(self):
        s = state(remaining=0, score=[70, 70], team_fouls=[8, 10])
        end_period(s, 1)
        self.assertEqual(list(s[FH : FA + 1]), [8, 10])
        self.assertEqual(s[O], 1)
        self.assertEqual(s[AR], 0)
        s[R] = 0
        end_period(s, 0)
        self.assertEqual(s[P], 4)

    def test_halftime_resets_fouls_and_uses_arrow(self):
        s = state(period=1, remaining=0)
        end_period(s)
        self.assertEqual(s[P], 2)
        self.assertEqual(s[O], 1)
        self.assertEqual(s[FA], 0)

    def test_basket_clock_rule(self):
        s = state(remaining=59.9)
        shot(s, 2, True)
        self.assertFalse(s[RUN])
        s = state(remaining=60.0)
        shot(s, 2, True)
        self.assertTrue(s[RUN])
        s = state(period=1)
        shot(s, 2, True)
        self.assertTrue(s[RUN])

    def test_timeout_preserves_possession_shotclock(self):
        s = state()
        timeout(s, 0)
        self.assertEqual(s[SC], 13)
        self.assertEqual(s[O], 0)
        self.assertEqual(s[TOH], 2)

    def test_held_ball_arrow(self):
        s = state()
        held_ball(s, False)
        self.assertEqual(s[O], 1)
        self.assertEqual(s[AR], 0)
        self.assertEqual(s[SC], 30)

    def test_terminal_winner_no_overtime(self):
        s = state(remaining=0)
        end_period(s)
        self.assertEqual(s[PH], FINAL)

    def test_input_rejections(self):
        for d in [
            dict(shot_clock=31),
            dict(remaining=-1),
            dict(score=[1.2, 3]),
            dict(possession=None),
            dict(team_fouls=[1, -1]),
            dict(phase="free_throw"),
        ]:
            with self.assertRaises(ValueError):
                state(**d)

    def test_push_probabilities(self):
        x = np.array([[70, 67], [70, 66], [70, 68]])
        m = market_probabilities(x, 137, -3)
        self.assertEqual(m["spread"]["push"], 1 / 3)
        self.assertEqual(m["total"]["push"], 1 / 3)


class PrefixTests(unittest.TestCase):
    def test_pending_ft_prefix(self):
        p = Prefix(2025)
        foul_e = event(1, "Commits Foul", 1, "P, foul personal shooting;2freethrow;")
        f1 = event(2, "Free Throw", 0, "S, free throw 1of2 made", "made", 1)
        f2 = event(3, "Free Throw", 0, "S, free throw 2of2 missed", "missed", 1)
        found, _ = p.consume([foul_e, f1, f2])
        pending = [s for s in found if s["snapshot_kind"] == "pending_ft"]
        self.assertEqual(len(pending), 2)
        self.assertEqual(pending[0]["score"], [0, 0])
        self.assertEqual(pending[1]["score"], [1, 0])
        self.assertEqual(pending[0]["observed_box"][0][1], 0)
        self.assertEqual(pending[0]["observed_box"][0][4], 0)
        self.assertEqual(pending[1]["pending_ft"]["remaining"], 1)

    def test_future_outcome_does_not_change_prior_state(self):
        first = event(1, "Layup", 0, "P, 2pt layup made", "made", 2, r=50)
        a = Prefix(2025)
        b = Prefix(2025)
        sa, _ = a.consume([first])
        sb, _ = b.consume([first])
        b.consume([event(2, "Layup", 1, "Q, 2pt layup missed", "missed", 2, r=45)])
        self.assertEqual(sa, sb)

    def test_ambiguity_recovers_at_defensive_rebound(self):
        p = Prefix(2025)
        p.consume([event(1, "Free Throw", 0, "S, free throw 1of2 made", "made", 1)])
        self.assertIsNone(p.owner)
        found, _ = p.consume(
            [event(2, "Defensive Rebound", 1, "Q, rebound defensive", r=44)]
        )
        self.assertEqual(found[-1]["possession"], 1)
        self.assertFalse(found[-1]["shot_clock_uncertain"])

    def test_class_b_text(self):
        self.assertFalse(foul_info("Team, foul technical classb;1freethrow;")["counts"])
        self.assertTrue(
            foul_info("Team, foul coachTechnical classa;2freethrow;")["counts"]
        )

    def test_current_ft_result_is_not_a_feature(self):
        foul_e = event(1, "Commits Foul", 1, "P, foul personal shooting;2freethrow;")
        a = Prefix(2025)
        b = Prefix(2025)
        x, _ = a.consume(
            [foul_e, event(2, "Free Throw", 0, "S, free throw 1of2 made", "made", 1)]
        )
        y, _ = b.consume(
            [
                foul_e,
                event(2, "Free Throw", 0, "S, free throw 1of2 missed", "missed", 1),
            ]
        )
        self.assertEqual(x[0], y[0])


class PathTests(unittest.TestCase):
    def run_fixed(self, s, queue=np.empty((0, 7))):
        hz = np.zeros((7, 9, 6, 9))
        hz[:, :, :, 0] = 0.9
        hz[:, :, :, 1] = 0.1
        p = np.ones((7, 9, 2)) * 0.5
        return run_paths(
            s,
            100,
            123,
            hz,
            p,
            np.zeros_like(p),
            np.ones_like(p) * 1.05,
            70.0,
            np.array([1.05, 1.05]),
            np.array([0.72, 0.72]),
            np.array([0.28, 0.14]),
            np.array([1.5, 0.3]),
            70.0,
            0.0,
            False,
            False,
            0.0,
            np.array([20.0, 30.0]),
            queue,
        )

    def test_queued_penalties_at_horn_finish_before_ot(self):
        s = state(remaining=0, score=[0, 1])
        award_ft(s, 0, 1, False, 0, 20, INBOUND, 1.0)
        q = np.array([[0, 1, False, -1, 30, 1.0, 0.0]])
        reg, final, stats = self.run_fixed(s, q)
        np.testing.assert_array_equal(final, np.tile([2.0, 1.0], (100, 1)))
        self.assertTrue(np.all(stats[:, 4] == 0))

    def test_seed_and_score_conservation(self):
        s = state(remaining=10)
        r, a, st = self.run_fixed(s)
        r2, b, st2 = self.run_fixed(s)
        np.testing.assert_array_equal(a, b)
        self.assertTrue(np.all(a >= s[H : A + 1]))
        self.assertTrue(np.all(a[:, 0] != a[:, 1]))

    def test_repeated_overtime_terminates(self):
        s = state(remaining=0, score=[70, 70], team_fouls=[9, 10])
        reg, final, stats = self.run_fixed(s)
        self.assertTrue(np.all(stats[:, 4] >= 1))
        self.assertTrue(np.all(final[:, 0] != final[:, 1]))


if __name__ == "__main__":
    unittest.main()
