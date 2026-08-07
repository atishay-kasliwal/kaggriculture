"""Agent: farmer tends the NW quadrant, one hired hand tends NE, same crop
for both. Built specifically to test Phase 4's finding that a single farmer
covering NW+NE alone nets NEGATIVE value (movement overhead eats the gain)
-- splitting the work across two workers should let land expansion actually
pay for itself, since HIRE costs only $1 for the day's first hand.
"""
from my_agents.single_crop_loop import CROP_INFO
from my_agents.quadrant_crop import QUADRANT_TILES, NE_TILES

MAX_SEED_STOCK = 25


def make_agent(crop, wait_days=None, track=None, max_seed_stock=MAX_SEED_STOCK):
    info = CROP_INFO[crop]
    seed_cost = info["seed_cost"]
    harvest_wait = wait_days if wait_days is not None else info["max_yield_day"]

    if track is None:
        track = {}
    track.setdefault("spent", 0.0)
    track.setdefault("seeds_bought", 0)
    track.setdefault("units_sold", 0)
    track.setdefault("hire_spent", 0.0)
    track.setdefault("money_by_day", {})

    def tile_need(tile, day):
        if tile is None:
            return 2
        if isinstance(tile, dict) and tile.get("kind") == "PLANT" and tile.get("crop") == crop:
            age = day - tile["planted_day"]
            if not tile["watered_today"]:
                return 0
            if tile["yield_units"] > 0 and age >= harvest_wait:
                return 1
        return None

    def next_op(me, tiles, pos, day, seeds_available):
        fx, fy = pos
        candidates = []
        for (x, y) in tiles:
            need = tile_need(me["tiles"][y][x], day)
            if need is not None and not (need == 2 and seeds_available == 0):
                dist = abs(x - fx) + abs(y - fy)
                candidates.append((need, dist, x, y))
        if not candidates:
            return ["PASS"]
        candidates.sort()
        _, _, tx, ty = candidates[0]
        if (tx, ty) == (fx, fy):
            tile = me["tiles"][fy][fx]
            if tile is None:
                return ["PLANT", crop]
            if not tile["watered_today"]:
                return ["WATER"]
            return ["HARVEST"]
        if tx != fx:
            return ["EAST"] if tx > fx else ["WEST"]
        return ["SOUTH"] if ty > fy else ["NORTH"]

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
            n = min(room, empty_tiles, 4)
            market.append(["BUY_SEED", crop, n])
            track["spent"] += seed_cost * n
            track["seeds_bought"] += n

        shed_qty = private["shed"].get(crop, 0)
        if shed_qty > 0:
            market.append(["SELL", crop, shed_qty])
            track["units_sold"] += shed_qty

        farmer_op = next_op(me, QUADRANT_TILES, me["farmer"], day, seeds)

        hands_ops = []
        if me["hands"]:
            hands_ops = [next_op(me, NE_TILES, me["hands"][0], day, seeds)]

        return {"farmer": farmer_op, "hands": hands_ops, "market": market}

    agent.track = track
    return agent
