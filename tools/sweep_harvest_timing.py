"""Sweep harvest-wait timing (and fertilize on/off) per crop to find the true
profit-maximizing policy, not just "harvest ASAP" (measure_crops.py's floor).

One-time crops (WHEAT, CARROT, MELON): sweep wait_days from first_yield_day
through a couple of days past max_yield_day (to show decay kicking in),
crossed with fertilize on/off.

Ongoing crops (TOMATO, STRAWBERRY): harvest timing doesn't apply the same way
(production is on a fixed schedule); sweep is just fertilize on/off.
"""
import csv
import sys

sys.path.insert(0, ".")
from kaggle_environments import make
from my_agents.single_crop_loop import CROP_INFO, make_agent

EPISODE_STEPS = 720
STARTING_MONEY = 3000
DAYS_PLAYED = EPISODE_STEPS / 24


def run_one(crop, wait_days, fertilize):
    track = {}
    agent = make_agent(crop, track=track, wait_days=wait_days, fertilize=fertilize)
    env = make("kaggriculture", configuration={"episodeSteps": EPISODE_STEPS})
    env.run([agent, "pass"])
    final_money = env.steps[-1][0].reward
    profit = final_money - STARTING_MONEY
    return {
        "crop": crop,
        "wait_days": wait_days if wait_days is not None else "ASAP",
        "fertilize": fertilize,
        "seeds_bought": track["seeds_bought"],
        "units_sold": track["units_sold"],
        "spent": round(track["spent"], 2),
        "fertilizer_bought": track["fertilizer_bought"],
        "final_money": round(final_money, 2),
        "profit": round(profit, 2),
        "profit_per_day": round(profit / DAYS_PLAYED, 2),
    }


def main():
    rows = []

    for crop, info in CROP_INFO.items():
        if info["ongoing"]:
            for fertilize in (False, True):
                rows.append(run_one(crop, wait_days=None, fertilize=fertilize))
        else:
            wait_range = range(info["first_yield_day"], info["max_yield_day"] + 3)
            for wait_days in wait_range:
                for fertilize in (False, True):
                    rows.append(run_one(crop, wait_days=wait_days, fertilize=fertilize))

    with open("analysis/harvest_timing_sweep.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    print(f"{len(rows)} runs -> analysis/harvest_timing_sweep.csv")
    print()
    print("Best policy per crop (by profit_per_day):")
    for crop in CROP_INFO:
        crop_rows = [r for r in rows if r["crop"] == crop]
        best = max(crop_rows, key=lambda r: r["profit_per_day"])
        print(f"  {crop}: wait_days={best['wait_days']} fertilize={best['fertilize']} "
              f"-> {best['profit_per_day']}/day (profit={best['profit']})")


if __name__ == "__main__":
    main()
