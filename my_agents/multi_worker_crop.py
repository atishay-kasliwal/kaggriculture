"""Agent: farmer tends the NW quadrant, one hired hand tends NE, same crop
for both. Built specifically to test Phase 4's finding that a single farmer
covering NW+NE alone nets NEGATIVE value (movement overhead eats the gain)
-- splitting the work across two workers should let land expansion actually
pay for itself, since HIRE costs only $1 for the day's first hand.
"""
from my_agents.single_crop_loop import CROP_INFO
from my_agents.quadrant_crop import QUADRANT_TILES, NE_TILES
from my_agents.path_planner import next_op_for_crop, data_driven_seed_cap


def make_agent(crop, wait_days=None, track=None, max_seed_stock=None):
    """max_seed_stock: defaults to path_planner's data_driven_seed_cap over
    both workers' combined 50-tile pool (Phase 8) -- the old flat 25 was
    exactly the residual stranded-seed count Phase 6's endgame guard left
    behind (buying faster than two workers could plant, not just buying
    too late), so this is the actual fix for that, not just a comment."""
    info = CROP_INFO[crop]
    seed_cost = info["seed_cost"]
    harvest_wait = wait_days if wait_days is not None else info["max_yield_day"]
    if max_seed_stock is None:
        max_seed_stock = data_driven_seed_cap(QUADRANT_TILES + NE_TILES)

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
        if "NE" not in me["unlocked_quadrants"]:
            # Robust to this policy being adopted mid-game (not just on the
            # very first global turn) -- e.g. the planner switching to this
            # strategy on day 20 after a replan.
            market.append(["BUY_LAND"])
        if me["hires_today"] == 0:
            market.append(["HIRE"])
            track["hire_spent"] += 1  # always the day's first hire: fib(0)*mult = 1

        seeds = private["seeds"].get(crop, 0)
        all_tiles = QUADRANT_TILES + NE_TILES
        empty_tiles = sum(1 for (x, y) in all_tiles if me["tiles"][y][x] is None)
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

        farmer_op = next_op_for_crop(me, QUADRANT_TILES, me["farmer"], day, crop, harvest_wait, seeds)

        hands_ops = []
        if me["hands"]:
            hands_ops = [next_op_for_crop(me, NE_TILES, me["hands"][0], day, crop, harvest_wait, seeds)]

        return {"farmer": farmer_op, "hands": hands_ops, "market": market}

    agent.track = track
    return agent
