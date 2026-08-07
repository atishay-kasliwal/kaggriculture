"""Phase 4 validation: does sim/value.py's expected_value() ranking reproduce
what Phase 1/2 already measured empirically? If it does, the value function
is trustworthy for Phase 5's search to build on; if not, something in the
sim or the value function is wrong and needs fixing before going further.
"""
import sys

sys.path.insert(0, ".")
from sim import engine as sim_engine
from sim.value import expected_value
from my_agents.single_crop_loop import CROP_INFO, make_agent as make_crop_agent
from my_agents.quadrant_crop import make_agent as make_quadrant_agent, QUADRANT_TILES, NE_TILES

CONFIG = {"episodeSteps": 720 + 24, "seed": 42}
HORIZON_DAYS = 30


def crop_ranking_check():
    print("=== Crop ranking (single tile, 30-day horizon, vs Phase 1's harvest_timing_sweep.csv) ===")
    game_state = sim_engine.new_game(CONFIG)
    results = []
    for crop, info in CROP_INFO.items():
        agent = make_crop_agent(crop, wait_days=info["max_yield_day"])
        value = expected_value(game_state, CONFIG, agent, HORIZON_DAYS)
        results.append((crop, value))
    results.sort(key=lambda kv: -kv[1])
    for crop, value in results:
        print(f"  {crop:12s} expected_value over {HORIZON_DAYS}d = {value:8.1f}  ({value / HORIZON_DAYS:6.2f}/day)")
    top = results[0][0]
    print(f"  -> top-ranked: {top} (Phase 1 found MELON on top at ~106-179/day best-policy)")
    return results


def land_roi_check():
    print("\n=== Land ROI (NW+NE melon farming vs NW-only, 30-day horizon) ===")
    game_state = sim_engine.new_game(CONFIG)

    baseline_agent = make_quadrant_agent("MELON", wait_days=12, tiles=QUADRANT_TILES)
    expand_agent = make_quadrant_agent(
        "MELON", wait_days=12, tiles=QUADRANT_TILES + NE_TILES, buy_land_on_turn0=1
    )

    value = expected_value(game_state, CONFIG, expand_agent, HORIZON_DAYS, baseline_policy_fn=baseline_agent)
    print(f"  expected_value(buy NE + farm it) vs (NW-only baseline) over {HORIZON_DAYS}d = {value:.1f}")
    print(f"  NE costs $1000 -- positive value well above that confirms Phase 1's finding "
          f"that land is cheap relative to a worker's output.")
    return value


def main():
    crop_ranking_check()
    land_roi_check()


if __name__ == "__main__":
    main()
