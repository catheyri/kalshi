from config import *


def main():
    labels = read(DATA / "bonus_labels.json")
    rows = read(DATA / "simulations.json")
    result = {}
    for group, year, scope in [
        ("development", 2025, "random"),
        ("previous_2026", 2026, "random"),
        ("fresh_2026", 2026, "fresh"),
    ]:
        rr = [
            r
            for r in rows
            if r["season"] == year
            and r["scope"] == scope
            and r["time_bucket"] == "halftime"
        ]
        actual = {}
        for category in ["bonus", "shooting", "and_one", "special", "unknown"]:
            actual[category] = float(
                np.mean(
                    [
                        labels[r["game_id"]]["after_halftime"].get(category, 0)
                        for r in rr
                    ]
                )
            )
        for category, key in [
            ("seventh_foul_entries", "7"),
            ("tenth_foul_entries", "10"),
        ]:
            actual[category] = float(
                np.mean(
                    [
                        labels[r["game_id"]]["after_halftime_bonus_entries"].get(key, 0)
                        for r in rr
                    ]
                )
            )
        for r in rr:
            assert (
                sum(labels[r["game_id"]]["after_halftime"].values())
                == r["models"]["candidate"]["fta"]["actual"]
            )
        predicted = {
            name: {
                key: float(np.mean([r["models"][name]["generated"][key] for r in rr]))
                for key in [
                    "bonus_fta",
                    "shooting_fta",
                    "and_one_fta",
                    "seventh_foul_entries",
                    "tenth_foul_entries",
                ]
            }
            for name in ["none", "candidate"]
        }
        result[group] = dict(games=len(rr), actual=actual, predicted=predicted)
    write(OUT / "bonus_validation.json", result)
    print(result, flush=True)


if __name__ == "__main__":
    main()
