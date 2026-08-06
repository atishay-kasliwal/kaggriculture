"""Run a full-season episode per animal (single tile, single farmer, vs a
passive opponent) and report empirical cost/revenue/profit/profit-per-day,
mirroring measure_crops.py's approach.
"""
import csv
import sys

sys.path.insert(0, ".")
from kaggle_environments import make
from my_agents.animal_loop import ANIMAL_INFO, make_agent

EPISODE_STEPS = 720
STARTING_MONEY = 3000
DAYS_PLAYED = EPISODE_STEPS / 24


def run_animal(animal):
    track = {}
    agent = make_agent(animal, track=track)
    env = make("kaggriculture", configuration={"episodeSteps": EPISODE_STEPS})
    env.run([agent, "pass"])
    final_money = env.steps[-1][0].reward

    spent = track["spent_animal"] + track["spent_wheat"]
    profit = final_money - STARTING_MONEY
    revenue = profit + spent

    breakeven_day = None
    for day in sorted(track["money_by_day"]):
        if track["money_by_day"][day] >= STARTING_MONEY:
            breakeven_day = day
            break

    return {
        "animal": animal,
        "buy_cost": ANIMAL_INFO[animal]["buy_cost"],
        "units_sold": track["units_sold"],
        "fertilizer_sold": track["fertilizer_sold"],
        "spent_animal": track["spent_animal"],
        "feed_cost": round(track["spent_wheat"], 2),
        "revenue": round(revenue, 2),
        "profit": round(profit, 2),
        "profit_per_day": round(profit / DAYS_PLAYED, 2),
        "breakeven_day": breakeven_day,
        "final_money": round(final_money, 2),
    }


def main():
    rows = [run_animal(animal) for animal in ANIMAL_INFO]

    with open("analysis/animal_profitability.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    header = ["Animal", "Units Sold", "Fert Sold", "Feed Cost", "Revenue", "Profit", "Profit/day", "Breakeven Day"]
    print(" | ".join(header))
    print(" | ".join(["---"] * len(header)))
    for r in sorted(rows, key=lambda r: -r["profit_per_day"]):
        print(" | ".join(str(x) for x in [
            r["animal"], r["units_sold"], r["fertilizer_sold"], r["feed_cost"],
            r["revenue"], r["profit"], r["profit_per_day"], r["breakeven_day"],
        ]))


if __name__ == "__main__":
    main()
