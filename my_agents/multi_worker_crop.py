"""Agent: farmer tends the NW quadrant, one hired hand tends NE, same crop
for both. Built specifically to test Phase 4's finding that a single farmer
covering NW+NE alone nets NEGATIVE value (movement overhead eats the gain)
-- splitting the work across two workers should let land expansion actually
pay for itself, since HIRE costs only $1 for the day's first hand.
"""
from my_agents.single_crop_loop import CROP_INFO
from my_agents.quadrant_crop import QUADRANT_TILES, NE_TILES
from my_agents.path_planner import next_op_for_crop, data_driven_seed_cap


SW_TILES = [(x, y) for x in range(5) for y in range(5, 10)]
SE_TILES = [(x, y) for x in range(5, 10) for y in range(5, 10)]
QUADRANT_POOLS = [QUADRANT_TILES, NE_TILES, SW_TILES, SE_TILES]
LAND_PRICES = [1000, 2000, 4000]


def make_agent(crop, wait_days=None, track=None, max_seed_stock=None,
               target_quadrants=2, operating_reserve=800):
    """max_seed_stock: defaults to path_planner's data_driven_seed_cap over
    both workers' combined 50-tile pool (Phase 8) -- the old flat 25 was
    exactly the residual stranded-seed count Phase 6's endgame guard left
    behind (buying faster than two workers could plant, not just buying
    too late), so this is the actual fix for that, not just a comment."""
    info = CROP_INFO[crop]
    seed_cost = info["seed_cost"]
    harvest_wait = wait_days if wait_days is not None else info["max_yield_day"]
    target_quadrants = max(1, min(4, target_quadrants))
    managed_pools = QUADRANT_POOLS[:target_quadrants]
    all_tiles = [tile for pool in managed_pools for tile in pool]
    if max_seed_stock is None:
        max_seed_stock = data_driven_seed_cap(all_tiles)

    if track is None:
        track = {}
    track.setdefault("spent", 0.0)
    track.setdefault("seeds_bought", 0)
    track.setdefault("units_sold", 0)
    track.setdefault("hire_spent", 0.0)
    track.setdefault("money_by_day", {})

    def agent(obs):
        player = obs["player"]
        me = obs["farms"][player]
        private = obs["private"]
        day = obs["day"]
        track["money_by_day"][day] = me["money"]

        market = []
        unlocked_count = len(me["unlocked_quadrants"])
        will_unlock = 0
        if unlocked_count < target_quadrants:
            next_land_cost = LAND_PRICES[unlocked_count - 1]
            # Keep enough cash to seed and operate the land already owned.
            # Buying SW immediately at the default $3000 start otherwise
            # leaves $0 and stalls the whole farm before it plants anything.
            if me["money"] >= next_land_cost + operating_reserve:
                market.append(["BUY_LAND"])
                will_unlock = 1

        # Hands disappear overnight, so restore one worker per active
        # quadrant every day.  The first three hands cost only $1/$1/$2.
        desired_hands = min(target_quadrants - 1, unlocked_count - 1 + will_unlock)
        hires_needed = max(0, desired_hands - len(me["hands"]))
        for _ in range(hires_needed):
            market.append(["HIRE"])
        if hires_needed:
            track["hire_spent"] += hires_needed

        seeds = private["seeds"].get(crop, 0)
        active_pools = managed_pools[:unlocked_count + will_unlock]
        active_tiles = [tile for pool in active_pools for tile in pool]
        empty_tiles = sum(1 for (x, y) in active_tiles if me["tiles"][y][x] is None)
        room = max_seed_stock - seeds
        if room > 0 and empty_tiles > 0 and me["money"] >= seed_cost:
            # `4` is a per-turn pacing cap only -- room (data_driven_seed_cap)
            # already bounds total exposure; this just paces how many turns
            # restocking takes, immaterial against a 24-turn day.
            n = min(room, empty_tiles, 4)
            market.append(["BUY_SEED", crop, n])
            track["spent"] += seed_cost * n
            track["seeds_bought"] += n

        shed_qty = private["shed"].get(crop, 0)
        if shed_qty > 0:
            market.append(["SELL", crop, shed_qty])
            track["units_sold"] += shed_qty

        farmer_op = next_op_for_crop(me, managed_pools[0], me["farmer"], day, crop, harvest_wait, seeds)

        hands_ops = [
            next_op_for_crop(me, managed_pools[i + 1], pos, day, crop, harvest_wait, seeds)
            for i, pos in enumerate(me["hands"][:target_quadrants - 1])
        ]

        return {"farmer": farmer_op, "hands": hands_ops, "market": market}

    agent.track = track
    return agent
