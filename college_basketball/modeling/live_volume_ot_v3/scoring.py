from settings import *
from evaluate import metrics

FIELDS = [
    "points",
    "fta",
    "fga",
    "fouls",
    "turnovers",
    "oreb",
    "ftm",
    "fg_points",
    "box_exposure",
]


def quantities(s, reg, final, st, scope):
    current = sum(s["score"])
    if scope == "regulation":
        values = np.column_stack(
            [
                reg.sum(axis=1) - current,
                st[:, 36],
                st[:, 35],
                st[:, 41],
                st[:, 37],
                st[:, 38],
                st[:, 40],
                st[:, 39],
            ]
        )
        a = s.get("actual_stats_reg")
        f = s["actual_fouls_reg"]
    elif scope == "period":
        values = np.column_stack(
            [
                st[:, 42] - current,
                st[:, 44],
                st[:, 43],
                st[:, 45],
                st[:, 46],
                st[:, 47],
                st[:, 49],
                st[:, 48],
            ]
        )
        a = s.get("actual_stats_period")
        f = s["actual_fouls_period"]
    else:
        values = np.column_stack(
            [
                final.sum(axis=1) - current,
                st[:, 2:4].sum(axis=1),
                st[:, 7:9].sum(axis=1),
                st[:, 9:11].sum(axis=1),
                st[:, 11:13].sum(axis=1),
                st[:, 27] + st[:, 28],
                st[:, 31],
                2 * st[:, 29] + 3 * st[:, 30],
            ]
        )
        a = s.get("actual_stats_final")
        f = s["actual_fouls_final"]
    if a is None:
        return None, None
    actual = np.array([a[5], a[1], a[0], f, a[3], a[2], a[4], a[5] - a[4]], float)
    values = np.column_stack(
        [values, values[:, 2] + 0.44 * values[:, 1] - values[:, 5] + values[:, 4]]
    )
    actual = np.r_[actual, actual[2] + 0.44 * actual[1] - actual[5] + actual[4]]
    return values, actual


def score(s, model, draws=2048):
    seed = (int(s["game_id"]) + 31 * int(s["anchor_id"]) + SEED) % (2**31 - 1)
    reg, final, st = model.draws(features(s), draws, seed)
    remaining = s["remaining"] + (1200 if s["period"] == 1 else 0)
    center = np.array(s["score"]) + np.array(s["mean_prior"]) * remaining / 2400
    thresholds = (
        np.floor(center.sum()) + 0.5 + np.array([-6, -3, 0, 3, 6]),
        np.floor(center[0] - center[1]) + 0.5 + np.array([-6, -3, 0, 3, 6]),
    )
    out = dict(
        final=metrics(final, s["actual_final"], thresholds),
        ot_probability=float(np.mean(st[:, 4] > 0)),
        ot_actual=s["actual_additional_ot"],
        quantities={},
    )
    out["ot_brier"] = (out["ot_probability"] - out["ot_actual"]) ** 2
    if s["period"] <= 2:
        out["regulation"] = metrics(reg, s["actual_reg"], thresholds)
    for scope in ["final", "regulation", "period"]:
        if scope == "regulation" and s["period"] > 2:
            continue
        values, actual = quantities(s, reg, final, st, scope)
        if values is None:
            continue
        out["quantities"][scope] = {
            field: dict(
                predicted=float(values[:, i].mean()),
                actual=float(actual[i]),
                bias=float(values[:, i].mean() - actual[i]),
            )
            for i, field in enumerate(FIELDS)
        }
    out["total_mcse"] = float(final.sum(axis=1).std(ddof=1) / np.sqrt(draws))
    return out
