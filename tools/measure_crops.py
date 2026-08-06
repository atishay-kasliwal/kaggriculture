"""Run a full-season episode per crop (single tile, single farmer, vs a passive
opponent) and report empirical cost/revenue/profit/profit-per-day.

Passive opponent ("pass") keeps the market undisturbed by a second seller, so
the numbers reflect one player's own crop economics cleanly.
"""
import csv
import sys

sys.path.insert(0, ".")
from kaggle_environments import make
from my_agents.single_crop_loop import CROP_INFO, make_agent

EPISODE_STEPS = 720
STARTING_MONEY = 3000


def run_crop(crop):
    track = {}
    agent = make_agent(crop, track=track)
    env = make("kaggriculture", configuration={"episodeSteps": EPISODE_STEPS})
    env.run([agent, "pass"])
    final = env.steps[-1]
    final_money = final[0].reward

    spent = track["spent"]
    revenue = final_money - STARTING_MONEY + spent
    profit = final_money - STARTING_MONEY
    days_played = EPISODE_STEPS / 24

    breakeven_day = None
    for day in sorted(track["money_by_day"]):
        if track["money_by_day"][day] >= STARTING_MONEY:
            breakeven_day = day
            break

    return {
        "crop": crop,
        "seed_cost": CROP_INFO[crop]["seed_cost"],
        "seeds_bought": track["seeds_bought"],
        "units_sold": track["units_sold"],
        "spent": round(spent, 2),
        "revenue": round(revenue, 2),
        "profit": round(profit, 2),
        "profit_per_day": round(profit / days_played, 2),
        "breakeven_day": breakeven_day,
        "final_money": round(final_money, 2),
    }


def main():
    rows = [run_crop(crop) for crop in CROP_INFO]

    with open("analysis/crop_profitability.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    header = ["Crop", "Seeds Bought", "Units Sold", "Spent", "Revenue", "Profit", "Profit/day", "Breakeven Day"]
    print(" | ".join(header))
    print(" | ".join(["---"] * len(header)))
    for r in sorted(rows, key=lambda r: -r["profit_per_day"]):
        print(" | ".join(str(x) for x in [
            r["crop"], r["seeds_bought"], r["units_sold"], r["spent"],
            r["revenue"], r["profit"], r["profit_per_day"], r["breakeven_day"],
        ]))


if __name__ == "__main__":
    main()
