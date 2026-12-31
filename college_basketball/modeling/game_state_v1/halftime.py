"""Historical halftime pace/PPP update with fixed state features and year separation."""
from support import *
from scipy import stats

BASE_NAMES = [
    "intercept",
    "first_half_pace_surprise_per5",
    "pregame_pace_per10",
    "pregame_absolute_margin_per10",
    "home_ppp_surprise_per_point2",
    "away_ppp_surprise_per_point2",
]
STATE_NAMES = [
    "absolute_halftime_margin_per10",
    "margin_over10_per10",
    "margin_over20_per10",
    "signed_halftime_margin_per10",
]


def design(pace, ppp, h1pace, h1points, h1poss, state=True):
    pace = np.asarray(pace)
    ppp = np.asarray(ppp)
    h1points = np.asarray(h1points)
    h1poss = np.asarray(h1poss)
    expectedmargin = pace * (ppp[:, 0] - ppp[:, 1])
    margin = h1points[:, 0] - h1points[:, 1]
    x = np.column_stack(
        [
            np.ones(len(pace)),
            (h1pace - pace / 2) / 5,
            (pace - 70) / 10,
            abs(expectedmargin) / 10,
            (h1points[:, 0] / h1poss[:, 0] - ppp[:, 0]) / 0.2,
            (h1points[:, 1] / h1poss[:, 1] - ppp[:, 1]) / 0.2,
        ]
    )
    if state:
        x = np.column_stack(
            [
                x,
                abs(margin) / 10,
                np.maximum(0, abs(margin) - 10) / 10,
                np.maximum(0, abs(margin) - 20) / 10,
                margin / 10,
            ]
        )
    return x


def fit(x, y):
    return np.linalg.solve(x.T @ x + 50 * np.eye(x.shape[1]), x.T @ y)


def metrics(y, pred):
    e = pred - y
    return {
        "mae": float(abs(e).mean()),
        "bias": float(e.mean()),
        "rmse": float(np.sqrt((e * e).mean())),
    }


