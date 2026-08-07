"""Phase 6 diagnostic: how much value is stranded at season end (shed
inventory that never got sold, seeds bought but never planted -- seeds have
no SELL path once bought, so they're pure sunk cost if unused)? Money in the
bank is all that counts toward the final score (README: "Unsold items in
the inventory do not count towards that total"), so this measures the gap.
"""
import sys

sys.path.insert(0, ".")
from kaggle_environments import make
from planner.executor import make_planner_agent

EPISODE_STEPS = 720
SEED = 42


def main():
    config = {"episodeSteps": EPISODE_STEPS, "seed": SEED}
    planner = make_planner_agent(config)

    env = make("kaggriculture", configuration=config)
    env.run([planner, "pass"])

    final = env.steps[-1][0]
    final_money = final.reward
    priv = env.steps[-1][0].observation.private
    prices = env.steps[-1][0].observation.market["prices"]

    shed = priv["shed"]
    seeds = priv["seeds"]

    shed_value = sum(prices.get(item, 0) * n for item, n in shed.items() if n > 0)
    # seeds have no sell path -- their stranded value is just the sunk seed cost
    from my_agents.single_crop_loop import CROP_INFO
    seed_sunk_cost = sum(CROP_INFO[c]["seed_cost"] * n for c, n in seeds.items() if n > 0)

    print(f"Final money (counts toward score): ${final_money:.0f}")
    print(f"Shed inventory at game end (sellable, but game is over): {dict((k, v) for k, v in shed.items() if v > 0)}")
    print(f"  -> value at final prices if it COULD have been sold: ${shed_value:.0f}")
    print(f"Unplanted seeds at game end (no sell path -- pure sunk cost): {dict((k, v) for k, v in seeds.items() if v > 0)}")
    print(f"  -> sunk seed cost: ${seed_sunk_cost:.0f}")
    print(f"Total stranded value: ${shed_value + seed_sunk_cost:.0f} "
          f"({(shed_value + seed_sunk_cost) / final_money * 100:.1f}% of final money)")


if __name__ == "__main__":
    main()
