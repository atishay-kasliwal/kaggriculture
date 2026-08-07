"""Agent: one farmer tending every tile in the NW quadrant with a single crop,
using greedy nearest-need movement. This is deliberately simple (no proper
pathfinding -- that's Phase 7's path_planner) but it's enough to measure the
real question for Phase 1: how many tiles can one farmer actually keep
watered/harvested per day, since that -- not the $1k-4k sticker price --
is the real constraint on whether buying land pays off.
"""
from my_agents.single_crop_loop import CROP_INFO
from my_agents.path_planner import next_op_for_crop, data_driven_seed_cap

QUADRANT_TILES = [(x, y) for x in range(5) for y in range(5)]  # NW quadrant
NE_TILES = [(x, y) for x in range(5, 10) for y in range(5)]


def make_agent(crop, wait_days=None, track=None, max_seed_stock=None,
                tiles=None, buy_land_on_turn0=0):
    """tiles: which board tiles this agent manages (default: NW quadrant only).
    LOCKED tiles are simply skipped by tile_need, so it's safe to include
    not-yet-purchased tiles (e.g. NE_TILES) up front -- they become workable
    the turn BUY_LAND actually unlocks them.
    buy_land_on_turn0: issue this many BUY_LAND orders on the very first
    turn (e.g. 1 to unlock NE before farming it).
    max_seed_stock: defaults to path_planner's data_driven_seed_cap (Phase 8)
    rather than a flat guess -- override only if you have a reason to."""
    info = CROP_INFO[crop]
    seed_cost = info["seed_cost"]
    harvest_wait = wait_days if wait_days is not None else info["max_yield_day"]
    managed_tiles = tiles if tiles is not None else QUADRANT_TILES
    if max_seed_stock is None:
        max_seed_stock = data_driven_seed_cap(managed_tiles)

    if track is None:
        track = {}
    track.setdefault("spent", 0.0)
    track.setdefault("seeds_bought", 0)
    track.setdefault("units_sold", 0)
    track.setdefault("money_by_day", {})
    track.setdefault("tiles_watered_today", 0)
    track.setdefault("water_actions_by_day", {})

    def agent(obs):
        player = obs["player"]
        me = obs["farms"][player]
        private = obs["private"]
        day = obs["day"]

        track["money_by_day"][day] = me["money"]
        track["water_actions_by_day"].setdefault(day, 0)

        fx, fy = me["farmer"]
        seeds = private["seeds"].get(crop, 0)

        market = []
        # Robust to this policy being adopted mid-game, not just on the very
        # first global turn: issue BUY_LAND until we've bought as many extra
        # quadrants as requested, however many turns that takes.
        n_extra_unlocked = len(me["unlocked_quadrants"]) - 1
        for _ in range(max(0, buy_land_on_turn0 - n_extra_unlocked)):
            market.append(["BUY_LAND"])

        empty_tiles = sum(
            1 for (x, y) in managed_tiles if me["tiles"][y][x] is None
        )
        room = max_seed_stock - seeds
        if room > 0 and empty_tiles > 0 and me["money"] >= seed_cost:
            # The `3` here is just a per-turn pacing cap, not a risk threshold:
            # room already bounds total exposure (data_driven_seed_cap), so
            # this only controls how many turns restocking takes -- immaterial
            # against a 24-turn day.
            n = min(room, empty_tiles, 3)
            market.append(["BUY_SEED", crop, n])
            track["spent"] += seed_cost * n
            track["seeds_bought"] += n

        shed_qty = private["shed"].get(crop, 0)
        if shed_qty > 0:
            market.append(["SELL", crop, shed_qty])
            track["units_sold"] += shed_qty

        farmer_op = next_op_for_crop(me, managed_tiles, (fx, fy), day, crop, harvest_wait, seeds)
        if farmer_op[0] == "WATER":
            track["water_actions_by_day"][day] += 1

        return {"farmer": farmer_op, "hands": [], "market": market}

    agent.track = track
    return agent
