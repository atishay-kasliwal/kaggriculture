"""Bugmaker-inspired melon capital-recycling policy.

Replay 90759939 showed the useful lesson was not merely "plant melon"; it
was a tempo pattern:

1. spend almost all starting cash on day-0 labor + dense NW melon planting,
2. keep those tiles watered until the day-10/11 payout,
3. recycle that cash into land,
4. use the second wave / late quick crops to finish the season.

This candidate keeps that behavior as a real planner option without
duplicating generic multi-worker melon labels.
"""
from my_agents.multi_worker_crop import LAND_PRICES, QUADRANT_POOLS
from my_agents.single_crop_loop import CROP_INFO


EARLY_MELON_STOCK = 25
EARLY_HANDS = 2
LATE_HANDS = 1
HARVEST_WAIT = {
    "MELON": 10,
    "WHEAT": 2,
    "CARROT": 2,
}
NW_WORKER_POOLS = [
    [(x, y) for x in (3, 4) for y in range(5)],
    [(x, y) for x in (0, 1) for y in range(5)],
    [(2, y) for y in range(5)],
]


def _step_toward(pos, target):
    x, y = pos
    tx, ty = target
    if x != tx:
        return ["EAST"] if tx > x else ["WEST"]
    if y != ty:
        return ["SOUTH"] if ty > y else ["NORTH"]
    return ["PASS"]


def _crop_wait(crop):
    return HARVEST_WAIT.get(crop, CROP_INFO[crop]["max_yield_day"])


def _tile_need(tile, day, planting_crop, seeds):
    if tile is None:
        return 3 if seeds.get(planting_crop, 0) > 0 else None
    if tile == "LOCKED":
        return None
    if isinstance(tile, dict) and tile.get("kind") == "WEED":
        return 2
    if isinstance(tile, dict) and tile.get("kind") == "PLANT":
        crop = tile.get("crop")
        if not tile.get("watered_today"):
            return 0
        if crop in CROP_INFO:
            age = day - tile["planted_day"]
            if tile.get("yield_units", 0) > 0 and age >= _crop_wait(crop):
                return 1
    return None


def _next_rotation_op(me, tiles, pos, day, planting_crop, seeds):
    candidates = []
    fx, fy = pos
    for x, y in tiles:
        need = _tile_need(me["tiles"][y][x], day, planting_crop, seeds)
        if need is None:
            continue
        candidates.append((need, abs(x - fx) + abs(y - fy), x, y))
    if not candidates:
        return ["PASS"]
    candidates.sort()
    _need, _dist, tx, ty = candidates[0]
    if (fx, fy) != (tx, ty):
        return _step_toward((fx, fy), (tx, ty))

    tile = me["tiles"][fy][fx]
    if tile is None:
        return ["PLANT", planting_crop]
    if isinstance(tile, dict) and tile.get("kind") == "WEED":
        return ["DIG"]
    if isinstance(tile, dict) and tile.get("kind") == "PLANT":
        if not tile.get("watered_today"):
            return ["WATER"]
        return ["HARVEST"]
    return ["PASS"]


def _sell_products(shed, market, track):
    for product in ("MELON", "WHEAT", "CARROT"):
        qty = shed.get(product, 0)
        if qty > 0:
            market.append(["SELL", product, qty])
            track["units_sold_by_product"][product] = track["units_sold_by_product"].get(product, 0) + qty


def _land_orders(me, day, target_quadrants):
    if day < 12:
        return []
    orders = []
    money_after_orders = me["money"]
    unlocked_count = len(me["unlocked_quadrants"])
    while unlocked_count < target_quadrants:
        cost = LAND_PRICES[unlocked_count - 1]
        if money_after_orders < cost:
            break
        orders.append(["BUY_LAND"])
        money_after_orders -= cost
        unlocked_count += 1
    return orders


def _planting_crop(day):
    # Bugmaker shifted from melon into fast crops after the second melon wave
    # was too late to fully mature. Wheat is the safest quick closeout.
    return "WHEAT" if day >= 16 else "MELON"


def _worker_pools(active_quadrants):
    if active_quadrants <= 1:
        return NW_WORKER_POOLS
    return QUADRANT_POOLS[:max(1, min(3, active_quadrants))]


def make_agent(track=None, target_quadrants=4):
    if track is None:
        track = {}
    track.setdefault("money_by_day", {})
    track.setdefault("seeds_bought_by_crop", {})
    track.setdefault("units_sold_by_product", {})
    track.setdefault("hire_orders", 0)
    track.setdefault("land_orders", 0)

    def agent(obs):
        player = obs["player"]
        me = obs["farms"][player]
        private = obs["private"]
        day = obs["day"]
        hour = obs["hour"]
        track["money_by_day"][day] = me["money"]

        planting_crop = _planting_crop(day)
        market = []
        _sell_products(private["shed"], market, track)

        desired_hands = EARLY_HANDS if day <= 24 else LATE_HANDS
        hires_needed = max(0, desired_hands - len(me["hands"]))
        for _ in range(hires_needed):
            market.append(["HIRE"])
            track["hire_orders"] += 1

        land_orders = _land_orders(me, day, target_quadrants)
        market.extend(land_orders)
        track["land_orders"] += len(land_orders)

        seeds = private["seeds"]
        active_quadrants = min(target_quadrants, len(me["unlocked_quadrants"]) + len(land_orders))
        active_tiles = [
            tile for pool in QUADRANT_POOLS[:active_quadrants] for tile in pool
        ]
        empty_tiles = sum(1 for x, y in active_tiles if me["tiles"][y][x] is None)

        if planting_crop == "MELON":
            seed_cost = CROP_INFO["MELON"]["seed_cost"]
            desired_stock = EARLY_MELON_STOCK if day <= 4 else min(8, empty_tiles)
            needed = max(0, min(empty_tiles, desired_stock - seeds.get("MELON", 0)))
            # Match the replay's willingness to spend down early, but avoid
            # buying late melons that cannot mature.
            if needed > 0 and day <= 14 and me["money"] >= seed_cost:
                qty = min(needed, me["money"] // seed_cost)
                if qty > 0:
                    market.append(["BUY_SEED", "MELON", qty])
                    track["seeds_bought_by_crop"]["MELON"] = track["seeds_bought_by_crop"].get("MELON", 0) + qty
        else:
            seed_cost = CROP_INFO[planting_crop]["seed_cost"]
            desired_stock = min(8, empty_tiles)
            needed = max(0, min(empty_tiles, desired_stock - seeds.get(planting_crop, 0)))
            if needed > 0 and me["money"] >= seed_cost:
                qty = min(needed, me["money"] // seed_cost)
                if qty > 0:
                    market.append(["BUY_SEED", planting_crop, qty])
                    bought = track["seeds_bought_by_crop"]
                    bought[planting_crop] = bought.get(planting_crop, 0) + qty

        pools_for_workers = _worker_pools(active_quadrants)
        farmer_op = _next_rotation_op(
            me, pools_for_workers[0], me["farmer"], day, planting_crop, seeds
        )
        hands_ops = []
        for index, pos in enumerate(me["hands"]):
            pool = pools_for_workers[min(index + 1, len(pools_for_workers) - 1)]
            hands_ops.append(_next_rotation_op(me, pool, pos, day, planting_crop, seeds))

        return {"farmer": farmer_op, "hands": hands_ops, "market": market}

    agent.track = track
    return agent
