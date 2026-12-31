"""Frozen marginal families, scored on all games at predeclared tail thresholds."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "game_state_v1"))
from support import ROOT, read, write, sha, now, load_panel, primary, np
from scipy import stats

OUT = HERE / "results"
FAMILIES = {
    "normal_fixed": stats.norm,
    "normal_fitted": stats.norm,
    "student_t": stats.t,
    "skew_normal": stats.skewnorm,
}
ALPHAS = [0.10, 0.05, 0.025, 0.01, 0.005, 0.001]
SEED = 20270108


def halfpoint(x):
    return np.floor(x) + 0.5


def binary_scores(p, y):
    y = np.asarray(y, float)
    p = np.clip(p, 1e-15, 1 - 1e-15)
    return {"brier": (p - y) ** 2, "log_loss": -y * np.log(p) - (1 - y) * np.log1p(-p)}


def interval_mass(d, lo, hi):
    # Survival differences avoid loss of precision in the far upper tail.
    return np.where(lo > 0, d.sf(lo) - d.sf(hi), d.cdf(hi) - d.cdf(lo))


def censored_score(d, y, mu, sd, lo, hi):
    central = (y > lo) & (y < hi)
    mass = np.where(
        central,
        interval_mass(d, (lo - mu) / sd, (hi - mu) / sd),
        interval_mass(d, (y - 0.5 - mu) / sd, (y + 0.5 - mu) / sd),
    )
    if np.any(mass <= 0):
        raise ValueError("Zero probability mass: cannot silently clip a censored score")
    return -np.log(mass)


class WeeklyBootstrap:
    def __init__(self, days):
        _, self.ix = np.unique((np.asarray(days) + 3) // 7, return_inverse=True)
        self.n = np.bincount(self.ix)
        rng = np.random.default_rng(SEED)
        self.weights = rng.multinomial(
            len(self.n), np.ones(len(self.n)) / len(self.n), size=2500
        )
        self.denominator = self.weights @ self.n

    def summary(self, x):
        x = np.asarray(x, float)
        sums = np.bincount(self.ix, weights=x)
        means = self.weights @ sums / self.denominator
        return dict(
            mean=float(x.mean()), ci95=np.quantile(means, [0.025, 0.975]).tolist()
        )


def lock():
    path = HERE / "protocol.json"
    if path.exists():
        p = read(path)
        amendments = (
            read(HERE / "protocol_amendments.json")
            if (HERE / "protocol_amendments.json").exists()
            else {"files": {}}
        )
        for f, h in p["files"].items():
            change = amendments["files"].get(f)
            if change:
                assert change["original_sha256"] == h
                assert sha(HERE / change["original_source"]) == h
            assert sha(ROOT / f) == (change["corrected_sha256"] if change else h), f
        return p
    paths = [
        HERE / "audit.py",
        HERE.parent / "game_state_v1/distribution_audit.py",
        HERE.parent / "game_state_v1/results/distribution_shape.json",
        ROOT / "data/modeling/combined_v1/panel.json",
        ROOT / "data/modeling/combined_v1/predictions.npz",
    ]
    p = dict(
        created_at_utc=now(),
        population="All eligible 2026 strict/estimated-count games with reconciled regulation scores and archived p1e1u1 forecasts",
        fitting="Use the four already frozen 2025 marginal distribution fits; no refitting or threshold selection on evaluation outcomes",
        freshness="New tail-focused analysis of previously inspected 2026 games, not a pristine holdout",
        targets=["total", "home_margin"],
        nominal_one_sided_tail_probabilities=ALPHAS,
        primary=[0.05, 0.01],
        thresholds="Normal baseline mean +/- normal quantile * forecast SD, rounded to nearest half-point using floor(x)+0.5; same thresholds for every family",
        point_offset_sensitivity=dict(total=[15, 25, 35], margin=[10, 20, 30]),
        metrics=[
            "binary Brier and log loss for upper/lower events, averaged across ALL games",
            "censored log score: central region pooled, extreme integer outcomes retain their individual probability masses",
            "pinball at 1%,2.5%,5%,95%,97.5%,99% quantiles",
        ],
        bootstrap="2500 paired resamples of calendar weeks; exploratory 95% intervals, no multiplicity adjustment",
        decision="No automatic distribution promotion; compare to both current normal and fitted-normal scale control. No empirical joint sampler.",
        scope="Pregame regulation total/margin marginals only; these are not final-score/OT or live conditional distribution tests and are not a betting ROI backtest",
        seed=SEED,
        files={str(x.relative_to(ROOT)): sha(x) for x in paths},
    )
    write(path, p)
    return p


def main():
    protocol = lock()
    panel, z = load_panel()
    mask = np.array([primary(g) and g["season"] == 2026 for g in panel])
    mu2 = z["p1e1u1_mean"][mask]
    cov = z["p1e1u1_cov"][mask]
    y2 = np.array(
        [[v if v is not None else np.nan for v in g["points"]] for g in panel]
    )[mask]
    days = np.array([g["day"] for g in panel])[mask]
    boot = WeeklyBootstrap(days)
    original = read(HERE.parent / "game_state_v1/results/distribution_shape.json")
    result = dict(
        created_at_utc=now(),
        games=int(mask.sum()),
        weeks=len(boot.n),
        protocol_sha256=sha(HERE / "protocol.json"),
        targets={},
        defaults_changed=False,
    )
    for target, v in [
        ("total", np.array([1.0, 1.0])),
        ("margin", np.array([1.0, -1.0])),
    ]:
        mu = mu2 @ v
        sd = np.sqrt(np.einsum("i,nij,j->n", v, cov, v))
        y = y2 @ v
        assert np.isfinite(y).all() and np.all(y == np.round(y)) and np.all(sd > 0)
        families = {
            name: constructor(
                *original["targets"][target]["families"][name]["parameters"]
            )
            for name, constructor in FAMILIES.items()
        }
        out = dict(
            parameters={n: list(d.args) for n, d in families.items()},
            tails={},
            point_offsets={},
            pinball={},
        )

        def evaluate_bounds(lo, hi):
            bounds = {"lower": lo, "upper": hi}
            rr = {}
            paired_arrays = {n: {} for n in families}
            for side, b in bounds.items():
                actual = (y < b) if side == "lower" else (y > b)
                p = {
                    n: (
                        d.cdf((b - mu) / sd) if side == "lower" else d.sf((b - mu) / sd)
                    )
                    for n, d in families.items()
                }
                scores = {n: binary_scores(prob, actual) for n, prob in p.items()}
                rr[side] = dict(
                    events=int(actual.sum()), observed=boot.summary(actual), models={}
                )
                for name in families:
                    rr[side]["models"][name] = dict(
                        expected_events=float(p[name].sum()),
                        probability=float(p[name].mean()),
                        scores={k: boot.summary(a) for k, a in scores[name].items()},
                        versus_default={
                            k: boot.summary(a - scores["normal_fixed"][k])
                            for k, a in scores[name].items()
                        },
                        versus_fitted_normal={
                            k: boot.summary(a - scores["normal_fitted"][k])
                            for k, a in scores[name].items()
                        },
                    )
                    paired_arrays[name][side] = scores[name]
            c = {n: censored_score(d, y, mu, sd, lo, hi) for n, d in families.items()}
            rr["both_sides"] = {}
            for name in families:
                a = {
                    k: (
                        paired_arrays[name]["lower"][k]
                        + paired_arrays[name]["upper"][k]
                    )
                    / 2
                    for k in ["brier", "log_loss"]
                }
                a["censored_log_loss"] = c[name]
                controls = {}
                for control in ["normal_fixed", "normal_fitted"]:
                    b = {
                        k: (
                            paired_arrays[control]["lower"][k]
                            + paired_arrays[control]["upper"][k]
                        )
                        / 2
                        for k in ["brier", "log_loss"]
                    }
                    b["censored_log_loss"] = c[control]
                    controls[control] = {k: boot.summary(a[k] - b[k]) for k in a}
                rr["both_sides"][name] = dict(
                    scores={k: boot.summary(x) for k, x in a.items()},
                    comparisons=controls,
                )
            return rr

        for alpha in ALPHAS:
            quantile = stats.norm.ppf(1 - alpha)
            out["tails"][str(alpha)] = evaluate_bounds(
                halfpoint(mu - quantile * sd), halfpoint(mu + quantile * sd)
            )
        for offset in protocol["point_offset_sensitivity"][target]:
            out["point_offsets"][str(offset)] = evaluate_bounds(
                halfpoint(mu - offset), halfpoint(mu + offset)
            )
        for q in [0.01, 0.025, 0.05, 0.95, 0.975, 0.99]:
            scores = {
                n: np.maximum(
                    q * (y - mu - sd * d.ppf(q)), (q - 1) * (y - mu - sd * d.ppf(q))
                )
                for n, d in families.items()
            }
            out["pinball"][str(q)] = {
                n: dict(
                    score=boot.summary(a),
                    versus_default=boot.summary(a - scores["normal_fixed"]),
                    versus_fitted_normal=boot.summary(a - scores["normal_fitted"]),
                )
                for n, a in scores.items()
            }
        result["targets"][target] = out
    write(OUT / "evaluation.json", result)
    print(
        "Completed frozen-family tail evaluation",
        result["games"],
        "games",
        result["weeks"],
        "weeks",
        flush=True,
    )


if __name__ == "__main__":
    main()
