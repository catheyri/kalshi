"""Test actual standardized errors, never the distribution of normal-generated draws."""
from support import *
from scipy import stats


def shape(x):
    x = np.asarray(x)
    return dict(
        n=len(x),
        mean=float(x.mean()),
        sd=float(x.std(ddof=1)),
        skew=float(stats.skew(x, bias=False)),
        excess_kurtosis=float(stats.kurtosis(x, bias=False)),
        below_minus2=float(np.mean(x < -2)),
        above_plus2=float(np.mean(x > 2)),
        below_minus3=float(np.mean(x < -3)),
        above_plus3=float(np.mean(x > 3)),
        coverage90=float(np.mean(abs(x) <= stats.norm.ppf(0.95))),
        q01=float(np.quantile(x, 0.01)),
        q99=float(np.quantile(x, 0.99)),
    )


def bootstrap_shape(x, days, seed=20261231, draws=2000):
    weeks = (np.asarray(days) + 3) // 7
    keys = np.unique(weeks)
    rng = np.random.default_rng(seed)
    groups = [np.flatnonzero(weeks == k) for k in keys]
    values = []
    for _ in range(draws):
        ix = np.concatenate(
            [groups[j] for j in rng.integers(len(keys), size=len(keys))]
        )
        q = x[ix]
        values.append([stats.skew(q, bias=False), stats.kurtosis(q, bias=False)])
    return {
        "skew_95": np.quantile(values, [0.025, 0.975], axis=0)[:, 0].tolist(),
        "excess_kurtosis_95": np.quantile(values, [0.025, 0.975], axis=0)[
            :, 1
        ].tolist(),
        "weeks": len(keys),
    }


def main():
    panel, z = load_panel()
    print("arrays", z.files, flush=True)
    key = "p1e1u1"
    mean = z[key + "_mean"]
    cov = z[key + "_cov"]
    eligible = np.array([primary(g) for g in panel])
    seasons = np.array([g["season"] for g in panel])
    days = np.array([g["day"] for g in panel])
    truth = np.array(
        [[v if v is not None else np.nan for v in g["points"]] for g in panel]
    )
    out = {
        "created_at_utc": now(),
        "population": "usable strict and estimated counts, reconciled regulation scores",
        "comparison": "2025 fits; 2026 chronological archived forecasts. Previously inspected seasons: development evidence, not a fresh holdout.",
        "normal_expected": {
            "skew": 0,
            "excess_kurtosis": 0,
            "each_2sigma_tail": float(stats.norm.cdf(-2)),
            "each_3sigma_tail": float(stats.norm.cdf(-3)),
        },
        "targets": {},
        "default_changed": False,
    }
    plotting = []
    for target, v in [
        ("total", np.array([1.0, 1.0])),
        ("margin", np.array([1.0, -1.0])),
    ]:
        sd = np.sqrt(np.einsum("i,nij,j->n", v, cov, v))
        error = ((truth - mean) @ v) / sd
        train = eligible & (seasons == 2025)
        test = eligible & (seasons == 2026)
        families = {
            "normal_fixed": stats.norm(),
            "normal_fitted": stats.norm(*stats.norm.fit(error[train])),
            "student_t": stats.t(*stats.t.fit(error[train])),
            "skew_normal": stats.skewnorm(*stats.skewnorm.fit(error[train])),
        }
        reports = {}
        for name, d in families.items():
            reports[name] = {
                "parameters": list(d.args),
                "2026_nll": float(np.mean(-d.logpdf(error[test]) + np.log(sd[test]))),
                "2026_coverage90": float(
                    np.mean((error[test] >= d.ppf(0.05)) & (error[test] <= d.ppf(0.95)))
                ),
                "2026_lower_tail5": float(np.mean(error[test] < d.ppf(0.05))),
                "2026_upper_tail5": float(np.mean(error[test] > d.ppf(0.95))),
            }
        groups = {
            "all": test,
            "conference_home": test
            & np.array([bool(g["conference"]) and not g["neutral"] for g in panel]),
            "neutral": test & np.array([bool(g["neutral"]) for g in panel]),
            "estimated": test & np.array([g["tier"] == "estimated" for g in panel]),
        }
        out["targets"][target] = {
            "2025": shape(error[train]),
            "2026": {**shape(error[test]), **bootstrap_shape(error[test], days[test])},
            "families": reports,
            "slices": {k: shape(error[m]) for k, m in groups.items() if m.sum() > 10},
        }
        plotting.append((target, error[test], families))
    write(RESULTS / "distribution_shape.json", out)
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        fig, axes = plt.subplots(2, 2, figsize=(12, 8), constrained_layout=True)
        for row, (target, e, fams) in enumerate(plotting):
            ax = axes[row, 0]
            ax.hist(
                e,
                bins=np.linspace(-4.5, 4.5, 55),
                density=True,
                alpha=0.35,
                label="2026 actual errors",
            )
            xx = np.linspace(-4.5, 4.5, 400)
            for name, d in fams.items():
                if name != "normal_fitted":
                    ax.plot(xx, d.pdf(xx), label=name.replace("_", " "))
            ax.set(
                title=target.title() + " standardized forecast errors",
                xlabel="(actual − forecast) / predicted SD",
                ylabel="Density",
            )
            ax.legend(fontsize=8)
            ax = axes[row, 1]
            q = (np.arange(len(e)) + 0.5) / len(e)
            expected = stats.norm.ppf(q)
            ax.scatter(expected, np.sort(e), s=4, alpha=0.4)
            ax.plot([-4, 4], [-4, 4], c="black", lw=1)
            ax.set(
                title=target.title() + " normal Q–Q",
                xlabel="Normal quantile",
                ylabel="Actual error quantile",
            )
        fig.suptitle(
            "Normality audit • usable-count games • regulation only", fontsize=15
        )
        fig.savefig(RESULTS / "distribution_shape.png", dpi=170)
        fig.savefig(RESULTS / "distribution_shape.pdf")
        plt.close(fig)
    except ImportError:
        print("Plotting dependency unavailable", flush=True)
    print(json.dumps(out["targets"], indent=2), flush=True)


if __name__ == "__main__":
    main()
