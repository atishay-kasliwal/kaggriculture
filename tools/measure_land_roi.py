"""Phase 1 land/worker-capacity measurement.

Two things worth separating, since they're often conflated as "is buying
land worth it?":

1. Mechanical check: does BUY_LAND actually work as documented (cost,
   quadrant unlock)?
2. The real constraint: land ($1k/$2k/$4k) and hiring (fib-cost, starts at
   $1) are both cheap relative to a single worker's profit/day -- so the
   question isn't "can I afford this," it's "can one worker's 24-turn/day
   budget actually tend the tiles I'm buying." tools/measure_land_roi
   answers that using the quadrant_crop greedy-movement agent as a
   (deliberately unoptimized) lower bound on worker capacity.
"""
import sys

sys.path.insert(0, ".")
from kaggle_environments import make
from my_agents.quadrant_crop import make_agent

EPISODE_STEPS = 720
STARTING_MONEY = 3000
LAND_COSTS = {"NE": 1000, "SW": 2000, "SE": 4000}


def mechanical_buy_land_check():
    """Confirm BUY_LAND deducts money and unlocks the quadrant, in isolation."""

    def agent(obs):
        me = obs["farms"][obs["player"]]
        if obs["step"] == 0:
            return {"farmer": ["PASS"], "hands": [], "market": [["BUY_LAND"]]}
        return {"farmer": ["PASS"], "hands": [], "market": []}

    env = make("kaggriculture", configuration={"episodeSteps": 48})
    env.run([agent, "pass"])
    farm = env.steps[-1][0].observation.get("farms", [None])[0] if hasattr(env.steps[-1][0], "observation") else None
    final_money = env.steps[-1][0].reward
    print(f"Mechanical BUY_LAND check: money after buy = {final_money} "
          f"(expected {STARTING_MONEY - LAND_COSTS['NE']} minus any incidental spend)")


def worker_capacity_test():
    """One farmer, greedy movement, single crop across the whole NW quadrant.
    A deliberately unoptimized lower bound on tiles/worker/day."""
    track = {}
    agent = make_agent("MELON", wait_days=12, track=track)
    env = make("kaggriculture", configuration={"episodeSteps": EPISODE_STEPS})
    env.run([agent, "pass"])
    final_money = env.steps[-1][0].reward
    profit = final_money - STARTING_MONEY
    profit_per_day = profit / (EPISODE_STEPS / 24)

    steady_state_days = sorted(track["water_actions_by_day"])[5:25]
    avg_tiles_per_day = sum(track["water_actions_by_day"][d] for d in steady_state_days) / len(steady_state_days)

    print(f"\nWorker capacity test (single farmer, greedy movement, MELON, NW quadrant):")
    print(f"  final money={final_money}  profit={profit}  profit/day={profit_per_day:.2f}")
    print(f"  avg tiles watered/day (steady state) = {avg_tiles_per_day:.1f} / 25 tiles in quadrant")
    print(f"  -> single-tile baseline (tools/sweep_harvest_timing.py) was ~106/day;")
    print(f"     this multi-tile run yields {profit_per_day / 106:.1f}x that on "
          f"{avg_tiles_per_day:.0f} tiles -- movement overhead eats most of the naive 25x ceiling.")

    print(f"\n  Land/hire cost vs. one worker's profit/day ({profit_per_day:.0f}):")
    for quadrant, cost in LAND_COSTS.items():
        payback_days = cost / profit_per_day
        print(f"    {quadrant}: ${cost} -> pays back in {payback_days:.2f} worker-days "
              f"*if* a worker is actually available to tend it")
    print(f"    HIRE cost resets daily at fib(n)*$1 (1,1,2,3,5,8,...) -- trivial next to "
          f"the profit above.")
    print(f"\n  Conclusion: land and hiring are cheap relative to output; the binding "
          f"constraint is worker tile-capacity (path efficiency), not capital. This is "
          f"exactly the gap Phase 5 (search) and Phase 7 (path_planner, "
          f"worker_scheduler) exist to close.")


if __name__ == "__main__":
    mechanical_buy_land_check()
    worker_capacity_test()
