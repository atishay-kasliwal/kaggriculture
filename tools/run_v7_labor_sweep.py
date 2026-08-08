"""Run a controlled V7 labor schedule sweep.

Every variant keeps the same melon -> land -> wheat strategy. The only
variable is the late-game labor schedule, so changes in checkpoint money are
attributable to worker count instead of crop/land/opening changes.
"""
import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from kaggle_environments import make  # noqa: E402
from my_agents.v7_melon_dynamic import make_agent  # noqa: E402


CHECKPOINT_DAYS = (10, 20, 24, 27, 29)
EPISODE_STEPS = 720
BASE_SEED = 20260807

VARIANTS = {
    "V7-A": {"late_hands": 11, "day24_hands": 10, "day28_hands": 8, "day29_hands": 6},
    "V7-B": {"late_hands": 11, "day24_hands": 11, "day28_hands": 8, "day29_hands": 6},
    "V7-C": {"late_hands": 11, "day24_hands": 10, "day28_hands": 10, "day29_hands": 6},
    "V7-D": {"late_hands": 11, "day24_hands": 11, "day28_hands": 10, "day29_hands": 6},
    "V7-E": {"late_hands": 11, "day24_hands": 11, "day28_hands": 11, "day29_hands": 8},
    "V7-F": {"late_hands": 11, "day24_hands": 11, "day28_hands": 11, "day29_hands": 11},
}


def _reward(final_state, player):
    return float(final_state[player].reward or 0.0)


def _checkpoint_money(env, player, day):
    step = min(day * 24 + 23, len(env.steps) - 1)
    return float(env.steps[step][player].observation["farms"][player]["money"])


def run_variant(label, schedule, seed, opponent):
    agent = make_agent(**schedule)
    env = make("kaggriculture", configuration={"episodeSteps": EPISODE_STEPS, "seed": seed}, debug=False)
    env.run([agent, opponent])
    final = env.steps[-1]
    row = {
        "variant": label,
        "seed": seed,
        "opponent": opponent,
        "final_money": _reward(final, 0),
        "opponent_money": _reward(final, 1),
        "delta": _reward(final, 0) - _reward(final, 1),
        **schedule,
    }
    for day in CHECKPOINT_DAYS:
        row[f"day{day}_money"] = _checkpoint_money(env, 0, day)
    return row


def _mean(values):
    return sum(values) / len(values) if values else 0.0


def summarize(rows):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["variant"]].append(row)

    summaries = []
    for variant, items in grouped.items():
        summary = {
            "variant": variant,
            "games": len(items),
            "avg_final": _mean([item["final_money"] for item in items]),
            "avg_delta": _mean([item["delta"] for item in items]),
        }
        for day in CHECKPOINT_DAYS:
            summary[f"avg_day{day}"] = _mean([item[f"day{day}_money"] for item in items])
        summaries.append(summary)
    return sorted(summaries, key=lambda item: item["avg_final"], reverse=True)


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "variant",
        "seed",
        "opponent",
        "late_hands",
        "day24_hands",
        "day28_hands",
        "day29_hands",
        "day10_money",
        "day20_money",
        "day24_money",
        "day27_money",
        "day29_money",
        "final_money",
        "opponent_money",
        "delta",
    ]
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=int, default=3)
    parser.add_argument("--seed-start", type=int, default=BASE_SEED)
    parser.add_argument("--opponent", default="pass")
    parser.add_argument("--csv", type=Path, default=Path(".ladder/v7-labor-sweep.csv"))
    args = parser.parse_args()

    rows = []
    for offset in range(args.seeds):
        seed = args.seed_start + offset
        for label, schedule in VARIANTS.items():
            print(f"running {label} seed={seed}", flush=True)
            rows.append(run_variant(label, schedule, seed, args.opponent))

    write_csv(args.csv, rows)
    summaries = summarize(rows)
    print("\nV7 labor sweep")
    print(
        f"{'variant':8s} {'games':>5s} {'final':>9s} {'delta':>9s} "
        f"{'d10':>9s} {'d20':>9s} {'d24':>9s} {'d27':>9s} {'d29':>9s}"
    )
    for item in summaries:
        print(
            f"{item['variant']:8s} {item['games']:5d} "
            f"{item['avg_final']:9.0f} {item['avg_delta']:9.0f} "
            f"{item['avg_day10']:9.0f} {item['avg_day20']:9.0f} "
            f"{item['avg_day24']:9.0f} {item['avg_day27']:9.0f} "
            f"{item['avg_day29']:9.0f}"
        )
    print(f"CSV: {args.csv.resolve()}")


if __name__ == "__main__":
    main()