def main():
    panel, _ = load_panel()
    z = np.load(ROOT / "data/modeling/combined_v1/inputs.npz")
    mask = np.array(
        [
            primary(g)
            and all(
                g[s + "_poss" + str(h)] is not None
                and g[s + "_poss" + str(h)] > 0
                and g[s + "_points" + str(h)] is not None
                for s in ["home", "away"]
                for h in [1, 2]
            )
            for g in panel
        ]
    )
    rows = [g for g, m in zip(panel, mask) if m]
    pace = z["pace_richer"][mask]
    ppp = z["ppp_hybrid"][mask]
    h1pace = np.array([g["half1"] for g in rows])
    h2pace = np.array([g["half2"] for g in rows])
    h1points = np.array([[g[s + "_points1"] for s in ["home", "away"]] for g in rows])
    h1poss = np.array([[g[s + "_poss1"] for s in ["home", "away"]] for g in rows])
    h2points = np.array([[g[s + "_points2"] for s in ["home", "away"]] for g in rows])
    h2poss = np.array([[g[s + "_poss2"] for s in ["home", "away"]] for g in rows])
    y = np.column_stack([(h2pace - pace / 2) / 5, (h2points / h2poss - ppp) / 0.2])
    x0 = design(pace, ppp, h1pace, h1points, h1poss, False)
    x = design(pace, ppp, h1pace, h1points, h1poss)
    train = np.array([g["season"] == 2025 for g in rows])
    test = ~train
    b0 = fit(x0[train], y[train])
    b = fit(x[train], y[train])
    # Strictly chronological within-2025 calibration residuals; fixed ridge and
    # model features. Test year is never used to fit the halftime adjustment.
    days = np.array([g["day"] for g in rows])
    cal = []
    caldays = []
    for week in np.unique((days[train] + 3) // 7):
        tr = train & (days <= week * 7 - 5)
        te = train & (((days + 3) // 7) == week)
        if tr.sum() < 500:
            continue
        beta = fit(x[tr], y[tr])
        cal.extend((y[te] - x[te] @ beta).tolist())
        caldays.extend(days[te].tolist())
    candidates = {
        "pregame": np.zeros_like(y),
        "halftime_observations": x0 @ b0,
        "halftime_state": x @ b,
    }
    report = {
        "created_at_utc": now(),
        "training_season": 2025,
        "evaluation_season": 2026,
        "historical_development_only": True,
        "primary_games": int(test.sum()),
        "calibration_games": len(cal),
        "models": {},
        "slices": {},
        "default_changed": False,
    }
    ht = abs(h1points[:, 0] - h1points[:, 1])
    predictions = {}
    for name, delta in candidates.items():
        n = np.maximum(1, pace / 2 + 5 * delta[:, 0])
        eff = np.maximum(0.05, ppp + 0.2 * delta[:, 1:])
        pts = n[:, None] * eff
        predictions[name] = (n, eff, pts)
        report["models"][name] = {
            "pace": metrics(h2pace[test], n[test]),
            "home_ppp": metrics((h2points / h2poss)[test, 0], eff[test, 0]),
            "away_ppp": metrics((h2points / h2poss)[test, 1], eff[test, 1]),
            "second_half_total": metrics(
                h2points[test].sum(axis=1), pts[test].sum(axis=1)
            ),
            "second_half_margin": metrics(
                h2points[test, 0] - h2points[test, 1], pts[test, 0] - pts[test, 1]
            ),
        }
    for name, lo, hi in [
        ("0-5", 0, 6),
        ("6-10", 6, 11),
        ("11-19", 11, 20),
        ("20-29", 20, 30),
        ("30+", 30, 1000),
    ]:
        m = test & (ht >= lo) & (ht < hi)
        count = int(m.sum())
        if not count:
            continue
        sign = np.where(h1points[:, 0] >= h1points[:, 1], 0, 1)
        lead = np.array(
            [h2points[i, sign[i]] / h2poss[i, sign[i]] for i in range(len(rows))]
        )
        trail = np.array(
            [
                h2points[i, 1 - sign[i]] / h2poss[i, 1 - sign[i]]
                for i in range(len(rows))
            ]
        )
        report["slices"][name] = {
            "games": count,
            "half1_possessions": float(h1pace[m].mean()),
            "half2_possessions": float(h2pace[m].mean()),
            "half2_minus_half1": float((h2pace[m] - h1pace[m]).mean()),
            "half2_minus_pregame_half": float((h2pace[m] - pace[m] / 2).mean()),
            "leading_team_second_half_ppp": float(lead[m].mean()),
            "trailing_team_second_half_ppp": float(trail[m].mean()),
            "pace_mae": {
                n: metrics(h2pace[m], v[0][m])["mae"] for n, v in predictions.items()
            },
        }
    # Predictive conditional contrast; not a causal strategy effect.
    report["pace_state_coefficients"] = dict(
        zip(STATE_NAMES, (b[len(BASE_NAMES) :, 0] * 5).tolist())
    )
    bundle = {
        "version": "halftime_state_v1",
        "training_season": 2025,
        "baseline_features": BASE_NAMES,
        "state_features": STATE_NAMES,
        "ridge": 50,
        "coefficients": b.tolist(),
        "residuals": cal,
        "latest_calibration_day": max(caldays),
        "description": "Halftime-only conditional pace and PPP. Empirical joint residual draws, regulation only. Not a possession-level or late-game simulator.",
    }
    write(DATA / "halftime_bundle.json", bundle)
    write(RESULTS / "halftime.json", report)
    np.savez_compressed(
        DATA / "halftime_predictions.npz",
        game_ids=np.array([g["game_id"] for g in rows]),
        seasons=np.array([g["season"] for g in rows]),
        actual_pace=h2pace,
        actual_points=h2points,
        baseline_pace=pace / 2,
        state_pace=predictions["halftime_state"][0],
        state_ppp=predictions["halftime_state"][1],
        state_points=predictions["halftime_state"][2],
    )
    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
