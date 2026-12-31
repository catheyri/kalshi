"""Paired, all-game probability scoring for frozen joint candidates."""
from joint_support import *
from models import distributions, rectangle_cells
import time

SCENARIOS = [
    dict(
        name=f"tail_{a}",
        kind="tail",
        alpha=a,
        tids=[i, i + 6],
        mids=[i, i + 6],
        cells=9,
    )
    for i, a in enumerate(ALPHAS)
]
SCENARIOS += [
    dict(
        name=f"lines_{t}_{m}",
        kind="lines",
        total_offset=t,
        margin_offset=m,
        tids=[12 + i],
        mids=[12 + j],
        cells=4,
    )
    for i, t in enumerate([-15, 0, 15])
    for j, m in enumerate([-10, 0, 10])
]


def panel_data():
    panel, z = load_panel()
    train = np.array([primary(g) and g["season"] == 2025 for g in panel])
    test = np.array([primary(g) and g["season"] == 2026 for g in panel])
    mean = z["p1e1u1_mean"]
    cov = z["p1e1u1_cov"]
    with np.load(HERE.parent / "defaults/weights/pregame.npz") as shipped:
        np.testing.assert_array_equal(shipped["game_ids"], z["game_ids"])
        np.testing.assert_array_equal(shipped["mean"], mean)
        np.testing.assert_array_equal(shipped["cov"], cov)
    truth = np.array(
        [[v if v is not None else np.nan for v in g["points"]] for g in panel]
    )
    bank = np.linalg.solve(
        np.linalg.cholesky(cov[train]), (truth[train] - mean[train])[..., None]
    )[..., 0]
    bank -= bank.mean(axis=0)
    return (
        [g for g, m in zip(panel, test) if m],
        mean[test],
        cov[test],
        truth[test],
        bank,
    )


def probabilities():
    for p, h in read(HERE / "protocol.json")["files"].items():
        assert sha(ROOT / p) == h, p
    rows, mean, cov, truth, bank = panel_data()
    assert len(bank) == 5708 and len(rows) == 5713
    # Exact implementation identity, not just similar moments.
    from simulator import simulate_pregame

    _, old = simulate_pregame(
        mean[0], cov[0], draws=2048, seed=SEED, method="empirical"
    )
    choices = np.random.default_rng(SEED).integers(len(bank), size=2048)
    expected = mean[0] + bank[choices] @ np.linalg.cholesky(cov[0]).T
    np.testing.assert_allclose(old, expected, atol=1e-12, rtol=0)
    DATA.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(DATA / "donor_bank.npz", bank=bank)
    inputs = [HERE / "protocol.json", DATA / "donor_bank.npz"] + list(HERE.glob("*.py"))
    write(
        OUT / "execution_lock.json",
        dict(
            created_at_utc=now(),
            files={str(p.relative_to(ROOT)): sha(p) for p in inputs},
            sampler_identity_max_error=float(np.max(abs(old - expected))),
        ),
    )
    prob = np.zeros((len(NAMES), len(rows), len(SCENARIOS), 9))
    marginal = np.zeros((len(NAMES), len(rows), 6, 4))
    outcomes = np.zeros((len(rows), len(SCENARIOS)), int)
    marginal_outcomes = np.zeros((len(rows), 6, 4), bool)
    families = frozen_families()
    start = time.monotonic()
    for i, (mu, c, y) in enumerate(zip(mean, cov, truth)):
        center = A @ mu
        tc = A @ c @ A.T
        sd = np.sqrt(np.diag(tc))
        rho = tc[0, 1] / np.prod(sd)
        q = stats.norm.ppf(1 - np.array(ALPHAS))
        absolute = np.array(
            [
                np.r_[
                    halfpoint(center[k] - q * sd[k]),
                    halfpoint(center[k] + q * sd[k]),
                    halfpoint(
                        center[k] + np.array([-15, 0, 15] if k == 0 else [-10, 0, 10])
                    ),
                ]
                for k in range(2)
            ]
        )
        cuts = (absolute - center[:, None]) / sd[:, None]
        projected = bank @ (A @ np.linalg.cholesky(c) / sd[:, None]).T
        candidates = distributions(projected, cuts, rho, families)
        observed = A @ y
        for a in range(6):
            marginal_outcomes[i, a] = [
                observed[0] < absolute[0, a],
                observed[0] > absolute[0, a + 6],
                observed[1] < absolute[1, a],
                observed[1] > absolute[1, a + 6],
            ]
        for j, sc in enumerate(SCENARIOS):
            ti, mi = sc["tids"], sc["mids"]
            observed_t = np.searchsorted(absolute[0, ti], observed[0], side="right")
            observed_m = np.searchsorted(absolute[1, mi], observed[1], side="right")
            outcomes[i, j] = observed_t * (len(mi) + 1) + observed_m
            for k, name in enumerate(NAMES):
                m, f = candidates[name]
                cells = rectangle_cells(m, f, ti, mi)
                if name == "empirical_raw":
                    counts = np.rint(cells * len(bank)).astype(int)
                    assert counts.sum() == len(bank)
                    cells = counts / len(bank)
                prob[k, i, j, : len(cells)] = cells
            raw_index = NAMES.index("empirical_raw")
            mix_index = NAMES.index("empirical_95")
            prob[mix_index, i, j] = 0.95 * prob[raw_index, i, j] + 0.05 * prob[0, i, j]
        for k, name in enumerate(NAMES):
            m = candidates[name][0]
            marginal[k, i] = np.column_stack(
                [m[0, :6], 1 - m[0, 6:12], m[1, :6], 1 - m[1, 6:12]]
            )
        if (i + 1) % 1000 == 0:
            print(
                "Joint probabilities",
                i + 1,
                "/",
                len(rows),
                "seconds",
                round(time.monotonic() - start),
                flush=True,
            )
    np.testing.assert_allclose(prob.sum(axis=-1), 1, atol=1e-12)
    assert np.all(prob >= 0) and np.all(prob <= 1)
    np.savez_compressed(
        DATA / "probabilities.npz",
        prob=prob,
        marginal=marginal,
        outcomes=outcomes,
        marginal_outcomes=marginal_outcomes,
        game_ids=np.array([g["game_id"] for g in rows]),
    )
    write(
        OUT / "preparation.json",
        dict(
            created_at_utc=now(),
            games=len(rows),
            donors=len(bank),
            probability_sha256=sha(DATA / "probabilities.npz"),
            scenarios=SCENARIOS,
            code_sha256=sha(HERE / "evaluate.py"),
            sampler_identity_max_error=float(np.max(abs(old - expected))),
            defaults_changed=False,
        ),
    )


