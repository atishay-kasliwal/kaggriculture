"""Agent: one farmer tending every tile in the NW quadrant with a single crop,
using greedy nearest-need movement. This is deliberately simple (no proper
pathfinding -- that's Phase 7's path_planner) but it's enough to measure the
real question for Phase 1: how many tiles can one farmer actually keep
watered/harvested per day, since that -- not the $1k-4k sticker price --
is the real constraint on whether buying land pays off.
"""
from my_agents.single_crop_loop import CROP_INFO

QUADRANT_TILES = [(x, y) for x in range(5) for y in range(5)]  # NW quadrant
NE_TILES = [(x, y) for x in range(5, 10) for y in range(5)]
MAX_SEED_STOCK = 15  # don't buy more seeds than one farmer can plausibly tend


def make_agent(crop, wait_days=None, track=None, max_seed_stock=MAX_SEED_STOCK,
                tiles=None, buy_land_on_turn0=0):
    """tiles: which board tiles this agent manages (default: NW quadrant only).
    LOCKED tiles are simply skipped by tile_need, so it's safe to include
    not-yet-purchased tiles (e.g. NE_TILES) up front -- they become workable
    the turn BUY_LAND actually unlocks them.
    buy_land_on_turn0: issue this many BUY_LAND orders on the very first
    turn (e.g. 1 to unlock NE before farming it)."""
    info = CROP_INFO[crop]
    seed_cost = info["seed_cost"]
    harvest_wait = wait_days if wait_days is not None else info["max_yield_day"]
    managed_tiles = tiles if tiles is not None else QUADRANT_TILES

    if track is None:
        track = {}
    track.setdefault("spent", 0.0)
    track.setdefault("seeds_bought", 0)
    track.setdefault("units_sold", 0)
    track.setdefault("money_by_day", {})
    track.setdefault("tiles_watered_today", 0)
    track.setdefault("water_actions_by_day", {})

    def tile_need(tile, day):
        """Return a priority number (lower = more urgent) or None if no action needed."""
        if tile is None:
            return 2  # plantable
        if isinstance(tile, dict) and tile.get("kind") == "PLANT" and tile.get("crop") == crop:
            age = day - tile["planted_day"]
            if not tile["watered_today"]:
                return 0  # most urgent: avoid weed
            if tile["yield_units"] > 0 and age >= harvest_wait:
                return 1  # harvest
        return None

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
            n = min(room, empty_tiles, 3)
            market.append(["BUY_SEED", crop, n])
            track["spent"] += seed_cost * n
            track["seeds_bought"] += n

        shed_qty = private["shed"].get(crop, 0)
        if shed_qty > 0:
            market.append(["SELL", crop, shed_qty])
            track["units_sold"] += shed_qty

        # find nearest tile needing action, preferring urgency then distance
        candidates = []
        for (x, y) in managed_tiles:
            need = tile_need(me["tiles"][y][x], day)
            if need is not None and not (need == 2 and seeds == 0):
                dist = abs(x - fx) + abs(y - fy)
                candidates.append((need, dist, x, y))

        farmer_op = ["PASS"]
        if candidates:
            candidates.sort()
            _, dist, tx, ty = candidates[0]
            if (tx, ty) == (fx, fy):
                tile = me["tiles"][fy][fx]
                if tile is None:
                    farmer_op = ["PLANT", crop]
                elif not tile["watered_today"]:
                    farmer_op = ["WATER"]
                    track["water_actions_by_day"][day] += 1
                else:
                    farmer_op = ["HARVEST"]
            else:
                if tx != fx:
                    farmer_op = ["EAST"] if tx > fx else ["WEST"]
                else:
                    farmer_op = ["SOUTH"] if ty > fy else ["NORTH"]

        return {"farmer": farmer_op, "hands": [], "market": market}

    agent.track = track
    return agent
