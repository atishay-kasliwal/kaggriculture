"""Compare post-melon crop engines against the current champion threshold."""
import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from kaggle_environments import make  # noqa: E402
from my_agents.v8_melon_crop_engine import make_agent  # noqa: E402


CHECKPOINT_DAYS = (10, 20, 24, 27, 29)
EPISODE_STEPS = 720
BASE_SEED = 20260807
CHAMPION_SINGLE_SEED_SCORE = 34074.0

VARIANTS = {
    "wheat_baseline": {"post_day10_crop": "WHEAT"},
    "carrot_engine": {"post_day10_crop": "CARROT"},
    "tomato_engine": {"post_day10_crop": "TOMATO"},
    "strawberry_engine": {"post_day10_crop": "STRAWBERRY"},
    "melon_second_wave": {"post_day10_crop": "MELON"},
    "wheat_to_carrot_d20": {"post_day10_crop": "WHEAT", "late_crop": "CARROT", "switch_day": 20},
    "wheat_to_carrot_d24": {"post_day10_crop": "WHEAT", "late_crop": "CARROT", "switch_day": 24},
    "wheat_to_tomato_d16": {"post_day10_crop": "WHEAT", "late_crop": "TOMATO", "switch_day": 16},
    "wheat_to_strawberry_d12": {
        "post_day10_crop": "WHEAT",
        "late_crop": "STRAWBERRY",
        "switch_day": 12,
    },
    "wheat_to_strawberry_d14": {
        "post_day10_crop": "WHEAT",
        "late_crop": "STRAWBERRY",
        "switch_day": 14,
    },
    "wheat_to_strawberry_d16": {
        "post_day10_crop": "WHEAT",
        "late_crop": "STRAWBERRY",
        "switch_day": 16,
    },
    "wheat_to_strawberry_d18": {
        "post_day10_crop": "WHEAT",
        "late_crop": "STRAWBERRY",
        "switch_day": 18,
    },
    "wheat_to_strawberry_d20": {
        "post_day10_crop": "WHEAT",
        "late_crop": "STRAWBERRY",
        "switch_day": 20,
    },
}


def _reward(final_state, player):
    return float(final_state[player].reward or 0.0)


def _checkpoint_money(env, player, day):
    step = min(day * 24 + 23, len(env.steps) - 1)
    return float(env.steps[step][player].observation["farms"][player]["money"])


def run_variant(label, kwargs, seed, opponent):
    agent = make_agent(**kwargs)
    env = make("kaggriculture", configuration={"episodeSteps": EPISODE_STEPS, "seed": seed}, debug=False)
    env.run([agent, opponent])
    final = env.steps[-1]
    row = {
        "variant": label,
        "seed": seed,
        "opponent": opponent,
        "post_day10_crop": kwargs.get("post_day10_crop", ""),
        "late_crop": kwargs.get("late_crop", ""),
        "switch_day": kwargs.get("switch_day", ""),
        "final_money": _reward(final, 0),
        "opponent_money": _reward(final, 1),
        "delta": _reward(final, 0) - _reward(final, 1),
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
            "beats_single_seed_champion": _mean([item["final_money"] for item in items]) > CHAMPION_SINGLE_SEED_SCORE,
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
        "post_day10_crop",
        "late_crop",
        "switch_day",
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
    parser.add_argument("--csv", type=Path, default=Path(".ladder/crop-engine-sweep.csv"))
    args = parser.parse_args()

    rows = []
    for offset in range(args.seeds):
        seed = args.seed_start + offset
        for label, kwargs in VARIANTS.items():
            print(f"running {label} seed={seed}", flush=True)
            rows.append(run_variant(label, kwargs, seed, args.opponent))

    write_csv(args.csv, rows)
    summaries = summarize(rows)
    print("\nCrop engine sweep")
    print(
        f"{'variant':28s} {'games':>5s} {'final':>9s} {'delta':>9s} "
        f"{'d10':>9s} {'d20':>9s} {'d24':>9s} {'d27':>9s} {'d29':>9s} {'beats?':>7s}"
    )
    for item in summaries:
        print(
            f"{item['variant'][:28]:28s} {item['games']:5d} "
            f"{item['avg_final']:9.0f} {item['avg_delta']:9.0f} "
            f"{item['avg_day10']:9.0f} {item['avg_day20']:9.0f} "
            f"{item['avg_day24']:9.0f} {item['avg_day27']:9.0f} "
            f"{item['avg_day29']:9.0f} {str(item['beats_single_seed_champion']):>7s}"
        )
    print(f"Champion single-seed threshold: {CHAMPION_SINGLE_SEED_SCORE:.0f}")
    print(f"CSV: {args.csv.resolve()}")


if __name__ == "__main__":
    main()
