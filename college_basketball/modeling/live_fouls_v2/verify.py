from config import *
from candidate import FoulSimulator
from extract import recover
from replay import foul_info
from rules import *
import copy


def main():
    verify_frozen()
    states = read(DATA / "states.json")
    assert all(
        all(isinstance(v, (float, int)) for v in s["actual_h1_moments"])
        for s in states
        if "actual_h1_moments" in s
    )
    chosen = [
        next(s for s in states if s["season"] == 2025 and s["snapshot_kind"] == k)
        for k in ["halftime", "pending_ft", "anchor", "first_half_5min"]
    ]
    model = FoulSimulator("development", IDENTITY, repaired=False)
    base = LiveSimulator("development")
    base.bundle["in_game_efficiency_prior_possessions"] = 0
    checks = []
    for s in chosen:
        f = features(s)
        a = base.draws(f, 1024, 12345)
        b = model.draws(f, 1024, 12345)
        for x, y in zip(a[:2], b[:2]):
            np.testing.assert_array_equal(x, y)
        np.testing.assert_array_equal(a[2], b[2][:, :7])
        without = {k: v for k, v in f.items() if k != "observed_box"}
        np.testing.assert_array_equal(model.inputs(f)[2], model.inputs(without)[2])
        checks.append("identity replay and disabled efficiency: " + s["snapshot_kind"])
    for n in [5, 6, 8, 9]:
        s = LiveState(
            period=2,
            remaining=600.0,
            score=[30, 30],
            possession=0,
            shot_clock=12.0,
            team_fouls=[0, n],
        ).array()
        foul(s, 1, COMMON)
        assert s[FA] == n + 1
        if n == 5:
            assert s[PH] == INBOUND and s[SC] == 20
        else:
            assert s[PH] == FREE_THROW and s[FTN] == 2 and bool(s[FTONE]) == (n < 9)
        if n == 6:
            free_throw(s, False)
            assert s[FTH] == 1 and s[PH] == REBOUND
        if n == 9:
            free_throw(s, False)
            assert s[PH] == FREE_THROW and s[FTN] == 1
    checks.append(
        "sixth/seventh/ninth/tenth foul bonus thresholds and missed front end"
    )
    s = LiveState(
        period=2,
        remaining=30.0,
        score=[70, 70],
        possession=0,
        shot_clock=20.0,
        team_fouls=[9, 10],
    ).array()
    foul(s, 0, OFFENSIVE, frontcourt=False)
    assert s[FH] == 10 and s[PH] == INBOUND and s[O] == 1 and s[SC] == 30
    foul(s, 0, SHOOT3, value=3)
    assert s[FTN] == 3 and s[PH] == FREE_THROW
    checks.append("offensive foul counts toward bonus without FT; three-shot foul")
    for period in [1, 2]:
        s = LiveState(
            period=period,
            remaining=0.0,
            score=[70, 70],
            possession=0,
            shot_clock=20.0,
            team_fouls=[9, 10],
        ).array()
        end_period(s)
        assert list(s[FH : FA + 1]) == ([0, 0] if period == 1 else [9, 10])
        assert s[P] == period + 1
    checks.append("halftime foul reset and overtime carry")
    prior = dict(
        period=1,
        remaining=600.0,
        possession=0,
        score=[30, 29],
        phase="live",
        clock_running=True,
        shot_clock_uncertain=True,
        shot_clock_options=[20.0, 30.0],
        shot_clock=20.0,
    )
    g = dict(season=2024, ppp_prior=[1.05, 1.05], pace_prior=70.0)
    f = dict(
        kind="Commits Foul",
        foul=foul_info("offensive"),
        side=0,
        player="a",
        period=1,
        remaining=590.0,
        value=None,
        result=None,
    )
    t = dict(f, kind="Turnover", foul=None)
    eps = recover(prior, [f, t], g)
    assert (
        len(eps) == 2
        and sum(e[12] for e in eps) == 1
        and all(e[6] == OFFENSIVE for e in eps)
    )
    f2, t2 = dict(f, remaining=575.0), dict(t, remaining=575.0)
    eps = recover(prior, [f2, t2], g)
    assert len(eps) == 1 and eps[0][4] == 30 and eps[0][12] == 1
    assert not recover(prior, [f, dict(t, player="b")], g)
    assert not recover(prior, [dict(f, side=1), dict(t, side=1)], g)
    assert not recover(prior, [dict(f, period=2), dict(t, period=2)], g)
    checks.append(
        "paired foul/turnover, weight conservation, legal clock filtering and ambiguity rejection"
    )
    for tag in ["development", "frozen"]:
        z = np.load(DATA / (tag + ".npz"))
        assert np.min(z["hazards"]) >= 0
        np.testing.assert_allclose(z["hazards"].sum(axis=-1), 1, atol=1e-12)
    train = np.load(DATA / "added_episodes.npz")["episodes"]
    assert set(train[:, 0]) == {2024.0, 2025.0}
    checks.append("normalized hazards and no 2026 transition training")
    before = [s for s in states if s["season"] == 2026 and s["scope"] != "fresh"]
    fresh = [s for s in states if s["scope"] == "fresh"]
    assert not {s["game_id"] for s in before} & {s["game_id"] for s in fresh}
    checks.append("fresh sample disjoint from previous random and tied-late games")
    verify_frozen()
    write(
        OUT / "verification.json",
        dict(created_at_utc=now(), checks=checks, defaults_changed=False),
    )
    print("PASS", len(checks), "verification groups", flush=True)


if __name__ == "__main__":
    main()