def binary(p, y):
    y = np.asarray(y, float)
    safe = np.clip(p, 1e-12, 1 - 1e-12)
    return dict(
        brier=(p - y) ** 2, log_loss=-y * np.log(safe) - (1 - y) * np.log1p(-safe)
    )


def categorical(p, y):
    py = np.take_along_axis(p, np.asarray(y)[..., None], axis=-1)[..., 0]
    return (
        dict(
            brier=np.sum(p * p, axis=-1) - 2 * py + 1,
            log_loss=-np.log(np.maximum(py, 1e-12)),
        ),
        py,
    )


def summarize():
    rows, _, _, _, _ = panel_data()
    path = DATA / "probabilities.npz"
    assert sha(path) == read(OUT / "preparation.json")["probability_sha256"]
    with np.load(path) as z:
        p = z["prob"]
        m = z["marginal"]
        outcomes = z["outcomes"]
        my = z["marginal_outcomes"]
    boot = WeeklyBootstrap([g["day"] for g in rows])
    result = dict(
        created_at_utc=now(),
        games=len(rows),
        weeks=len(boot.n),
        models=NAMES,
        scenarios={},
        marginal={},
        joint_lines={},
        slices={},
        defaults_changed=False,
    )

    def compare(arrays, zeros=None):
        answer = {}
        for k, name in enumerate(NAMES):
            x = {
                metric: np.asarray(v[k]).reshape(len(rows), -1).mean(axis=1)
                for metric, v in arrays.items()
            }
            answer[name] = dict(
                scores={metric: boot.summary(a) for metric, a in x.items()},
                comparisons={},
            )
            for control in [
                "normal",
                "hybrid",
                "empirical_gaussian",
                "empirical_independent",
            ]:
                j = NAMES.index(control)
                answer[name]["comparisons"][control] = {
                    metric: boot.summary(
                        a
                        - np.asarray(arrays[metric][j])
                        .reshape(len(rows), -1)
                        .mean(axis=1)
                    )
                    for metric, a in x.items()
                }
            if zeros is not None:
                n = int(np.sum(zeros[k]))
                answer[name]["zero_probability_observed"] = n
                answer[name]["exact_log_loss"] = (
                    None if n else answer[name]["scores"]["log_loss"]["mean"]
                )
        return answer

    all_losses, py = categorical(p, outcomes[None, :, :])
    for j, sc in enumerate(SCENARIOS):
        n = sc["cells"]
        actual = np.eye(n)[outcomes[:, j]]
        score = compare(
            {k: v[:, :, j] for k, v in all_losses.items()}, py[:, :, j] <= 0
        )
        counts = {
            name: dict(
                expected=p[k, :, j, :n].sum(axis=0).tolist(),
                observed=actual.sum(axis=0).astype(int).tolist(),
            )
            for k, name in enumerate(NAMES)
        }
        rr = dict(definition=sc, models=score, counts=counts)
        if sc["kind"] == "tail":
            corners = [0, 2, 6, 8]
            rr["corners"] = compare(binary(p[:, :, j, corners], actual[:, corners]))
            both = p[:, :, j, corners].sum(axis=-1)
            y = actual[:, corners].sum(axis=-1)
            rr["both_extreme"] = dict(
                events=int(y.sum()),
                observed=boot.summary(y),
                models=compare(binary(both, y)),
                expected={name: float(both[k].sum()) for k, name in enumerate(NAMES)},
            )
            either = 1 - p[:, :, j, 4]
            y = 1 - actual[:, 4]
            rr["either_extreme"] = dict(
                events=int(y.sum()),
                models=compare(binary(either, y)),
                expected={name: float(either[k].sum()) for k, name in enumerate(NAMES)},
            )
        result["scenarios"][sc["name"]] = rr
    result["joint_lines"] = compare(
        {k: v[:, :, 6:] for k, v in all_losses.items()}, py[:, :, 6:] <= 0
    )
    for a, alpha in enumerate(ALPHAS):
        result["marginal"][str(alpha)] = {}
        for k, target in enumerate(
            ["total_lower", "total_upper", "margin_lower", "margin_upper"]
        ):
            z = compare(binary(m[:, :, a, k], my[:, a, k]))
            result["marginal"][str(alpha)][target] = dict(
                events=int(my[:, a, k].sum()),
                observed=boot.summary(my[:, a, k]),
                models=z,
                expected={
                    name: float(m[j, :, a, k].sum()) for j, name in enumerate(NAMES)
                },
            )
    mu = np.array(
        [g["points"] for g in rows]
    )  # Labels never enter the slice definition below.
    panel, z = load_panel()
    lookup = {g["game_id"]: i for i, g in enumerate(panel)}
    centers = np.array([z["p1e1u1_mean"][lookup[g["game_id"]]] for g in rows])
    margin = abs(centers[:, 0] - centers[:, 1])
    masks = {
        "conference_home": np.array(
            [bool(g["conference"]) and not g["neutral"] for g in rows]
        ),
        "nonconference": np.array([not bool(g["conference"]) for g in rows]),
        "neutral": np.array([bool(g["neutral"]) for g in rows]),
        "estimated": np.array([g["tier"] == "estimated" for g in rows]),
        "expected_margin_le5": margin <= 5,
        "expected_margin_5to15": (margin > 5) & (margin <= 15),
        "expected_margin_gt15": margin > 15,
    }
    for label, mask in masks.items():
        b = WeeklyBootstrap(np.array([g["day"] for g in rows])[mask])
        rr = {}
        for k, name in enumerate(NAMES):
            x = all_losses["log_loss"][k, mask, 6:].mean(axis=1)
            base = all_losses["log_loss"][0, mask, 6:].mean(axis=1)
            rr[name] = dict(
                log_loss=b.summary(x),
                versus_normal=b.summary(x - base),
                zero_probability_observed=int((py[k, mask, 6:] <= 0).sum()),
            )
        result["slices"][label] = dict(games=int(mask.sum()), models=rr)
    write(OUT / "evaluation.json", result)
    print("Completed joint comparison", len(rows), "games", flush=True)


def main():
    if not (DATA / "probabilities.npz").exists():
        probabilities()
    summarize()


if __name__ == "__main__":
    main()
